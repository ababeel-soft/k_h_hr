"""Configuration for the custom HR rules that are not in the policy docs.

Most importantly the showroom/customer discount rate: the prototype guessed
10% and labelled it an assumption. Operations must set the real value here.
"""

from frappe.model.document import Document


class KHHRSettings(Document):
    pass
