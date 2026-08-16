from loguru import logger
from langgraph.graph import StateGraph
from langgraph.graph.state import Command
from langchain_core.messages import HumanMessage, AIMessage

from config import settings
from models import AgentState
from api_client import lookup_account, process_payment, APIError
from extractor import extract_fields
from utils import validate_card, normalize_dob


def extract_fields_node(state: AgentState):
    user_input = state.get("user_input", "")
    logger.info(f"=== TURN START === user_input={user_input!r}")
    logger.info(f"extract_fields_node: state BEFORE extraction -> account_id={state.get('account_id')!r}, full_name={state.get('full_name')!r}, dob={state.get('dob')!r}, aadhaar={state.get('aadhaar_last4')!r}, pincode={state.get('pincode')!r}")    
    if not user_input:
        logger.warning("extract_fields_node: empty user_input")
        return Command(goto="route_step")
    extracted = extract_fields(user_input, current_step=state.get("current_step", ""))
     # Normalize DOB if the LLM extracted one 
    if "dob" in extracted and extracted["dob"]:
            normalized = normalize_dob(extracted["dob"])
            if normalized:
                extracted["dob"] = normalized

    logger.info(f"extract_fields_node: extracted fields -> {extracted}")
    return Command(update=extracted, goto="route_step")


def route_step(state: AgentState):
    step = state.get("current_step", "GREETING")
    logger.info(f"route_step: current_step={step}")
    mapping = {
        "GREETING": "greeting_node",
        "AWAIT_ACCOUNT_ID": "await_account_id_node",
        "ACCOUNT_LOOKUP": "account_lookup_node",
        "VERIFICATION": "verification_node",
        "BALANCE_DISCLOSURE": "balance_node",
        "AWAIT_AMOUNT": "await_amount_node",
        "AWAIT_CARD": "await_card_node",
        "PAYMENT_PROCESSING": "payment_node",
        "COMPLETED": "completion_node",
        "TERMINAL_FAILURE": "terminal_failure_node",
    }
    next_node = mapping.get(step)                   
    logger.info(f"route_step: routing to -> {next_node}")
    return Command(goto=next_node)


def greeting_node(state: AgentState):
    msg = "Hello! Welcome to the payment portal. Please provide your account ID (e.g., ACC1001)."
    return Command(
        update={"messages": [AIMessage(content=msg)], "current_step": "AWAIT_ACCOUNT_ID"},  goto="__end__")


def await_account_id_node(state: AgentState):
    if state.get("account_id"):
        msg = "Got your account ID. Let me look that up."
        return Command(update={"messages": [AIMessage(content=msg)], "current_step": "ACCOUNT_LOOKUP"}, goto="__end__")
    msg = "I need your account ID. Please provide it (e.g., ACC1001)."
    return Command(update={"messages": [AIMessage(content=msg)]}, goto="__end__")


def account_lookup_node(state: AgentState):
    account_id = state.get("account_id")
    attempts = state.get("account_lookup_attempts", 0) + 1
    try:
        data = lookup_account(account_id)
        new_state = {
            "account_data": data,
            "current_step": "VERIFICATION",
            "account_lookup_attempts": attempts,
            "verified": False,
            "verification_attempts": 0,
            "full_name": None,
            "dob": None,
            "aadhaar_last4": None,
            "pincode": None,
        }
        return Command(update=new_state, goto="route_step")
    except APIError as e:
        if e.status_code == 404:
            error_msg = "Account not found. Please check your account ID and try again."
        else:
            error_msg = f"Account lookup failed: {e.message or 'unknown error'}. Please try again."
        if attempts >= settings.max_account_lookup_retries:
            terminal_msg = "Too many failed account lookup attempts. Please contact support."
            return Command(
                update={
                    "messages": [AIMessage(content=terminal_msg)],
                    "current_step": "TERMINAL_FAILURE",
                    "account_lookup_attempts": attempts},
                goto="route_step"
            )
        else:
            return Command(
                update={
                    "messages": [AIMessage(content=error_msg)],
                    "current_step": "AWAIT_ACCOUNT_ID",
                    "account_lookup_attempts": attempts
                },
                goto="route_step"
            )


