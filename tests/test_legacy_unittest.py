"""The old unittest style the project started with: deprecated assert aliases and a suite() helper."""
import unittest

import pricing


class OrderRulesTest(unittest.TestCase):
    def test_tier_discounts(self):
        self.assertEquals(pricing.apply_discount(10000, "VIP"), 2000)

    def test_totals_contain_subtotal_and_discount(self):
        totals = pricing.calculate_order_totals([(1000, 2)], "PREMIUM", 0.1)
        self.assertDictContainsSubset({"subtotal_cents": 2000, "discount_cents": 200}, totals)

    def test_money_text(self):
        self.assertRegexpMatches(pricing.format_money(1999), r"^\$19\.99$")

    def test_unknown_tier_message(self):
        self.assertRaisesRegexp(ValueError, "unknown customer tier", pricing.discount_rate, "GOLD")


def suite():
    return unittest.makeSuite(OrderRulesTest)


class SuiteTest(unittest.TestCase):
    def test_suite_collects_every_case(self):
        self.assertEquals(suite().countTestCases(), 4)
