"""Tests for the two MCP servers written for the live demo (mcp-agent-space/servers)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-agent-space" / "servers"))

RATES = {"GBP": {"date": "2026-12-14", "rates": {"INR": 118.68, "USD": 1.2873}}}


def fake_rates(base):
    if base not in RATES:
        raise ValueError(f"Unknown currency code: {base}")
    return RATES[base]


def test_currency_conversion_uses_the_rate_and_reports_its_date():
    from currency_server import convert

    result = convert(180, "gbp", "INR", rates_for=fake_rates)
    assert result["converted"] == round(180 * 118.68, 2)
    assert (result["from"], result["to"], result["rate_date"]) == ("GBP", "INR", "2026-12-14")


@pytest.mark.parametrize("amount, src, dst", [(1, "US", "INR"), (-5, "GBP", "INR"), (1, "GBP", "XYZ")])
def test_currency_rejects_bad_input(amount, src, dst):
    from currency_server import convert

    with pytest.raises(ValueError):
        convert(amount, src, dst, rates_for=fake_rates)


def test_same_currency_needs_no_lookup():
    from currency_server import convert

    assert convert(500, "INR", "inr", rates_for=None)["converted"] == 500


def test_holidays_in_a_date_range_with_state_holidays():
    pytest.importorskip("holidays")
    from holidays_server import list_holidays

    national = list_holidays("2026-01-01", "2026-01-31")["holidays"]
    assert [h["name"] for h in national] == ["Republic Day"]
    goa_march = {h["name"] for h in list_holidays("2026-03-01", "2026-03-31", "ga")["holidays"]}
    assert "Holi" in goa_march and "Gudi Padwa" in goa_march


@pytest.mark.parametrize("start, end, state", [("2026-1-1", "2026-02-01", ""), ("2026-01-01", "2029-01-01", ""),
                                               ("2026-01-01", "2026-02-01", "ZZ")])
def test_holidays_reject_bad_input(start, end, state):
    pytest.importorskip("holidays")
    from holidays_server import list_holidays

    with pytest.raises(ValueError):
        list_holidays(start, end, state)
