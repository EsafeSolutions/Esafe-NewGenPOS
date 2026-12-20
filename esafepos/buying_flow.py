"""Display native buying progress without treating missing optional stages as done."""

def stages(nodes):
    active = [row for row in nodes if row.get("docstatus") != 2 and not row.get("is_return")]
    submitted = [row for row in active if row.get("docstatus") == 1]
    labels = (("Request", ("Material Request",)), ("Enquiry", ("Request for Quotation",)),
              ("Quotation", ("Supplier Quotation",)), ("Order", ("Purchase Order", "Blanket Order")),
              ("Receive", ("Purchase Receipt",)), ("Invoice", ("Purchase Invoice",)), ("Settle", ("Payment Entry", "Journal Entry")))
    result = []
    for label, kinds in labels:
        documents = [row for row in active if row["doctype"] in kinds]
        done = [row for row in submitted if row["doctype"] in kinds]
        result.append({"label": label, "documents": [row["id"] for row in documents],
                       "state": "complete" if done else "draft" if documents else "unlinked",
                       "percent": 100 if done else 0})
    orders = [row for row in submitted if row["doctype"] == "Purchase Order"]
    receipts = [row for row in submitted if row["doctype"] == "Purchase Receipt"]
    invoices = [row for row in submitted if row["doctype"] == "Purchase Invoice"]
    for index, field in ((4, "received"), (5, "billed")):
        sources = orders or (receipts if index == 5 else [])
        values = [max(0, min(100, float(row[field]))) for row in sources if row.get(field) is not None]
        if values:
            percent = round(sum(values) / len(values), 1)
            result[index].update(percent=percent, state="complete" if percent >= 100 else "partial" if percent > 0 else "unlinked")
    if not orders and any(row.get("update_stock") for row in invoices):
        result[4].update(percent=100, state="complete")
    financial = [row for row in invoices if row.get("total") is not None and row.get("outstanding") is not None and float(row["total"]) > 0]
    if financial:
        total = sum(float(row["total"]) for row in financial)
        due = sum(max(0, float(row["outstanding"])) for row in financial)
        percent = round(max(0, min(100, (total - due) / total * 100)), 1)
        result[6].update(percent=percent, state="complete" if percent >= 100 else "partial" if percent > 0 else "unlinked")
    else:
        result[6].update(percent=0, state="recorded" if result[6]["documents"] else "unlinked")
    progress = round(sum(result[index]["percent"] for index in (4, 5, 6)) / 3, 1)
    return {"stages": result, "percent": progress}
