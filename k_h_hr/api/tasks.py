"""Task and project endpoints.

TODO(backend-team): confirm whether the client uses standard ERPNext Task and
Project or custom DocTypes. The prototype shows task status, priority, due date
and a project progress ring; no further business rules are documented.
"""

import frappe

from ._common import envelope, fail


@frappe.whitelist()
def list_tasks(status=None, limit=50, offset=0):
    filters = {}
    if status:
        filters["status"] = status
    tasks = frappe.get_all(
        "Task", filters=filters,
        fields=["name", "subject", "priority", "due_date", "status", "project"],
        limit=int(limit), start=int(offset),
    )
    projects = frappe.get_all(
        "Project", filters={"status": "Open"},
        fields=["name", "project_name", "expected_end_date", "user_id"],
        limit=int(limit), start=int(offset),
    )
    return envelope({"tasks": tasks, "projects": projects,
                     "total": len(tasks)})


@frappe.whitelist()
def create_task(title=None, priority="Medium", due=None, project_id=None):
    if not title or not due:
        fail("VALIDATION_ERROR", "العنوان والاستحقاق مطلوبان")
    doc = frappe.new_doc("Task")
    doc.subject = title
    doc.priority = priority
    doc.due_date = due
    if project_id:
        doc.project = project_id
    doc.insert(ignore_permissions=False)
    return envelope({"id": doc.name, "title": doc.subject,
                     "priority": doc.priority, "due": str(doc.due_date),
                     "status": "doing", "project_id": project_id})


@frappe.whitelist()
def set_status(id=None, status=None):
    if status not in ("doing", "done"):
        fail("VALIDATION_ERROR", "حالة غير صالحة")
    doc = frappe.get_doc("Task", id)
    doc.status = "Completed" if status == "done" else "Open"
    doc.save(ignore_permissions=False)
    return envelope({"id": doc.name, "status": status})
