"""Unit tests for the authoritative server-side HR policy rules.

Pure Python, no Frappe and no database. Run with:
    python3 -m unittest discover -s k_h_hr/tests -v
"""

import unittest
from datetime import date

from k_h_hr.api.policy import (
    EMPLOYEE_DISCOUNT_PERCENT,
    EXCUSE_QUOTA,
    PolicyInput,
    check_excuses,
    check_leave,
    check_loan,
    check_withdrawal,
    employee_discount_percent,
    in_withdraw_window,
    max_loan,
    performance_score,
    work_days,
)


def make_input(**overrides) -> PolicyInput:
    values = dict(
        salary=1000.0,
        in_withdraw_window=True,
        withdrawal_cap=400.0,
        withdrawal_used=0.0,
        annual_remaining=30,
        annual_total=30,
        emergency_remaining=12,
        emergency_used=0,
        active_loan_remaining=0.0,
        today=date(2026, 1, 10),
        excuses_used=0,
        monthly_purchase_total=0.0,
    )
    values.update(overrides)
    return PolicyInput(**values)


class WithdrawalRules(unittest.TestCase):
    def test_cap_is_40_percent_of_salary(self):
        from k_h_hr.api.policy import withdrawal_cap
        self.assertEqual(withdrawal_cap(1000), 400)

    def test_window_is_days_8_to_21(self):
        self.assertFalse(in_withdraw_window(7))
        self.assertTrue(in_withdraw_window(8))
        self.assertTrue(in_withdraw_window(21))
        self.assertFalse(in_withdraw_window(22))

    def test_outside_window_rejects_request(self):
        errors = check_withdrawal(make_input(in_withdraw_window=False), 100)
        self.assertTrue(any(e.code == "OUTSIDE_WINDOW" for e in errors))

    def test_multiple_withdrawals_respect_monthly_cap(self):
        inp = make_input(withdrawal_cap=600, withdrawal_used=500)
        self.assertTrue(any(e.code == "CAP_EXCEEDED"
                            for e in check_withdrawal(inp, 150)))
        self.assertFalse(check_withdrawal(inp, 100))

    def test_positive_amount_required(self):
        self.assertTrue(any(e.code == "INVALID_AMOUNT"
                            for e in check_withdrawal(make_input(), 0)))


class LoanRules(unittest.TestCase):
    def test_max_is_30_percent_times_12(self):
        self.assertEqual(max_loan(1000), 3600)
        self.assertEqual(max_loan(1500), 5400)

    def test_amount_above_max_is_rejected(self):
        errors = check_loan(make_input(), 3601, "سبب", date(2026, 2, 1))
        self.assertTrue(any(e.code == "LOAN_MAX_EXCEEDED" for e in errors))

    def test_exact_max_is_accepted(self):
        self.assertEqual(check_loan(make_input(), 3600, "سبب",
                                    date(2026, 2, 1)), [])

    def test_reason_and_future_start_required(self):
        errors = check_loan(make_input(), 500, "   ", date(2026, 1, 9))
        codes = {e.code for e in errors}
        self.assertIn("REASON_REQUIRED", codes)
        self.assertIn("REPAY_DATE_INVALID", codes)


class LeaveRules(unittest.TestCase):
    def test_friday_is_not_a_working_day(self):
        self.assertEqual(work_days(date(2026, 1, 16), date(2026, 1, 17)), 1)

    def test_annual_balance_cannot_be_exceeded(self):
        inp = make_input(annual_remaining=3)
        errors = check_leave(inp, "annual", date(2026, 1, 11),
                             date(2026, 1, 15), "سفر", False)
        self.assertTrue(any(e.code == "BALANCE_EXCEEDED" for e in errors))

    def test_pending_leave_reserves_balance(self):
        inp = make_input(annual_remaining=21, pending_leave_days=5)
        errors = check_leave(inp, "annual", date(2026, 1, 11),
                             date(2026, 1, 31), "سفر", False)
        self.assertTrue(any(e.code == "BALANCE_EXCEEDED" for e in errors))

    def test_emergency_limits(self):
        # Jan 11-31 has 18 working days, exceeding both limits.
        errors = check_leave(make_input(), "emergency", date(2026, 1, 11),
                             date(2026, 1, 31), "ظرف", False)
        self.assertTrue(any(e.code == "EMERGENCY_PER_OCCASION" for e in errors))
        self.assertTrue(any(e.code == "EMERGENCY_PER_YEAR" for e in errors))

    def test_sick_over_seven_days_notifies_management(self):
        errors = check_leave(make_input(), "sick", date(2026, 1, 11),
                             date(2026, 1, 20), "مرض", True)
        self.assertTrue(any(e.code == "SICK_NOTIFY_MANAGEMENT" for e in errors))

    def test_invalid_dates_rejected(self):
        errors = check_leave(make_input(), "annual", date(2026, 1, 20),
                             date(2026, 1, 11), "سفر", False)
        self.assertTrue(any(e.code == "INVALID_DATES" for e in errors))


class PerformanceScore(unittest.TestCase):
    def test_weights_follow_the_prototype(self):
        # 0.35*1 + 0.25*1 + 0.40*1 = 1.0 -> 100
        self.assertEqual(performance_score(1.0, 1.0, 1.0), 100)

    def test_excuse_penalty_is_three_points_each(self):
        self.assertEqual(performance_score(1.0, 1.0, 0.5), 80)
        self.assertEqual(performance_score(1.0, 1.0, 0.5, 1), 77)


class ExcuseAndDiscountRules(unittest.TestCase):
    def test_quota_is_exactly_ten(self):
        self.assertEqual(EXCUSE_QUOTA, 10)
        self.assertEqual(check_excuses(make_input(excuses_used=9)), [])
        self.assertTrue(check_excuses(make_input(excuses_used=10)))

    def test_discount_switches_at_2500(self):
        self.assertEqual(employee_discount_percent(2000, 500, 10),
                         EMPLOYEE_DISCOUNT_PERCENT)
        self.assertEqual(employee_discount_percent(2000, 501, 10), 10)
        self.assertEqual(employee_discount_percent(2500, 1, 10), 10)


if __name__ == "__main__":
    unittest.main()
