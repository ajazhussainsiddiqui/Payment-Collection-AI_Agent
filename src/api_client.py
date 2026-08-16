import requests
from config import settings

class APIError(Exception):
    def __init__(self, status_code, error_code = None, message= None):
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        super().__init__(f"API error {status_code}: {error_code} - {message}")

def _post(path: str, payload: dict):
    url = f"{settings.base_url}{path}"
    resp = requests.post(url, json=payload, timeout=10)
    if not resp.ok:
            try:
                error_data = resp.json()
            except (requests.JSONDecodeError, ValueError):
                error_data = {}
            raise APIError(
                resp.status_code,
                error_data.get("error_code", "unknown"),
                error_data.get("message", resp.text)
            )
    return resp.json()


def lookup_account(account_id):
    return _post("/api/lookup-account", {"account_id": account_id})

def process_payment(account_id, amount, card_details):
    payload = {
        "account_id": account_id,
        "amount": amount,
        "payment_method": {
            "type": "card",
            "card": {
                "cardholder_name": card_details["cardholder_name"],
                "card_number": card_details["card_number"],
                "cvv": card_details["cvv"],
                "expiry_month": card_details["expiry_month"],
                "expiry_year": card_details["expiry_year"],
            }
        }
    }
    return _post("/api/process-payment", payload)