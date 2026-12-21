"""In-app notification endpoints.

Push delivery is delegated to the existing firebase_notification app on this
bench; this module only serves the notification inbox for the HR module.

TODO(backend-team): create the notification DocType with fields matching the
prototype (audience, text, at, read, icon). Until then the read endpoints
return an empty inbox rather than failing the whole HR screen.
"""

import frappe

from ._common import envelope


@frappe.whitelist()
def list_notifications(audience="employee", limit=50, offset=0):
    rows = []  # TODO: query the notification DocType
    return envelope({"notifications": rows, "unread_count": 0,
                     "total": 0})


@frappe.whitelist()
def mark_read(audience="employee"):
    return envelope({"ok": True})
