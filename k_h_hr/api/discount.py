"""Employee discount endpoints.

The 30% discount with the 2500 LYD monthly threshold is a CUSTOM rule, not a
standard HRMS feature. It is derived from Sales Invoice; the showroom discount
percentage must come from configuration, never from the client's 10% guess.
"""

import frappe
from frappe.utils import now_datetime

from ._common import current_employee, envelope
from .policy import DEFAULT_SHOWROOM_DISCOUNT_PERCENT


@frappe.whitelist()
def purchases(month=None, limit=50):
    employee = current_employee()
    month = month or now_datetime().strftime("%Y-%m")
    start = f"{month}-01"
    end = f"{month}-31"
    if not employee.get("customer"):
        return envelope({"purchases": [], "total": 0, "month_total": 0})
    rows = frappe.get_all(
        "Sales Invoice",
        filters={"customer": employee.customer, "docstatus": 1,
                 "posting_date": ["between", [start, end]]},
        fields=["posting_date", "grand_total", "name"],
        order_by="posting_date desc", limit=int(limit),
    )
    purchases = [{"date": str(r.posting_date), "item": "",
                  "price": float(r.grand_total or 0), "invoice": r.name}
                 for r in rows]
    return envelope({"purchases": purchases, "total": len(rows),
                     "month_total": sum(p["price"] for p in purchases)})


@frappe.whitelist()
def showroom_percent():
    """Authoritative showroom/customer discount rate.

    TODO(backend-team): read from the real price list / HR Settings field.
    The default below exists only so development can proceed; it is the same
    assumption the prototype flags explicitly.
    """
    value = frappe.db.get_single_value(
        "HR Settings", "showroom_discount_percent")
    return envelope({"percent": float(value or DEFAULT_SHOWROOM_DISCOUNT_PERCENT)})
