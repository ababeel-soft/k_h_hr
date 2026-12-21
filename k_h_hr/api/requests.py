"""HR request endpoints: all seven mobile request types.

Design (see docs/hr-api-contract.md §5.3):
  * The business record is a STANDARD Frappe/HRMS DocType wherever possible.
  * `HR Request Log` is the single mobile-facing list across all types; it
    carries the approval chain, the steps and the client's policy-check record.
  * The SERVER owns the chain. The client never sends who approves next.
  * Role checks happen here, not in Flutter. Flutter's `role` is a preview UI
    toggle and must never grant authority.

Notifications are deliberately out of scope for this change; the approval
functions return the updated request and the notification app can be wired
later without changing the contract.
"""

import json
from datetime import date

import frappe
from frappe.utils import now_datetime

from ._common import as_date, current_employee, envelope, fail, fail_violations
from ._snapshot import build_policy_snapshot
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
    "overtime": "HR Overtime Request",
    "withdrawal": "Employee Advance",
    "withdrawal_ex": "Employee Advance",
    "loan": "Loan Application",
}

# Approver labels from the interactive prototype. The chain is server-owned.
CHAIN = {
    "leave": ["المشرف المباشر", "الموارد البشرية"],
    "absence": ["المشرف المباشر", "الموارد البشرية"],
    "attendance": ["المشرف المباشر"],
    "overtime": ["المشرف المباشر"],
    "withdrawal": ["مدير الفرع"],
    "withdrawal_ex": ["مدير الفرع", "إدارة الشركة"],
    "loan": ["إدارة الشركة"],
}

# Map an approver label to a Frappe Role that must be present on the user.
# The client's Khair site has: Branch Manager, HR Manager, System Manager.
# Adjust here if the client uses different role names — do NOT move this
# decision into the app.
ROLE_FOR_STEP = {
    "المشرف المباشر": "HR Manager",
    "الموارد البشرية": "HR Manager",
    "مدير الفرع": "Branch Manager",
    "إدارة الشركة": "System Manager",
}


def _snapshot_input() -> PolicyInput:
    snap = build_policy_snapshot(current_employee())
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


def _set(doc, field, value):
    """Set a field only when it exists on this site's DocType.

    Client-specific customisations differ between sites; an unknown field is
    skipped rather than crashing a request that is otherwise valid.
    """
    if value is not None and doc.meta.has_field(field):
        doc.set(field, value)


def _validate(inp: PolicyInput, request_type: str, fields: dict) -> None:
    if request_type in ("leave", "absence"):
        kind = fields.get("kind") or "annual"
        fail_violations(check_leave(
            inp, kind, as_date(fields.get("from")), as_date(fields.get("to")),
            fields.get("reason") or "", bool(fields.get("attachment")),
        ))
    elif request_type == "attendance":
        fail_violations(check_excuses(inp))
    elif request_type == "withdrawal":
        # The above-cap exception is a separate, documented escape hatch:
        # it is not cap-checked but needs the longer approval chain.
        fail_violations(check_withdrawal(inp, float(fields.get("amount") or 0)))
    elif request_type == "loan":
        fail_violations(check_loan(
            inp, float(fields.get("amount") or 0),
            fields.get("reason") or "", as_date(fields.get("start_repay"))))


def _create_source(request_type, employee, fields, reason, amount):
    """Create the underlying HRMS / custom DocType and return it."""
    doctype = DOCTYPE[request_type]
    doc = frappe.new_doc(doctype)
    _set(doc, "employee", employee.name)
    _set(doc, "employee_name", employee.employee_name)
    _set(doc, "company", employee.company)
    _set(doc, "posting_date", now_datetime().date())
    _set(doc, "reason", reason)
    _set(doc, "description", reason)

    if request_type in ("leave", "absence"):
        # Confirm the client's Leave Type names; fall back to a generic name.
        _set(doc, "leave_type",
             "Leave Without Pay" if request_type == "absence"
             else (fields.get("kind") or "Annual Leave"))
        _set(doc, "from_date", fields.get("from"))
        _set(doc, "to_date", fields.get("to"))
    elif request_type == "attendance":
        _set(doc, "attendance_date", fields.get("date"))
        # Excuse kind (late/early/missing) has no standard field: stored in
        # the request log's policy_checks and reason text.
    elif request_type == "overtime":
        _set(doc, "date", fields.get("date"))
        _set(doc, "from_time", fields.get("from_time"))
        _set(doc, "to_time", fields.get("to_time"))
        _set(doc, "hours", float(fields.get("hours") or 0))
        _set(doc, "task", fields.get("task"))
    elif request_type in ("withdrawal", "withdrawal_ex", "loan"):
        _set(doc, "advance_amount", amount)
        _set(doc, "amount", amount)
        _set(doc, "start_repay", fields.get("start_repay"))

    doc.insert(ignore_permissions=False)
    return doc


