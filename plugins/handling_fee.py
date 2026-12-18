"""Adds a flat 2.50 handling fee to REGULAR customers' orders."""
NAME = "handling_fee"
FEE_CENTS = 250


def adjust_totals(totals, customer):
    if customer["tier"] == "REGULAR":
        totals["total_cents"] += FEE_CENTS
    return totals
