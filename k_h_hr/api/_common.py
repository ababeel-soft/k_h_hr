"""Shared helpers for the whitelisted HR endpoints.

Every failure uses one error strategy (docs/hr-api-contract.md §4): a
frappe.ValidationError whose message starts with a machine-readable code.
The Flutter adapter maps that prefix to HrRepositoryException.code.
"""

import frappe
from frappe.utils import getdate

from .policy import Violation


def fail(code: str, message: str) -> None:
    raise frappe.ValidationError(f"{code}: {message}")


def fail_violations(violations: list[Violation]) -> None:
    if violations:
        # POLICY_VIOLATION is a client-contract code; the detailed Arabic rule
        # text is joined so the employee sees exactly what failed.
        fail("POLICY_VIOLATION", "؛ ".join(v.message for v in violations))


def envelope(data):
    """Frappe's default success envelope: the payload is inside `message`."""
    return {"message": data}


def current_employee():
    """Resolve the logged-in Frappe user to a single active Employee."""
    rows = frappe.get_all(
        "Employee",
        filters={"user_id": frappe.session.user, "status": "Active"},
        fields=["name", "employee_name"],
        limit=1,
    )
    if not rows:
        fail("FORBIDDEN", "لا يوجد موظف نشط مرتبط بهذا المستخدم")
    return frappe.get_doc("Employee", rows[0].name)


def require_role(role: str) -> None:
    if not frappe.has_role(role):
        fail("FORBIDDEN", "لا تملك صلاحية لتنفيذ هذا الإجراء")


def as_date(value) -> object:
    try:
        return getdate(value)
    except Exception:
        fail("VALIDATION_ERROR", "تاريخ غير صالح")
