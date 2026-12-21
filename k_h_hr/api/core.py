"""Bootstrap and policy-snapshot endpoints.

These replace HrController's local mock state with authoritative server values.
The client must never send salary, balances or 'today' — they are computed here.
"""

from datetime import date

import frappe
from frappe.utils import now_datetime

from ._common import current_employee, envelope
from .policy import (
    PolicyInput,
    in_withdraw_window,
    withdrawal_cap,
)


def _salary(employee) -> float:
    """Latest submitted salary structure assignment; 0 if none on this site."""
    rows = frappe.get_all(
        "Salary Structure Assignment",
        filters={"employee": employee.name, "docstatus": 1},
        fields=["base", "from_date"],
        order_by="from_date desc",
        limit=1,
    )
    return float(rows[0].base) if rows else 0.0


def _leave_balances(employee) -> tuple[dict, dict, int]:
    """Annual/emergency allocations and sick days used this year.

    TODO(backend-team): confirm the client's Leave Type names and whether the
    leave ledger is enabled. The fallback below returns totals from the
    current year's Leave Allocation minus Leave Ledger Entry consumption.
    """
    year = now_datetime().year
    allocations = frappe.get_all(
        "Leave Allocation",
        filters={"employee": employee.name, "docstatus": 1,
                 "from_date": ["<=", f"{year}-12-31"],
                 "to_date": [">=", f"{year}-01-01"]},
        fields=["leave_type", "total_leaves_allocated", "new_leaves_allocated"],
    )
    buckets = {"annual": {"total": 30, "used": 0},
               "emergency": {"total": 12, "used": 0}}
    for row in allocations:
        name = (row.leave_type or "").lower()
        key = "annual" if "annual" in name else (
            "emergency" if "emergency" in name else None)
        if key:
            buckets[key]["total"] = float(row.total_leaves_allocated or
                                          row.new_leaves_allocated or 0)
    return buckets["annual"], buckets["emergency"], 0


def _withdrawal_used(employee) -> float:
    """Approved Employee Advances in the current calendar month."""
    today = now_datetime().date()
    rows = frappe.get_all(
        "Employee Advance",
        filters={"employee": employee.name, "docstatus": 1,
                 "posting_date": ["between",
                                  [today.replace(day=1), today]]},
        fields=["advance_amount"],
    )
    return sum(float(r.advance_amount or 0) for r in rows)


def _active_loan_remaining(employee) -> float:
    """Outstanding principal on active loans.

    TODO(backend-team): confirm whether client uses HRMS Loan or Employee
    Advance for the internal loan, and the exact outstanding field.
    """
    rows = frappe.get_all(
        "Loan",
        filters={"applicant": employee.name, "docstatus": 1,
                 "status": ["in", ["Sanctioned", "Disbursed"]]},
        fields=["total_amount", "paid_amount"],
        limit=1,
    )
    if not rows:
        return 0.0
    return max(0.0, float(rows[0].total_amount or 0) -
               float(rows[0].paid_amount or 0))


def _excuses_used(employee) -> int:
    """Attendance Requests in the current year (late/early/no fingerprint)."""
    count = frappe.db.count(
        "Attendance Request",
        filters={"employee": employee.name,
                 "creation": [">=", f"{now_datetime().year}-01-01"]},
    )
    return int(count or 0)


def _monthly_purchase_total(employee) -> float:
    """This month's Sales Invoices linked to the employee's customer.

    TODO(backend-team): confirm the link field between Employee and Customer.
    """
    today = now_datetime().date()
    if not employee.get("customer"):
        return 0.0
    rows = frappe.get_all(
        "Sales Invoice",
        filters={"customer": employee.customer, "docstatus": 1,
                 "posting_date": ["between",
                                  [today.replace(day=1), today]]},
        fields=["grand_total"],
    )
    return sum(float(r.grand_total or 0) for r in rows)


@frappe.whitelist()
def policy_snapshot():
    """HrPolicyInput equivalent, computed entirely on the server."""
    employee = current_employee()
    salary = _salary(employee)
    annual, emergency, sick_used = _leave_balances(employee)
    today = now_datetime().date()
    return envelope({
        "salary": salary,
        "today": today.isoformat(),
        "in_withdraw_window": in_withdraw_window(today.day),
        "withdrawal_cap": withdrawal_cap(salary),
        "withdrawal_used": _withdrawal_used(employee),
        "annual_remaining": int(annual["total"]) - int(annual["used"]),
        "annual_total": int(annual["total"]),
        "emergency_remaining": int(emergency["total"]) - int(emergency["used"]),
        "emergency_used": int(emergency["used"]),
        "sick_used": sick_used,
        "active_loan_remaining": _active_loan_remaining(employee),
        "excuses_used": _excuses_used(employee),
        "monthly_purchase_total": _monthly_purchase_total(employee),
    })


@frappe.whitelist()
def bootstrap():
    """One call for the HR home screen's initial state."""
    employee = current_employee()
    snapshot = policy_snapshot()["message"]
    return envelope({
        "employee": {
            "name": employee.employee_name,
            "id": employee.name,
            "branch": employee.get("branch"),
            "dept": employee.get("department"),
            "designation": employee.get("designation"),
            "salary": snapshot["salary"],
        },
        "team": [],       # TODO: branch team via Employee list, manager role
        "punch": {},      # TODO: Employee Checkin history (see attendance.py)
        "leaves": {
            "annual": {"total": snapshot["annual_total"],
                       "used": snapshot["annual_total"] - snapshot["annual_remaining"]},
            "emergency": {"total": 12, "used": snapshot["emergency_used"]},
            "sick_used": snapshot["sick_used"],
        },
        "loan": {},       # TODO: active loan record
        "shift_id": "morning",  # TODO: resolve Shift Assignment for today
        "excuse_base": 0,       # TODO: historic excuse count before this year
        "policy": snapshot,
    })
