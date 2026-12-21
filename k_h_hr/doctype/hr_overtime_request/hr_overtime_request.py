"""Overtime is not a standard HRMS DocType in v14, so it lives here.

The policy document requires PRIOR supervisor approval and financial
compensation; the workflow is enforced by k_h_hr.api.requests, not by this
class, so the same rule applies whether the request came from mobile or desk.
"""

from frappe.model.document import Document


class HROvertimeRequest(Document):
    pass
