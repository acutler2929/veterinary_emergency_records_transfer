"""Clean phone numbers and emails into the one form the database stores"""
import re
from django.core.exceptions import ValidationError

PHONE_HELP = ("Enter a 10-digit US number, such as 269-555-0100, or a number outside the US starting with + and its country code, such as +44 20 7946 0958.")

def normalize_phone(raw):
    """Return the number in E.164 form (+12695550100), or "" for an empty input."""
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise ValidationError(PHONE_HELP)
    text = re.sub(r"[\s\-.()]", "", raw)
    if text == "":
        return ""
    if text.startswith("+1"):  # +1 numbers: exactly 10 digits, and the area code never starts with 0 or 1
        if re.fullmatch(r"\+1[2-9][0-9]{9}", text):
            return text
    elif re.fullmatch(r"\+[1-9][0-9]{7,14}", text):
        return text
    elif re.fullmatch(r"[2-9][0-9]{9}", text):
        return "+1" + text
    elif re.fullmatch(r"1[2-9][0-9]{9}", text):
        return "+" + text
    raise ValidationError(PHONE_HELP)

def normalize_email(raw):
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise ValidationError("Enter a valid email address.")
    return raw.strip().lower()
