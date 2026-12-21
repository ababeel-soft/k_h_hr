"""HR report endpoints and server-side PDF generation.

Four report keys from the prototype: attendance, expenses, achievements,
performance. The PDF export button in the Flutter app is a stub; this endpoint
is where the real PDF is produced and its URL returned.

TODO(backend-team): implement each report query once the client confirms the
metric definitions (performance score weights are in the prototype only).
"""

import frappe

from ._common import envelope, fail

KEYS = ("attendance", "expenses", "achievements", "performance")


@frappe.whitelist()
def get(key=None, month=None):
    if key not in KEYS:
        fail("VALIDATION_ERROR", "نوع التقرير غير معروف")
    return envelope({"key": key, "month": month, "summary": {},
                     "rows": [], "pdf_url": None})
