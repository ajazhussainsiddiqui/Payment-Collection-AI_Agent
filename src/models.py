from typing import TypedDict, Optional, Dict, Any, Literal, Annotated
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

# movging state
Phase = Literal[
    "GREETING",
    "AWAIT_ACCOUNT_ID",
    "ACCOUNT_LOOKUP",
    "VERIFICATION",
    "BALANCE_DISCLOSURE",
    "AWAIT_AMOUNT",
    "AWAIT_CARD",
    "PAYMENT_PROCESSING",
    "COMPLETED",
    "TERMINAL_FAILURE",
]

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    user_input: str
    current_step: Phase

    account_data: Optional[Dict[str, Any]]
    verified: bool

    # Extracted info
    account_id: Optional[str]
    full_name: Optional[str]
    dob: Optional[str]
    aadhaar_last4: Optional[str]
    pincode: Optional[str]
    pay_amount: Optional[float]
    card_number: Optional[str]
    expiry_month: Optional[int]
    expiry_year: Optional[int]
    cvv: Optional[str]
    cardholder_name: Optional[str]

    # Retries
    verification_attempts: int
    payment_attempts: int
    account_lookup_attempts: int  

    # Outcome
    transaction_id: Optional[str]
    payment_success: bool
    error_message: Optional[str]

#  Extraction Schema 
class ExtractedInfo(BaseModel):
    """Extract only explicitly mentioned fields - nothing else, no guessing."""
    account_id: Optional[str] = Field(None, description="Account ID like ACC1001")
    full_name: Optional[str] = Field(None, description="User's full name")
    dob: Optional[str] = Field(None, description="Date of birth in YYYY-MM-DD format")
    aadhaar_last4: Optional[str] = Field(None, description="Last 4 digits of Aadhaar")
    pincode: Optional[str] = Field(None, description="Postal pincode")
    pay_amount: Optional[float] = Field(None, description="Payment amount (numeric)")
    card_number: Optional[str] = Field(None, description="Card number (digits only, no spaces)")
    expiry_month: Optional[int] = Field(None, description="Expiry month (1-12)")
    expiry_year: Optional[int] = Field(None, description="Expiry year (YYYY)")
    cvv: Optional[str] = Field(None, description="CVV (3 or 4 digits)")
    cardholder_name: Optional[str] = Field(None, description="Name on the card")