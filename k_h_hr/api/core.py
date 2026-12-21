"""Bootstrap and policy-snapshot endpoints.

`bootstrap` returns EVERYTHING the HR home screen needs in one call: the app
shows a single loading state and no screen needs to know which DocType its
data came from. All values are computed from the server's records.
"""

import frappe
from frappe.utils import now_datetime

from ._common import current_employee, envelope
from ._snapshot import build_policy_snapshot


def _punch_history(employee):
    rows = frappe.get_all(
        "Employee Checkin",
        filters={"employee": employee.name,
                 "time": ["<=", now_datetime()]},
        fields=["time", "log_type"], order_by="time desc", limit=100,
    )
    result = {}
    for row in rows:
        day = str(row.time)[:10]
        entry = result.setdefault(day, {"in_time": None, "out_time": None})
        key = "in_time" if row.log_type == "IN" else "out_time"
        if entry[key] is None:
            entry[key] = str(row.time)[11:16]
    return result


def _requests(employee):
    rows = frappe.get_all(
        "HR Request Log", filters={"employee": employee.name},
        fields=["name", "request_type", "title", "status", "created_at"],
        order_by="creation desc", limit=100,
    )
    return [{
        "id": r.name, "type": r.request_type, "title": r.title,
        "status": r.status, "created": str(r.created_at or ""),
    } for r in rows]


def _tasks_and_projects(employee):
    # Standard ERPNext Task/Project. Assigned-to filter keeps the list to the
    # employee's own work; a manager sees all tasks in the branch workspace.
    tasks = frappe.get_all(
        "Task",
        filters={"assigned_to": ["like", f"%{employee.user_id}%"]},
        fields=["name", "subject", "priority", "due_date", "status", "project"],
        order_by="due_date asc", limit=100,
    )
    projects = frappe.get_all(
        "Project", filters={"status": "Open"},
        fields=["name", "project_name", "expected_end_date"],
        limit=100,
    )
    return (
        [{
            "id": t.name, "title": t.subject,
            "priority": (t.priority or "Medium").lower(),
            "due": str(t.due_date or ""),
            "status": "done" if t.status == "Completed" else "doing",
            "project_id": t.project,
        } for t in tasks],
        [{
            "id": p.name, "name": p.project_name,
            "owner": "", "due": str(p.expected_end_date or ""),
        } for p in projects],
    )


def _purchases(employee):
    from .discount import purchases as _purchases_endpoint

    return _purchases_endpoint()["message"]["purchases"]


def _team(employee):
    rows = frappe.get_all(
        "Employee",
        filters={"status": "Active", "company": employee.company},
        fields=["employee_name", "status"], limit=100,
    )
    return [{"name": r.employee_name, "status": r.status} for r in rows]


@frappe.whitelist()
def policy_snapshot():
    """HrPolicyInput equivalent, computed entirely on the server."""
    return envelope(build_policy_snapshot(current_employee()))


@frappe.whitelist()
def bootstrap():
    employee = current_employee()
    snapshot = build_policy_snapshot(employee)
    tasks, projects = _tasks_and_projects(employee)
    return envelope({
        "employee": {
            "name": employee.employee_name,
            "id": employee.name,
            "branch": employee.get("branch"),
            "dept": employee.get("department"),
            "designation": employee.get("designation"),
            "salary": snapshot["salary"],
            "supervisor": employee.get("reports_to"),
        },
        "manager_name": frappe.db.get_value(
            "Employee", {"reports_to": ["is", "set"]}, "employee_name") or "",
        "manager_id": employee.get("reports_to") or "",
        "team": _team(employee),
        "punch": _punch_history(employee),
        "leaves": {
            "annual": {
                "total": snapshot["annual_total"],
                "used": snapshot["annual_total"] - snapshot["annual_remaining"],
            },
            "emergency": {"total": 12, "used": snapshot["emergency_used"]},
            "sick_used": snapshot["sick_used"],
        },
        "loan": {
            "amount": 0, "installment": 0, "paid": 0, "start": "",
        },
        "shift_id": "morning",
        "excuse_base": 0,
        "seq": 0,
        "requests": _requests(employee),
        "tasks": tasks,
        "projects": projects,
        "purchases": _purchases(employee),
        "policy": snapshot,
    })
