"""Pure HR policy rules for the Khair Home backend.

This module deliberately has NO Frappe import. It mirrors the Flutter policy
engine (k_h_sales_mobile/lib/app/hr/data/hr_policy_checks.dart) so the same
numbers are enforced on the server. The client engine is for UX only; this one
is authoritative.

Source documents (technical specs/, effective 01/01/2026):
  - نظام الحضور والانصراف وساعات العمل والإجازات  (v1, 22/12/2025)
  - قواعد السحب والخصومات للموظفين                (v2, 09/12/2025)
  - قواعد الحصول على قرض                          (v2, 09/12/2025)

Assumptions are marked ASSUMPTION and listed in docs/hr-api-contract.md §7.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

# --- Constants: each traces to a sentence in a policy document ----------------

WITHDRAWAL_CAP_RATE = 0.40          # "الحد الأقصى للسحب الشهري هو 40٪"
WITHDRAW_START_DAY = 8              # ASSUMPTION: "الأسبوع الثاني والثالث" => days 8-21
WITHDRAW_END_DAY = 21
LOAN_MAX_SALARY_RATE = 0.30         # "30٪ من الراتب × 12 شهرًا"
LOAN_MAX_MONTHS = 12
LOAN_INSTALLMENT_RATE = 0.30        # "اقتطاع شهري ثابت ... بنسبة 30٪"
ANNUAL_LEAVE_DAYS = 30              # "رصيد الإجازة السنوية ثلاثون يومًا"
EMERGENCY_PER_OCCASION = 3          # "لا تزيد عن ثلاثة (3) أيام في المرة الواحدة"
EMERGENCY_PER_YEAR = 12             # "بحد أقصى اثني عشر (12) يومًا في السنة"
SICK_LEAVE_MAX_DAYS = 7             # "الإجازة المرضية لا تزيد عن 7 أيام"
EXCUSE_QUOTA = 10                   # "عدد الأعذار المسموح بها ... هو 10 أعذار فقط"
EMPLOYEE_DISCOUNT_PERCENT = 30.0    # "خصم 30% على منتجات الشركة"
MONTHLY_PURCHASE_LIMIT = 2500.0     # "أقل من أو تساوي (2500 دينار)"
# ASSUMPTION: not in the documents; prototype labels it "افتراض للعرض".
DEFAULT_SHOWROOM_DISCOUNT_PERCENT = 10.0

FRIDAY_WEEKDAY = 4                  # date.weekday(): Monday=0 ... Friday=4


def withdrawal_cap(salary: float) -> float:
    return salary * WITHDRAWAL_CAP_RATE


def max_loan(salary: float) -> float:
    return salary * LOAN_MAX_SALARY_RATE * LOAN_MAX_MONTHS


def loan_installment(salary: float) -> float:
    return salary * LOAN_INSTALLMENT_RATE


def in_withdraw_window(day: int) -> bool:
    return WITHDRAW_START_DAY <= day <= WITHDRAW_END_DAY


def excuses_left(used: int) -> int:
    """Can go negative; exceeding the quota is reported, not blocked."""
    return EXCUSE_QUOTA - used


def work_days(from_date: date, to_date: date) -> int:
    """Inclusive count of days except Friday (matches hrWorkDays in Dart)."""
    if to_date < from_date:
        return 0
    days = 0
    current = from_date
    while current <= to_date:
        if current.weekday() != FRIDAY_WEEKDAY:
            days += 1
        current = date.fromordinal(current.toordinal() + 1)
    return days


def employee_discount_percent(month_total: float, item_price: float,
                              showroom_percent: float) -> float:
    """30% while the running monthly total stays <= 2500, else showroom only."""
    return (EMPLOYEE_DISCOUNT_PERCENT
            if month_total + item_price <= MONTHLY_PURCHASE_LIMIT
            else showroom_percent)


@dataclass(frozen=True)
class PolicyInput:
    """Authoritative values the policy engine needs at one instant.

    Mirrors Dart HrPolicyInput. Built from Frappe records by api/core.py; never
    accept these values from the client.
    """
    salary: float
    in_withdraw_window: bool
    withdrawal_cap: float
    withdrawal_used: float
    annual_remaining: int
    annual_total: int
    emergency_remaining: int
    emergency_used: int
    active_loan_remaining: float
    today: date
    excuses_used: int
    monthly_purchase_total: float
    pending_leave_days: int = 0

    def with_pending_leave_days(self, value: int) -> "PolicyInput":
        return replace(self, pending_leave_days=value)

    @property
    def withdrawal_available(self) -> float:
        return max(0.0, self.withdrawal_cap - self.withdrawal_used)


@dataclass(frozen=True)
class Violation:
    """A failed rule. code is machine-readable, message is Arabic for the UI."""
    code: str
    message: str


def check_withdrawal(inp: PolicyInput, amount: float) -> list[Violation]:
    errors: list[Violation] = []
    if not inp.in_withdraw_window:
        errors.append(Violation("OUTSIDE_WINDOW",
                                "خارج فترة السحب — لن يُقبل الطلب"))
    if amount <= 0:
        errors.append(Violation("INVALID_AMOUNT", "أدخل المبلغ المطلوب"))
    if amount > inp.withdrawal_available:
        errors.append(Violation("CAP_EXCEEDED",
                                f"المجموع بعد الطلب يتجاوز سقف 40٪ "
                                f"({inp.withdrawal_cap:.2f})"))
    return errors


def check_loan(inp: PolicyInput, amount: float, reason: str,
               start_repay: date) -> list[Violation]:
    errors: list[Violation] = []
    max_amount = max_loan(inp.salary)
    if amount <= 0 or amount > max_amount:
        errors.append(Violation("LOAN_MAX_EXCEEDED",
                                f"الحد الأقصى {max_amount:.2f} (30٪ × 12 × الراتب)"))
    if not reason.strip():
        errors.append(Violation("REASON_REQUIRED", "سبب القرض مطلوب كتابياً"))
    if start_repay <= inp.today:
        errors.append(Violation("REPAY_DATE_INVALID",
                                "تاريخ بدء السداد في المستقبل"))
    return errors


def check_leave(inp: PolicyInput, kind: str, from_date: date, to_date: date,
                reason: str, has_attachment: bool) -> list[Violation]:
    errors: list[Violation] = []
    days = work_days(from_date, to_date)
    if days <= 0:
        errors.append(Violation("INVALID_DATES",
                                "تاريخ النهاية يجب أن يكون بعد تاريخ البداية"))

    if kind == "annual":
        available = inp.annual_remaining - inp.pending_leave_days
        if days > available:
            errors.append(Violation("BALANCE_EXCEEDED",
                                    f"الرصيد المتاح {available} يوم فقط"))
    elif kind == "emergency":
        if days > EMERGENCY_PER_OCCASION:
            errors.append(Violation("EMERGENCY_PER_OCCASION",
                                    "الإجازة الطارئة لا تزيد عن 3 أيام في المرة"))
        available = inp.emergency_remaining - inp.pending_leave_days
        if days > available:
            errors.append(Violation("EMERGENCY_PER_YEAR",
                                    "الحد السنوي للإجازة الطارئة 12 يومًا"))
    elif kind == "sick":
        if days > SICK_LEAVE_MAX_DAYS:
            errors.append(Violation("SICK_NOTIFY_MANAGEMENT",
                                    "المدة تتجاوز 7 أيام — سيتم إبلاغ الإدارة"))
        if not has_attachment:
            errors.append(Violation("ATTACHMENT_ADVISED",
                                    "يُنصح بإرفاق تقرير طبي"))

    if not reason.strip():
        errors.append(Violation("REASON_REQUIRED", "سبب الإجازة مطلوب"))
    return errors


def performance_score(attendance: float, punctuality: float,
                      on_time_tasks: float, excess_excuses: int = 0) -> int:
    """Monthly performance score from the prototype (35/25/40 weights).

    The policy document only says exceeding the 10-excuse quota affects the
    QUARTERLY evaluation; the exact weights come from the interactive
    prototype and are therefore marked as an assumption in the contract.
    """
    penalty = max(0, excess_excuses) * 0.03
    raw = max(0.0, min(1.0,
                       attendance * 0.35 + punctuality * 0.25 +
                       on_time_tasks * 0.40 - penalty))
    return round(raw * 100)


def check_excuses(inp: PolicyInput) -> list[Violation]:
    """Exceeding 10 excuses is an accountability matter, not a hard block.

    Policy says it affects the quarterly evaluation and leads to accountability
    with management — so warn, do not reject.
    """
    if inp.excuses_used >= EXCUSE_QUOTA:
        return [Violation("EXCUSE_QUOTA_EXCEEDED",
                          "استُنفدت الأعذار المسموح بها — يُحال للمساءلة مع الإدارة")]
    return []
