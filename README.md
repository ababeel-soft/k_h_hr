# k_h_hr — Khair Home HR backend

**Status: scaffold, not deployed.** HR only. No sales, warehouse, driver or
installer endpoints belong here.

This app implements the backend half of `docs/hr-api-contract.md` on a Frappe
14 bench (live bench: `K_H_14`, Frappe 14.101.1 / ERPNext 14.92.14 /
HRMS 14.38.1). Frappe/ERPNext/HRMS DocTypes remain the system of record.

## What is ready

- `k_h_hr/api/policy.py` — authoritative, pure policy rules mirroring the
  Flutter engine and the three client policy documents. Covered by 17 unit
  tests in `k_h_hr/tests/test_policy.py` (no bench required).
- `k_h_hr/api/core.py` — `policy_snapshot` and `bootstrap`, computing salary,
  balances, withdrawal usage and "today" on the server.
- `k_h_hr/api/attendance.py` — clock in/out via `Employee Checkin`.
- `k_h_hr/api/requests.py` — validation and DocType mapping for all seven HR
  request types, with the prototype's approval chain kept server-side.
- `k_h_hr/api/tasks.py`, `discount.py`, `notifications.py`, `reports.py` —
  endpoint surfaces with explicit TODOs for client-specific DocTypes/fields.

## What is deliberately NOT finished

Search `TODO(backend-team):` for the exact list. The main open items:

1. An `HR Request Log` DocType to list requests across several standard DocTypes.
2. Per-DocType cancel and the approval workflow with role checks and notifications.
3. Custom DocTypes: Overtime Request, in-app Notification, withdrawal exception.
4. Confirmation of client-specific field names (Employee→Customer link, leave
   types, loan outstanding field, shift assignment).
5. Real showroom discount source and the four report metric definitions.

Endpoints marked `NOT_IMPLEMENTED` fail explicitly rather than returning
plausible-but-wrong data. Do not ship them as-is.

## Verify locally (no bench needed)

```bash
# from the app root (the directory containing the inner k_h_hr/ package)
PYTHONPATH=. python3 -m unittest discover -s k_h_hr/tests -t . -v
python3 -m compileall -q k_h_hr
```

## Install on the live bench (not yet done)

```bash
# as frappe user, in /home/frappe/projects/KHAIR_HOME_14
bench get-app k_h_hr /path/to/k_h_hr
bench --site K_H_14 install-app k_h_hr
bench --site K_H_14 migrate
bench build
```