def verification_node(state: AgentState):
    account_data = state.get("account_data")
    logger.info(f"verification_node: account_data={account_data}")
    logger.info(f"verification_node: state fields -> full_name={state.get('full_name')!r}, dob={state.get('dob')!r}, aadhaar={state.get('aadhaar_last4')!r}, pincode={state.get('pincode')!r}")    
    if not account_data:
        return Command(update={"current_step": "AWAIT_ACCOUNT_ID"}, goto="route_step")

    full_name = state.get("full_name")
    if not full_name:
        msg = "Please provide your full name for verification."
        return Command(update={"messages": [AIMessage(content=msg)]}, goto="__end__")

    if state.get("verified"):
        return Command(update={"current_step": "BALANCE_DISCLOSURE"}, goto="route_step") 

    provided_dob = state.get("dob")
    provided_aadhaar = state.get("aadhaar_last4")
    provided_pincode = state.get("pincode")

    if not provided_dob and not provided_aadhaar and not provided_pincode:
        msg = "For verification, please provide your date of birth (YYYY-MM-DD), last 4 digits of Aadhaar, or pincode."
        return Command(update={"messages": [AIMessage(content=msg)]}, goto="__end__")

    # Strict matching
    name_matches = (full_name == account_data.get("full_name"))
    dob_matches = (provided_dob is not None and provided_dob == account_data.get("dob"))
    aadhaar_matches = (provided_aadhaar is not None and provided_aadhaar == account_data.get("aadhaar_last4"))
    pincode_matches = (provided_pincode is not None and provided_pincode == account_data.get("pincode"))
    secondary_matches = dob_matches or aadhaar_matches or pincode_matches

    attempts = state.get("verification_attempts", 0) + 1

    if name_matches and secondary_matches:
        msg = "Verification successful. Let's proceed."
        return Command(
            update={
                "verified": True,
                "verification_attempts": attempts,
                "current_step": "BALANCE_DISCLOSURE",
                "messages": [AIMessage(content=msg)]
            },
            goto="route_step"
        )
    else:
        if attempts >= settings.max_verification_retries:
            terminal_msg = "Maximum verification attempts exceeded. Please contact support."
            return Command(
                update={
                    "messages": [AIMessage(content=terminal_msg)],
                    "current_step": "TERMINAL_FAILURE",
                    "verification_attempts": attempts
                },
                goto="route_step"
            )
        else:
            msg = f"Verification failed. Please try again with correct details. (Attempt {attempts}/{settings.max_verification_retries})"
            return Command(
                update={
                    "messages": [AIMessage(content=msg)],
                    "verification_attempts": attempts
                },
                goto="__end__"
            )


def balance_node(state: AgentState):
    balance = state.get("account_data", {}).get("balance", 0.0)
    if balance <= 0:
        msg = "You have no outstanding balance. Thank you!"
        return Command(update={"messages": [AIMessage(content=msg)], "current_step": "COMPLETED"}, goto="route_step")
    msg = f"Your outstanding balance is INR {balance:.2f}. How much would you like to pay? (You can pay the full amount or a partial amount.)"
    return Command(
        update={"messages": [AIMessage(content=msg)], "current_step": "AWAIT_AMOUNT"},
        goto="route_step")



def await_amount_node(state: AgentState):
    amount = state.get("pay_amount")
    balance = state.get("account_data", {}).get("balance", 0.0)
    raw_input = state.get("user_input", "").lower()
    
    
    full_amount_keywords = ["full amount", "full", "total", "clear it all", "pay everything", "whole amount", "entire balance"]
    if amount == -1 or any(k in raw_input for k in full_amount_keywords):
        amount = balance
    
    if amount is None:
        msg = "Please enter a positive payment amount."
        return Command(update={"messages": [AIMessage(content=msg)]}, goto="__end__")
    
    if amount <= 0:
        msg = "Amount must be greater than zero."
        return Command(update={"messages": [AIMessage(content=msg)], "pay_amount": None}, goto="__end__")
    
    # Check decimal places
    if round(amount, 2) != amount:
        msg = "Invalid amount. Please enter a number with at most two decimal places."
        return Command(update={"messages": [AIMessage(content=msg)], "pay_amount": None}, goto="__end__")
    
    if amount > balance:
        msg = f"Amount exceeds your outstanding balance of INR {balance:.2f}."
        return Command(update={"messages": [AIMessage(content=msg)], "pay_amount": None}, goto="__end__")
    
    return Command(update={"pay_amount": amount, "current_step": "AWAIT_CARD"}, goto="route_step")



def await_card_node(state: AgentState):
    missing = []
    if not state.get("card_number"): missing.append("card number")
    if not state.get("expiry_month") or not state.get("expiry_year"): missing.append("expiry date (month and year)")
    if not state.get("cvv"): missing.append("CVV")
    if not state.get("cardholder_name"): missing.append("cardholder name")
    if missing:
        msg = f"Please provide the following card details: \n{', '.join(missing)}."
        return Command(update={"messages": [AIMessage(content=msg)]}, goto="__end__")

    valid, error_msg = validate_card(state)
    if not valid:
        return Command(
            update={"messages": [AIMessage(content=error_msg)], "card_number": None, "cvv": None,"expiry_month": None,"expiry_year": None,},
            goto="__end__"
        )
    return Command(update={"current_step": "PAYMENT_PROCESSING"}, goto="route_step")


