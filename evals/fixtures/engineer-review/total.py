"""Toy amount calculation for the regression-first case."""


def total_cents(items, fee_cents=0):
    return sum(items) + (fee_cents or 199)
