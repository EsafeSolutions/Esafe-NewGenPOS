"""Keep the cause of a closing error ahead of ERPNext's follow-up advice.

Callers pass plain text, after stripping ERPNext's HTML with accounting_periods.plain.
No stock values, document statuses or accounting rules are changed here.
"""
import re


SELLING_PRICE_RECOVERY = (
    "ERPNext rejected a selling price below the purchase or valuation rate. "
    "Ask an accounts manager to review the recorded sale and item cost. "
    "If selling below cost is approved, the manager can change 'Validate selling price for Item "
    "against purchase or valuation rate' in ERPNext Selling Settings, then retry closing from Register. "
    "Changing an Item Price does not change sales already submitted."
)


def is_selling_price_failure(text):
    """Recognize the native minimum-price refusal, not a missing-cost error."""
    text = " ".join(str(text or "").split())
    return bool(re.search(
        r"Selling rate for item .+? is lower than its (?:valuation rate|last purchase rate)",
        text, re.I,
    ))


def error_summary(text, length=180):
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    if not lines:
        return ""
    if is_selling_price_failure(text):
        # Keep item, rate and required minimum ahead of the settings advice,
        # even when ERPNext stored it in a multi-line traceback.
        joined = " ".join(lines)
        cause = re.search(r"(?:Row\s*#\d+:\s*)?Selling rate for item .+", joined, re.I)
        if cause:
            return re.split(r"Alternatively\s*,?", cause.group(), maxsplit=1, flags=re.I)[0].strip()[:length]
    # ERPNext appends a second paragraph about zero valuation. Taking only the
    # last line hid the item and invoice that actually caused this refusal.
    for line in lines:
        if re.search(r"valuation\s+rate\s+for\s+(?:the\s+)?item\b", line, re.I):
            cause = re.split(r"Here are the options to proceed", line, maxsplit=1, flags=re.I)[0]
            return " ".join(cause.split())[:length]
    # For other tracebacks the final exception line remains the useful summary.
    return " ".join(lines[-1].split())[:length]
