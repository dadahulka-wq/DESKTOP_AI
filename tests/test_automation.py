import pytest

from desktop_ai.automation import calculate_expression


def test_calculates_requested_example():
    assert calculate_expression("6*5-9/10") == pytest.approx(29.1)


def test_supports_czech_multiplication_and_division_symbols():
    assert calculate_expression("6x5-9:10") == pytest.approx(29.1)


@pytest.mark.parametrize("expression", ["__import__('os')", "2**100", "open('file')", "1/0"])
def test_rejects_unsafe_or_invalid_expressions(expression):
    with pytest.raises((ValueError, ZeroDivisionError, SyntaxError)):
        calculate_expression(expression)
