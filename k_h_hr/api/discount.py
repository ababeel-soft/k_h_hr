"""Employee purchase history and the authoritative discount rates.

The 30% / 2500 LYD rule is custom (see policy.py). The SHOWROOM rate is not in
the client documents — the prototype's 10% was an assumption. Operations must
set the real value in KH HR Settings; until then the default keeps development
working and is clearly labelled in the response metadata.
"""

import frappe
from frappe.utils import now_datetime

from ._common import current_employee, envelope
from .policy import DEFAULT_SHOWROOM_DISCOUNT_PERCENT


def _customer_for(employee):
    """Employee has no standard customer link on this site; try custom field
    then email match. Returns None when no link exists."""
    meta = frappe.get_meta("Employee")
    if meta.has_field("customer") and employee.get("customer"):
        return employee.customer
    if employee.get("user_id"):
        return frappe.db.get_value(
            "Customer", {"email": employee.user_id}, "name")
    return None


@frappe.whitelist()
def purchases(month=None, limit=50):
    employee = current_employee()
    month = month or now_datetime().strftime("%Y-%m")
    customer = _customer_for(employee)
    if not customer:
        # No link: the client cannot enforce the 2500 threshold server-side.
        return envelope({"purchases": [], "total": 0, "month_total": 0})
    rows = frappe.get_all(
        "Sales Invoice",
        filters={"customer": customer, "docstatus": 1,
                 "posting_date": ["between", [f"{month}-01", f"{month}-31"]]},
        fields=["posting_date", "grand_total", "name"],
        order_by="posting_date desc", limit=int(limit),
    )
    items = [{
        "date": str(r.posting_date),
        "item": r.name,
        "price": float(r.grand_total or 0),
        "inv": r.name,
    } for r in rows]
    return envelope({
        "purchases": items,
        "total": len(items),
        "month_total": sum(i["price"] for i in items),
    })


@frappe.whitelist()
def showroom_percent():
    """Real rate from KH HR Settings; `is_assumption` tells the UI/reporting
    whether operations has configured it yet."""
    value = frappe.db.get_single_value(
        "KH HR Settings", "showroom_discount_percent")
    # A freshly created Single returns 0, not None, before anyone saves it.
    # Treat 0 as "not configured" so the prototype assumption is explicit.
    configured = value not in (None, 0)
    return envelope({
        "percent": float(value if configured else DEFAULT_SHOWROOM_DISCOUNT_PERCENT),
        "is_assumption": not configured,
    })