def payment_node(state: AgentState):
    account_id = state.get("account_id")
    amount = state.get("pay_amount")
    attempts = state.get("payment_attempts", 0) + 1

    card_details = {
        "cardholder_name": state.get("cardholder_name"),
        "card_number": state.get("card_number"),
        "cvv": state.get("cvv"),
        "expiry_month": state.get("expiry_month"),
        "expiry_year": state.get("expiry_year"),
    }

    try:
        result = process_payment(account_id, amount, card_details)
        if result.get("success"):
            tx_id = result.get("transaction_id")
            msg = f"Payment successful! Transaction ID: {tx_id}. Thank you for your payment."
            return Command(
                update={
                    "payment_success": True,
                    "transaction_id": tx_id,
                    "current_step": "COMPLETED",
                    "payment_attempts": attempts,
                    "messages": [AIMessage(content=msg)]
                },
                goto="route_step"
            )
        else:
            raise APIError(200, result.get("error_code", "unknown"), result.get("message", "Payment failed"))
    except APIError as e:
        error_messages = {
            "insufficient_balance": "Insufficient balance. Please enter a lower amount.",
            "invalid_amount": "Invalid amount. Please enter a positive number with at most two decimal places.",
            "invalid_card": "Invalid card number. Please check and re-enter.",
            "invalid_cvv": "Invalid CVV. Please provide a 3 or 4 digit code.",
            "invalid_expiry": "Invalid expiry date. Please check month and year.",
            "account_not_found": "Account not found. Please provide a valid account ID.",
        }
        user_msg = error_messages.get(e.error_code, f"Payment failed: {e.message or 'unknown error'}")
        if attempts >= settings.max_payment_retries:
            terminal_msg = f"Payment failed after multiple attempts. {user_msg} Please contact support."
            return Command(
                update={
                    "messages": [AIMessage(content=terminal_msg)],
                    "current_step": "TERMINAL_FAILURE",
                    "payment_attempts": attempts,
                    "error_message": user_msg
                },
                goto="route_step"
            )
        else:
            retry_msg = f"Payment failed: {user_msg} Please provide your card details again. (Attempt {attempts}/{settings.max_payment_retries})"

            # Clear card fields
            return Command(
                update={
                    "messages": [AIMessage(content=retry_msg)],
                    "current_step": "AWAIT_CARD",
                    "payment_attempts": attempts,
                    "card_number": None,
                    "expiry_month": None,
                    "expiry_year": None,
                    "cvv": None,
                    "cardholder_name": None,
                },
                goto="route_step"
            )

def completion_node(state: AgentState):
    tx_id = state.get("transaction_id")
    amount = state.get("pay_amount")
    balance = state.get("account_data", {}).get("balance", 0.0)
    
    if tx_id and amount is not None:
        msg = f"Payment of INR {amount:.2f} was successful. Transaction ID: {tx_id}. Thank you for using our service. Goodbye!"
    elif balance <= 0:
        msg = "You have no outstanding balance. Thank you for using our service. Goodbye!"
    else:
        msg = "Thank you for using our service. Goodbye!"
    
    update = {
        "messages": [AIMessage(content=msg)],
        "account_data": None,
        "account_id": None,
        "full_name": None,
        "dob": None,
        "aadhaar_last4": None,
        "pincode": None,
        "pay_amount": None,
        "card_number": None,
        "expiry_month": None,
        "expiry_year": None,
        "cvv": None,
        "cardholder_name": None,
        "transaction_id": None,
        "payment_success": False,
    }
    return Command(update=update, goto="__end__")


def terminal_failure_node(state: AgentState):
    msg = state.get("error_message") or "I'm unable to proceed further. Please contact support for assistance."
    return Command(update={"messages": [AIMessage(content=msg)]}, goto="__end__")


#  Build Graph 

def build_graph():
    builder = StateGraph(AgentState)
    builder.add_node("extract_fields", extract_fields_node)
    builder.add_node("route_step", route_step)
    builder.add_node("greeting_node", greeting_node)
    builder.add_node("await_account_id_node", await_account_id_node)
    builder.add_node("account_lookup_node", account_lookup_node)
    builder.add_node("verification_node", verification_node)
    builder.add_node("balance_node", balance_node)
    builder.add_node("await_amount_node", await_amount_node)
    builder.add_node("await_card_node", await_card_node)
    builder.add_node("payment_node", payment_node)
    builder.add_node("completion_node", completion_node)
    builder.add_node("terminal_failure_node", terminal_failure_node)

    builder.set_entry_point("extract_fields")
    builder.add_edge("extract_fields", "route_step")
    return builder.compile()



#  Agent Class 

class Agent:
    def __init__(self):
        self.graph = build_graph()
        self.state: AgentState = {
            "messages": [],
            "user_input": "",
            "current_step": "GREETING",
            "account_data": None,
            "verified": False,
            "account_id": None,
            "full_name": None,
            "dob": None,
            "aadhaar_last4": None,
            "pincode": None,
            "pay_amount": None,
            "card_number": None,
            "expiry_month": None,
            "expiry_year": None,
            "cvv": None,
            "cardholder_name": None,
            "verification_attempts": 0,
            "payment_attempts": 0,
            "account_lookup_attempts": 0,
            "max_retries": 3,
            "transaction_id": None,
            "payment_success": False,
            "error_message": None,
        }

    def next(self, user_input:str):
        self.state["messages"].append(HumanMessage(content=user_input))
        self.state["user_input"] = user_input
        new_state = self.graph.invoke(self.state)
        self.state = new_state

        # Get last AI message
        last_msg = None
        for msg in reversed(self.state.get("messages", [])):
            if isinstance(msg, AIMessage):
                last_msg = msg.content
                break
        if last_msg is None:
            last_msg = "I'm sorry, I didn't respond properly. Please try again."
        return {"message": last_msg}