def _log_to_response(log):
    """HR Request Log -> the HrRequest JSON shape in the contract."""
    steps = [
        {
            "who": s.who,
            "status": s.status,
            "at": str(s.at) if s.at else None,
            "by": s.by,
        }
        for s in (log.steps or [])
    ]
    return {
        "id": log.name,
        "type": log.request_type,
        "emp": log.employee_name or log.employee,
        "title": log.title,
        "created": str(log.created_at or log.creation),
        "status": log.status,
        "steps": steps,
        "checks": json.loads(log.policy_checks or "[]"),
        "amount": float(log.amount or 0) or None,
        "reason": log.reason,
    }


@frappe.whitelist()
def list_requests(status=None, request_type=None, limit=50, offset=0):
    filters = {}
    if status:
        filters["status"] = status
    if request_type:
        filters["request_type"] = request_type
    rows = frappe.get_all(
        "HR Request Log", filters=filters,
        fields=["name", "request_type", "title", "status", "created_at"],
        order_by="creation desc", limit=int(limit), start=int(offset),
    )
    return envelope({
        "requests": rows,
        "total": frappe.db.count("HR Request Log", filters),
    })


@frappe.whitelist()
def submit_request(type=None, title=None, reason=None, checks=None, **fields):
    if type not in DOCTYPE:
        fail("VALIDATION_ERROR", "نوع الطلب غير معروف")

    inp = _snapshot_input()
    _validate(inp, type, fields)
    employee = current_employee()
    amount = float(fields.get("amount") or 0) or None
    source = _create_source(type, employee, fields, reason, amount)

    log = frappe.new_doc("HR Request Log")
    log.employee = employee.name
    log.employee_name = employee.employee_name
    log.request_type = type
    log.title = title or source.name
    log.status = "pending"
    log.source_doctype = source.doctype
    log.source_name = source.name
    log.reason = reason
    log.amount = amount
    log.created_at = now_datetime()
    log.approval_chain = json.dumps(CHAIN[type], ensure_ascii=False)
    log.policy_checks = json.dumps(checks or [], ensure_ascii=False)
    for who in CHAIN[type]:
        log.append("steps", {"who": who, "status": "pending"})
    log.insert(ignore_permissions=False)

    return envelope(_log_to_response(log))


@frappe.whitelist()
def cancel_request(id=None):
    """Only the owner may cancel, and only while the request is pending."""
    if not id:
        fail("VALIDATION_ERROR", "معرّف الطلب مطلوب")
    log = frappe.get_doc("HR Request Log", id)
    if log.employee != current_employee().name:
        fail("FORBIDDEN", "يمكن فقط لصاحب الطلب إلغاؤه")
    if log.status != "pending":
        fail("CONFLICT", "لا يمكن إلغاء طلب تمت الموافقة عليه أو رفضه")
    log.status = "cancelled"
    log.save(ignore_permissions=False)
    if log.source_doctype and log.source_name:
        source = frappe.get_doc(log.source_doctype, log.source_name)
        if source.docstatus == 0:
            source.delete(ignore_permissions=True)
    return envelope({"ok": True})


@frappe.whitelist()
def decide_request(id=None, approved=0, comment=None):
    """Approve/reject the CURRENT step; the next approver comes from CHAIN."""
    if not id:
        fail("VALIDATION_ERROR", "معرّف الطلب مطلوب")
    log = frappe.get_doc("HR Request Log", id)
    if log.status != "pending":
        fail("CONFLICT", "تم حسم هذا الطلب بالفعل")

    pending = [s for s in (log.steps or []) if s.status == "pending"]
    if not pending:
        fail("VALIDATION_ERROR", "لا توجد خطوة موافقة معلّقة")
    step = pending[0]
    role = ROLE_FOR_STEP.get(step.who, "HR Manager")
    if not frappe.has_role(role):
        fail("FORBIDDEN", f"هذه الخطوة تتطلب صلاحية {role}")

    step.status = "approved" if int(approved) else "rejected"
    step.at = now_datetime()
    step.by = frappe.session.user

    remaining = [s for s in log.steps if s.status == "pending"]
    if step.status == "rejected" or not remaining:
        log.status = "rejected" if step.status == "rejected" else "approved"
        if log.status == "approved" and log.request_type in (
                "leave", "absence"):
            # Balances are authoritative in HRMS; the leave application is
            # submitted so its ledger entries are created by HRMS itself.
            source = frappe.get_doc(log.source_doctype, log.source_name)
            if source.docstatus == 0 and source.doctype == "Leave Application":
                source.submit()
    log.save(ignore_permissions=False)
    return envelope(_log_to_response(log))
