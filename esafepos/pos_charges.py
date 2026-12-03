"""Server-owned additional invoice charges."""
import math


def clean_charges(rows):
    if not isinstance(rows, list) or len(rows) > 30:
        raise ValueError("Enter up to 30 charges.")
    result = []
    for row in rows:
        label = str(row.get("label") or "").strip()
        amount = float(row.get("amount") or 0)
        kind = row.get("kind", "Percent")
        if not label or len(label) > 100 or not row.get("account"):
            raise ValueError("Each charge needs a name and ledger account.")
        if kind not in ("Percent", "Fixed") or not math.isfinite(amount) or amount < 0 or (kind == "Percent" and amount > 100):
            raise ValueError("Invalid charge amount.")
        result.append(dict(label=label, amount=amount, kind=kind, account=row["account"],
                           enabled=bool(row.get("enabled")), company=row.get("company")))
    return result
