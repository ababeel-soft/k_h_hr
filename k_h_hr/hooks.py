"""Minimal hooks for the HR app.

No DocType overrides, fixtures or scheduled jobs yet. The HR app only adds
whitelisted API methods; Frappe/ERPNext/HRMS remain the system of record.
"""

app_name = "k_h_hr"
app_title = "Khair Home HR"
app_description = "HR mobile API for Khair Home (HR only; no sales/warehouse)"
app_publisher = "Ababeel Soft"
app_email = "soft@ababeel.ly"
app_license = "MIT"

required_apps = ["frappe", "erpnext", "hrms"]

# Scheduled tasks: none yet. The four policy resets (annual leave/year,
# emergency leave/year, monthly withdrawal cap, monthly discount limit) are
# derived from dates on read and do not need a job.

doc_events = {}
override_whitelisted_methods = {}
