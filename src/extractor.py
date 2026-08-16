from loguru import logger
from langchain_mistralai import ChatMistralAI
# from langchain_ollama import ChatOllama
from models import ExtractedInfo
from dotenv import load_dotenv

load_dotenv()


llm = ChatMistralAI(model_name="mistral-large-latest")  # ChatOllama(model="gemma4:e2b")

structured_extractor = llm.with_structured_output(schema=ExtractedInfo)

STEP_HINTS = {
    "AWAIT_ACCOUNT_ID": "Extract the account ID (e.g., ACC1001).",
    "VERIFICATION": "Extract identity info: full_name, dob (YYYY-MM-DD), aadhaar_last4, or pincode.",
    "AWAIT_AMOUNT": "Extract the payment amount as a number.",
    "AWAIT_CARD": "Extract card details: card_number, expiry_month, expiry_year, cvv, cardholder_name.",
}

def extract_fields(user_input: str, current_step: str):
    if not user_input:
        logger.debug("extract_fields: empty user_input, returning {}")
        return {}
    hint = STEP_HINTS.get(current_step, "Extract any relevant fields from the user message.")
    prompt = (
        f"You are extracting structured data from a user message in a payment chatbot.\n"
        f"Current conversation step: {current_step}\n"
        f"Primary focus: {hint}\n"
        f"However, if the user provides other relevant information (e.g., name, account ID, card details) that belongs to a different step, extract it as well.\n"
        f"User message: {user_input}"
    )

    logger.info(f"extract_fields: step={current_step}, input={user_input!r}")
    response = structured_extractor.invoke([("user", prompt)])
    extracted = response.model_dump(exclude_none=True)
    logger.info(f"extract_fields: LLM returned -> {extracted}")
    return extracted
