"""Shared authoritative-value helpers.

Kept separate from core.py and requests.py so those two can both use it
without a circular import. Everything here is computed on the SERVER: the app
never sends salary, balances, today or purchase totals.
"""

import frappe
from frappe.utils import now_datetime

from .policy import in_withdraw_window, withdrawal_cap


def salary(employee) -> float:
    rows = frappe_get_all(
        "Salary Structure Assignment",
        {"employee": employee.name, "docstatus": 1},
        ["base", "from_date"], order_by="from_date desc", limit=1,
    )
    return float(rows[0].base) if rows else 0.0


def frappe_get_all(doctype, filters, fields, order_by=None, limit=0):
    """Thin wrapper so every query in this module is easy to review."""
    args = {"filters": filters, "fields": fields, "limit": limit}
    if order_by:
        args["order_by"] = order_by
    return frappe.get_all(doctype, **args)


def leave_balances(employee) -> tuple[dict, dict, int]:
    """Annual/emergency allocations minus consumed ledger entries this year.

    Leave Type names differ between sites. We match on English or Arabic
    substrings; unmatched types are ignored. Falls back to 30/12 defaults
    from the policy documents when the site has no allocations yet.
    """
    year = now_datetime().year
    annual = {"total": 30, "used": 0}
    emergency = {"total": 12, "used": 0}
    sick_used = 0

    allocations = frappe_get_all(
        "Leave Allocation",
        {"employee": employee.name, "docstatus": 1,
         "from_date": ["<=", f"{year}-12-31"],
         "to_date": [">=", f"{year}-01-01"]},
        ["leave_type", "total_leaves_allocated", "new_leaves_allocated"],
        limit=100,
    )
    for a in allocations:
        name = (a.leave_type or "").lower()
        total = float(a.total_leaves_allocated or
                      a.new_leaves_allocated or 0)
        if "annual" in name or "سنوي" in name:
            annual["total"] = total
        elif "emergency" in name or "طارئ" in name:
            emergency["total"] = total

    ledger = frappe_get_all(
        "Leave Ledger Entry",
        {"employee": employee.name, "docstatus": 1,
         "from_date": ["<=", f"{year}-12-31"],
         "to_date": [">=", f"{year}-01-01"],
         "is_expired": 0, "is_lwp": 0},
        ["leave_type", "leaves"], limit=500,
    )
    for entry in ledger:
        name = (entry.leave_type or "").lower()
        used = -float(entry.leaves or 0)
        if used <= 0:
            continue
        if "annual" in name or "سنوي" in name:
            annual["used"] += used
        elif "emergency" in name or "طارئ" in name:
            emergency["used"] += used
        elif "sick" in name or "مرض" in name:
            sick_used += used

    return annual, emergency, int(sick_used)


def withdrawal_used(employee) -> float:
    today = now_datetime().date()
    rows = frappe_get_all(
        "Employee Advance",
        {"employee": employee.name, "docstatus": 1,
         "posting_date": ["between", [today.replace(day=1), today]]},
        ["advance_amount"], limit=200,
    )
    return sum(float(r.advance_amount or 0) for r in rows)


def active_loan_remaining(employee) -> float:
    rows = frappe_get_all(
        "Loan",
        {"applicant": employee.name, "docstatus": 1,
         "status": ["in", ["Sanctioned", "Disbursed"]]},
        ["total_amount", "paid_amount"], limit=1,
    )
    if not rows:
        return 0.0
    return max(0.0, float(rows[0].total_amount or 0) -
               float(rows[0].paid_amount or 0))


def excuses_used(employee) -> int:
    return int(frappe.db.count(
        "Attendance Request",
        {"employee": employee.name,
         "creation": [">=", f"{now_datetime().year}-01-01"]},
    ) or 0)


def monthly_purchase_total(employee) -> float:
    """Sales Invoices linked to the employee.

    Employee has no standard `customer` field on this site, so we look for a
    custom field first and otherwise match by the employee's email/user id.
    If neither resolves, the total is zero and the discount simply cannot be
    evaluated server-side — the client's calculator is still indicative.
    """
    today = now_datetime().date()
    customer = None
    meta = frappe.get_meta("Employee")
    if meta.has_field("customer") and employee.get("customer"):
        customer = employee.customer
    elif employee.get("user_id"):
        found = frappe.db.get_value(
            "Customer", {"email": employee.user_id}, "name")
        customer = found
    if not customer:
        return 0.0
    rows = frappe_get_all(
        "Sales Invoice",
        {"customer": customer, "docstatus": 1,
         "posting_date": ["between", [today.replace(day=1), today]]},
        ["grand_total"], limit=200,
    )
    return sum(float(r.grand_total or 0) for r in rows)


def build_policy_snapshot(employee) -> dict:
    today = now_datetime().date()
    annual, emergency, sick = leave_balances(employee)
    pay = salary(employee)
    return {
        "salary": pay,
        "today": today.isoformat(),
        "in_withdraw_window": in_withdraw_window(today.day),
        "withdrawal_cap": withdrawal_cap(pay),
        "withdrawal_used": withdrawal_used(employee),
        "annual_remaining": max(0, int(annual["total"]) - int(annual["used"])),
        "annual_total": int(annual["total"]),
        "emergency_remaining": max(
            0, int(emergency["total"]) - int(emergency["used"])),
        "emergency_used": int(emergency["used"]),
        "sick_used": sick,
        "active_loan_remaining": active_loan_remaining(employee),
        "excuses_used": excuses_used(employee),
        "monthly_purchase_total": monthly_purchase_total(employee),
    }
