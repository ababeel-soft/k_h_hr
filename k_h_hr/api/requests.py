"""HR request endpoints: leave, absence, excuses, overtime, withdrawal, loan.

All seven types are DocTypes; the client never chooses the approval chain.
The server re-evaluates policy rules even when the client sends `checks`.
See docs/hr-api-contract.md §5.3 for the payload.
"""

from datetime import date

import frappe

from ._common import as_date, current_employee, envelope, fail, fail_violations
from .core import policy_snapshot as _snapshot_endpoint
from .policy import (
    PolicyInput,
    check_excuses,
    check_leave,
    check_loan,
    check_withdrawal,
)

DOCTYPE = {
    "leave": "Leave Application",
    "absence": "Leave Application",
    "attendance": "Attendance Request",
    "overtime": None,        # TODO(backend-team): custom DocType name
    "withdrawal": "Employee Advance",
    "withdrawal_ex": "Employee Advance",
    "loan": "Loan Application",
}

# Approval chain from the prototype. Server-owned; the client is told only.
CHAIN = {
    "leave": ["Supervisor", "HR"],
    "absence": ["Supervisor", "HR"],
    "attendance": ["Supervisor"],
    "overtime": ["Supervisor"],
    "withdrawal": ["Branch Manager"],
    "withdrawal_ex": ["Branch Manager", "Company Management"],
    "loan": ["Company Management"],
}


def _snapshot_input() -> PolicyInput:
    snap = _snapshot_endpoint()["message"]
    today = as_date(snap["today"])
    return PolicyInput(
        salary=float(snap["salary"]),
        in_withdraw_window=bool(snap["in_withdraw_window"]),
        withdrawal_cap=float(snap["withdrawal_cap"]),
        withdrawal_used=float(snap["withdrawal_used"]),
        annual_remaining=int(snap["annual_remaining"]),
        annual_total=int(snap["annual_total"]),
        emergency_remaining=int(snap["emergency_remaining"]),
        emergency_used=int(snap["emergency_used"]),
        active_loan_remaining=float(snap["active_loan_remaining"]),
        today=today,
        excuses_used=int(snap["excuses_used"]),
        monthly_purchase_total=float(snap["monthly_purchase_total"]),
    )


def _validate(inp: PolicyInput, request_type: str, fields: dict) -> None:
    """Authoritative re-check. Client checks are informational only."""
    if request_type in ("leave", "absence"):
        kind = fields.get("kind") or "annual"
        fail_violations(check_leave(
            inp, kind, as_date(fields.get("from")), as_date(fields.get("to")),
            fields.get("reason") or "", bool(fields.get("attachment")),
        ))
    elif request_type == "attendance":
        fail_violations(check_excuses(inp))
    elif request_type in ("withdrawal", "withdrawal_ex"):
        # Only standard requests are cap-checked; the exception form is a
        # documented escape hatch whose approval chain is still open (§7.3).
        if request_type == "withdrawal":
            fail_violations(check_withdrawal(
                inp, float(fields.get("amount") or 0)))
    elif request_type == "loan":
        fail_violations(check_loan(
            inp, float(fields.get("amount") or 0),
            fields.get("reason") or "", as_date(fields.get("start_repay"))))


@frappe.whitelist()
def list_requests(status=None, request_type=None, limit=50, offset=0):
    filters = {}
    if status:
        filters["status"] = status
    if request_type:
        filters["custom_hr_type"] = request_type  # TODO: confirm field name
    rows = frappe.get_all(
        "HR Request Log",  # TODO(backend-team): custom log DocType or union query
        filters=filters,
        fields=["name", "title", "status", "creation"],
        limit=int(limit), start=int(offset),
    )
    return envelope({"requests": rows, "total": frappe.db.count(
        "HR Request Log", filters)})


@frappe.whitelist()
def submit_request(type=None, title=None, reason=None, **fields):
    if type not in DOCTYPE:
        fail("VALIDATION_ERROR", "نوع الطلب غير معروف")
    doctype = DOCTYPE[type]
    if not doctype:
        fail("NOT_IMPLEMENTED", "هذا النوع يحتاج DocType مخصصاً بعد")

    inp = _snapshot_input()
    fields.update({"reason": reason})
    _validate(inp, type, fields)

    employee = current_employee()
    doc = frappe.new_doc(doctype)
    doc.employee = employee.name
    doc.company = employee.company
    doc.posting_date = inp.today

    if type in ("leave", "absence"):
        doc.leave_type = fields.get("kind") or "Annual Leave"
        doc.from_date = fields.get("from")
        doc.to_date = fields.get("to")
        doc.description = reason
    elif type == "attendance":
        doc.attendance_date = fields.get("date")
        # TODO(backend-team): map excuse_kind to Attendance Request fields
    elif type in ("withdrawal", "withdrawal_ex", "loan"):
        doc.advance_amount = fields.get("amount")
        doc.reason = reason
        # TODO(backend-team): loan-specific fields (repayment start/installment)

    # Compliance record: store the client's policy checks as information.
    doc.custom_hr_policy_checks = frappe.as_json(fields.get("checks") or [])
    doc.custom_hr_request_type = type
    doc.custom_hr_chain = frappe.as_json(CHAIN[type])
    doc.insert(ignore_permissions=False)

    return envelope({
        "id": doc.name, "type": type, "title": title or doc.name,
        "status": "pending", "created": str(doc.creation),
        "steps": [{"who": who, "status": "pending"} for who in CHAIN[type]],
    })


@frappe.whitelist()
def cancel_request(id=None):
    if not id:
        fail("VALIDATION_ERROR", "معرّف الطلب مطلوب")
    # TODO(backend-team): implement per-DocType cancel; only the owner may cancel
    # and only while the request is pending.
    fail("NOT_IMPLEMENTED", "إلغاء الطلبات سيُضاف مع DocType السجل المخصص")


@frappe.whitelist()
def decide_request(id=None, approved=0, comment=None):
    """Approve/reject the CURRENT step. Role check is server-owned."""
    if not id:
        fail("VALIDATION_ERROR", "معرّف الطلب مطلوب")
    # TODO(backend-team): load the request, find its current step from
    # custom_hr_chain, require the matching Frappe Role, then update status and
    # notify the employee. Never let the client send the next approver.
    fail("NOT_IMPLEMENTED", "مسار الموافقات سيُضاف مع DocType السجل المخصص")
