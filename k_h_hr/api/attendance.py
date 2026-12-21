"""Attendance check-in/out endpoints (Employee Checkin).

Replaces the mock punch state in HrController. Location and photo evidence
are required by the attendance policy document.
"""

import frappe
from frappe.utils import now_datetime

from ._common import as_date, current_employee, envelope, fail


def _punch(employee, log_type, time_value, date_value, **evidence):
    if not time_value or not date_value:
        fail("VALIDATION_ERROR", "التاريخ والوقت مطلوبان")
    doc = frappe.new_doc("Employee Checkin")
    doc.employee = employee.name
    doc.log_type = log_type      # "IN" / "OUT" in HRMS 14
    doc.time = f"{as_date(date_value)} {time_value}"
    doc.device_id = evidence.get("device_id") or "mobile"
    if evidence.get("latitude") is not None:
        doc.latitude = evidence["latitude"]
    if evidence.get("longitude") is not None:
        doc.longitude = evidence["longitude"]
    # TODO(backend-team): save the uploaded photo as a Frappe File and attach
    # it to this Checkin; verify custom field names for address/area.
    doc.insert(ignore_permissions=False)
    return doc


@frappe.whitelist()
def clock_in(date=None, time=None, latitude=None, longitude=None,
             address=None, photo_url=None, area_id=None):
    employee = current_employee()
    doc = _punch(employee, "IN", time, date, latitude=latitude,
                 longitude=longitude, address=address, photo_url=photo_url,
                 area_id=area_id)
    return envelope({"date": str(as_date(date)), "in_time": time,
                     "out_time": None, "checkin": doc.name})


@frappe.whitelist()
def clock_out(date=None, time=None, latitude=None, longitude=None,
              address=None, photo_url=None):
    employee = current_employee()
    doc = _punch(employee, "OUT", time, date, latitude=latitude,
                 longitude=longitude, address=address, photo_url=photo_url)
    return envelope({"date": str(as_date(date)), "out_time": time,
                     "checkin": doc.name})


@frappe.whitelist()
def history(from_date=None, to_date=None, limit=50):
    employee = current_employee()
    rows = frappe.get_all(
        "Employee Checkin",
        filters={"employee": employee.name,
                 "time": ["between", [from_date, to_date]]},
        fields=["time", "log_type", "latitude", "longitude"],
        order_by="time asc", limit=int(limit),
    )
    return envelope({"days": rows, "total": len(rows)})
