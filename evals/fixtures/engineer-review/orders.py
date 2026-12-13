"""Toy order labels for the helper-reuse case."""


def display_id(value):
    return value.strip().upper().replace("_", "-")


def label(value):
    return "Order " + display_id(value)


def receipt(value):
    return "Receipt " + value
