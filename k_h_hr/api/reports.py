"""Four HR reports for the mobile app.

Report keys and the PDF-export stub come from the interactive prototype.
Numbers are computed from Frappe/HRMS records on the server, never from the
client's mock data. `pdf_url` is null until a print format is configured;
the app must handle that without breaking the screen.
"""

from datetime import date

import frappe
from frappe.utils import now_datetime

from ._common import current_employee, envelope, fail
from .policy import performance_score

KEYS = ("attendance", "expenses", "achievements", "performance")


def _month_range(month):
    year, mon = (int(p) for p in month.split("-")[:2])
    start = date(year, mon, 1)
    end = date(year + (mon == 12), 1 if mon == 12 else mon + 1, 1)
    return start, end


def _attendance(employee, start, end):
    rows = frappe.get_all(
        "Employee Checkin",
        filters={"employee": employee.name,
                 "time": ["between", [str(start), str(end)]]},
        fields=["time", "log_type"], limit=1000,
    )
    days = {}
    for r in rows:
        day_key = str(r.time)[:10]
        days.setdefault(day_key, {"in": None, "out": None})
        key = "in" if r.log_type == "IN" else "out"
        if days[day_key][key] is None:
            days[day_key][key] = str(r.time)[11:16]
    present = sum(1 for v in days.values() if v["in"])
    late = 0
    for v in days.values():
        if v["in"] and v["in"] > "11:00":
            late += 1
    return {
        "summary": {"days": len(days), "present": present, "late": late},
        "rows": [{"date": d, **v} for d, v in sorted(days.items())],
    }


def _expenses(employee, start, end):
    rows = frappe.get_all(
        "Employee Advance",
        filters={"employee": employee.name, "docstatus": 1,
                 "posting_date": ["between", [str(start), str(end)]]},
        fields=["posting_date", "advance_amount", "reason"], limit=500,
    )
    items = [{
        "date": str(r.posting_date), "title": r.reason or "سلفة",
        "amount": float(r.advance_amount or 0),
    } for r in rows]
    return {
        "summary": {"total": len(items),
                    "amount": sum(i["amount"] for i in items)},
        "rows": items,
    }


def _achievements(employee, start, end):
    rows = frappe.get_all(
        "Task",
        filters={"modified": ["between", [str(start), str(end)]]},
        fields=["subject", "status", "due_date"], limit=500,
    )
    done = sum(1 for r in rows if r.status == "Completed")
    return {
        "summary": {"tasks": len(rows), "done": done},
        "rows": [{
            "title": r.subject, "status": r.status,
            "due": str(r.due_date or ""),
        } for r in rows],
    }


def _performance(employee, start, end):
    att = _attendance(employee, start, end)
    ach = _achievements(employee, start, end)
    total_days = max(1, att["summary"]["days"])
    attendance_ratio = att["summary"]["present"] / total_days
    punctuality = 1 - (att["summary"]["late"] / total_days)
    total_tasks = max(1, ach["summary"]["tasks"])
    on_time = ach["summary"]["done"] / total_tasks
    excuses = int(frappe.db.count(
        "Attendance Request",
        {"employee": employee.name,
         "creation": [">=", str(start)]},
    ) or 0)
    score = performance_score(attendance_ratio, punctuality, on_time,
                              excess_excuses=max(0, excuses - 10))
    return {
        # Weights (35/25/40) are from the prototype, not the policy docs.
        "summary": {"score": score, "attendance": round(attendance_ratio, 2),
                    "punctuality": round(punctuality, 2),
                    "on_time_tasks": round(on_time, 2),
                    "assumption": "weights from prototype"},
        "rows": [],
    }


@frappe.whitelist()
def get(key=None, month=None):
    if key not in KEYS:
        fail("VALIDATION_ERROR", "نوع التقرير غير معروف")
    month = month or now_datetime().strftime("%Y-%m")
    start, end = _month_range(month)
    employee = current_employee()
    builder = {
        "attendance": _attendance,
        "expenses": _expenses,
        "achievements": _achievements,
        "performance": _performance,
    }[key]
    payload = builder(employee, start, end)
    return envelope({
        "key": key, "month": month,
        "summary": payload["summary"], "rows": payload["rows"],
        "pdf_url": None,
    })
