"""Rounds the order total up to the next 5 cents."""
NAME = "rounding"


def adjust_totals(totals, customer):
    totals["total_cents"] = ((totals["total_cents"] + 4) // 5) * 5
    return totals
