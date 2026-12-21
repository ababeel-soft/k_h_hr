# k_h_hr — Khair Home HR backend

**Status: deployed on the live `K_H_14` bench.** HR only. No sales, warehouse,
driver or installer endpoints belong here.

### Deployment record (2026-12-21)

- Installed: `bench get-app k_h_hr https://github.com/ababeel-soft/k_h_hr.git`
  then `bench --site K_H_14 install-app k_h_hr`.
- Verified installed in the site DB via `bench --site K_H_14 execute
  frappe.get_installed_apps` (k_h_hr is in the list).
- `bench build --app k_h_hr` succeeds.
- `bench --site K_H_14 migrate` created all four DocTypes: HR Request Log,
  HR Approval Step, HR Overtime Request, KH HR Settings.
- `bench --site K_H_14 run-tests --app k_h_hr` → 19 tests, OK.
- `bench --site K_H_14 execute k_h_hr.api.core.policy_snapshot` reaches the
  endpoint and returns the designed `FORBIDDEN` error for an Administrator
  session with no linked Employee — expected, not a defect.
- `bench --site K_H_14 execute k_h_hr.api.discount.showroom_percent` returns
  `{"percent": 10, "is_assumption": true}` until operations saves the real
  rate in KH HR Settings.

### Which `order_k_h` is authoritative

`apps/order_k_h` is the live one: commits through 2026-11-26, uncommitted new
DocTypes (`inter_warehouse_transfer`, `children_items`), test files from
2026-12-15, and a JS bundle rebuilt on 2026-12-21. `apps/order_k_h_new` is a
stale clone (last real change 2026-11-26, no tests, no working changes) AND is
broken: its folder is `order_k_h_new` but its Python package is `order_k_h`,
which makes `bench` fail with `ModuleNotFoundError: No module named
'order_k_h_new'`.

`order_k_h_new` has therefore been REMOVED FROM `sites/apps.txt` only — no
files or code were deleted. If the team decides it is needed, restore its line
and fix the package/`modules.txt` mismatch first.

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

## What is implemented (2026-12-21)

- `HR Request Log` + child `HR Approval Step`: one mobile-facing list across
  all seven request types, with the server-owned chain and policy-check record.
- `HR Overtime Request` custom DocType (HRMS v14 has no Overtime Request).
- `KH HR Settings` Single: authoritative showroom discount rate; the response
  flags `is_assumption` until operations sets a real value.
- `requests.py`: create/submit, list, cancel and approve/reject with Frappe
  role checks. The client never chooses the next approver.
- `core.bootstrap`: employee, team, punches, balances, requests, tasks,
  projects, purchases and the authoritative policy snapshot in one call.
- `reports.py`: all four report payloads computed from Frappe records.
- `discount.py`: purchases and configurable rates.

## Still open (client / dev-team decisions)

1. **Notifications** — deliberately out of scope for this change.
2. **Showroom discount** — set the real value in KH HR Settings; the 10%
   default is the prototype's assumption.
3. **Report weights** — 35/25/40 come from the prototype, not the policy docs.
4. **Client field names** — leave type names, Employee→Customer link and loan
   outstanding field are matched defensively; confirm them on the live site.
5. **Approval role mapping** — `ROLE_FOR_STEP` in requests.py assumes
   `HR Manager`, `Branch Manager`, `System Manager`; adjust if the client uses
   different role names.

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
