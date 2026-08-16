import datetime
from dateutil import parser



def normalize_dob(raw: str):

    if not raw:
        return None
    try:
        dt = parser.parse(raw, fuzzy=True, dayfirst=True)
        now = datetime.datetime.now()

        if dt.year > now.year:
            dt = dt.replace(year=dt.year - 100)

        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError, OverflowError):
        return None


def _luhn_valid(card_number: str) -> bool:
    digits = [int(d) for d in card_number if d.isdigit()]
    if len(digits) < 13 or len(digits) > 19:
        return False

    checksum = 0
    reverse_digits = digits[::-1]
    for i, d in enumerate(reverse_digits):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        checksum += d
    return checksum % 10 == 0


def validate_card(state_dict: dict):
    month = state_dict.get("expiry_month")
    year = state_dict.get("expiry_year")
    
    if year is not None and year < 100:
        year += 2000

    cn = state_dict.get("card_number", "")
    if not cn or not _luhn_valid(cn):
        return False, "Invalid card number. Please check and re-enter."

    cvv = state_dict.get("cvv", "")
    if not cvv or not cvv.isdigit() or len(cvv) not in (3, 4):
        return False, "Invalid CVV. Please provide a 3 or 4 digit code."

    if not month or not year:
        return False, "Invalid expiry date. Please provide month and year."

    try:
        if month == 12:
            next_month = datetime.date(year + 1, 1, 1)
        else:
            next_month = datetime.date(year, month + 1, 1)
        last_day_of_month = next_month - datetime.timedelta(days=1)

        if last_day_of_month < datetime.date.today():
            return False, "Your card has expired. Please check the expiry date."
    except ValueError:
        return False, "Invalid expiry date. Please check month and year."

    return True, ""