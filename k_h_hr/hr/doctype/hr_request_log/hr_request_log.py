"""One row per mobile HR request, independent of the target HRMS DocType.

The actual business record is a standard DocType (Leave Application, Employee
Advance, Loan Application, ...) referenced by source_doctype/source_name. This
log carries the mobile-specific approval chain, policy-check record and status
so the app can list every request type from one endpoint.
"""

import frappe
from frappe.model.document import Document


class HRRequestLog(Document):
    def before_insert(self):
        if not self.created_at:
            self.created_at = frappe.utils.now_datetime()
        if not self.employee_name and self.employee:
            self.employee_name = frappe.db.get_value(
                "Employee", self.employee, "employee_name"
            )
