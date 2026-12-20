from decimal import Decimal
import pytest
from shipfast.parsing import parse_amount
import re

EMPTY = {"", "-", "n/a", "na", "null", "none"}


def test_empty_values():
    for v in [None, "", "   ", "-", "n/a", "NA", "null", "None"]:
        assert parse_amount(v) is None


def test_plain():
    assert parse_amount("125") == Decimal("125.00")
    assert parse_amount("$12.50") == Decimal("12.50")
    assert parse_amount("98 000 so'm") == Decimal("98000.00")


def test_separators():
    assert parse_amount("1,250.50") == Decimal("1250.50")
    assert parse_amount("1.250,50") == Decimal("1250.50")
    assert parse_amount("12,5") == Decimal("12.50")
    assert parse_amount("125,000") == Decimal("125000.00")
    assert parse_amount("1.250.000") == Decimal("1250000.00")


def test_negative_and_types():
    assert parse_amount("-12.50") == Decimal("-12.50")
    assert parse_amount(5) == Decimal("5.00")
    assert parse_amount(Decimal("3.1")) == Decimal("3.10")


def test_invalid():
    for v in ["abc", "12.3456", "1,2,3", "12 34", "1.25.5"]:
        with pytest.raises(ValueError):
            parse_amount(v)