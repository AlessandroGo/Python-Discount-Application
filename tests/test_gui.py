"""Desktop interface tests. Skipped where Tk or a display is unavailable."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

tk = pytest.importorskip("tkinter")

from pc_loan_discount.gui import PCLoanDiscountApp  # noqa: E402
from pc_loan_discount.models import MARKET_PRESETS, CurrencyCode  # noqa: E402

# The tests drive the app's private widgets because it has no other public surface.
# pyright: reportPrivateUsage=false


@pytest.fixture
def app() -> Iterator[PCLoanDiscountApp]:
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no display: {exc}")
    yield PCLoanDiscountApp(root)
    root.destroy()


def test_every_scenario_and_currency_renders(app: PCLoanDiscountApp) -> None:
    for label in ("US Dollar (USD)", "Euro (EUR)", "South African Rand (ZAR)"):
        app._currency_label_var.set(label)
        app._on_currency_change()
        for preset in MARKET_PRESETS:
            app._load_preset(preset.name)
            app.root.update()
            assert app._status_var.get() == ""
            assert len(app._comp_tree.get_children()) == len(preset.components)
    assert app._current_currency() == CurrencyCode.ZAR


def test_bad_number_keeps_the_last_result_and_explains(app: PCLoanDiscountApp) -> None:
    before = app._verdict_title_var.get()
    app._loan_rate_var.set("")
    app.calculate()
    assert "usable number" in app._status_var.get()
    assert app._verdict_title_var.get() == before

    app._loan_rate_var.set("0")
    app.calculate()
    assert app._status_var.get() == ""
    assert app._verdict_title_var.get().startswith("Buy now")


def test_last_part_cannot_be_removed(app: PCLoanDiscountApp) -> None:
    while len(app._component_rows) > 1:
        app._remove_component_row(app._component_rows[0])
    app._remove_component_row(app._component_rows[0])
    assert len(app._component_rows) == 1
    assert "at least one part" in app._status_var.get()
