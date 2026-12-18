"""The old unittest style the project started with: deprecated assert aliases and a suite() helper."""
import unittest

import pricing


class OrderRulesTest(unittest.TestCase):
    def test_tier_discounts(self):
        self.assertEqual(pricing.apply_discount(10000, "VIP"), 2000)

    def test_totals_contain_subtotal_and_discount(self):
        totals = pricing.calculate_order_totals([(1000, 2)], "PREMIUM", 0.1)
        self.assertLessEqual({"subtotal_cents": 2000, "discount_cents": 200}.items(), totals.items())

    def test_money_text(self):
        self.assertRegex(pricing.format_money(1999), r"^\$19\.99$")

    def test_unknown_tier_message(self):
        self.assertRaisesRegex(ValueError, "unknown customer tier", pricing.discount_rate, "GOLD")


def suite():
    return unittest.TestLoader().loadTestsFromTestCase(OrderRulesTest)


class SuiteTest(unittest.TestCase):
    def test_suite_collects_every_case(self):
        self.assertEqual(suite().countTestCases(), 4)
