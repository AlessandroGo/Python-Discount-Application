"""Tkinter desktop interface: market outlook, build and loan inputs, and the verdict."""

from __future__ import annotations

import math
import tkinter as tk
import webbrowser
from dataclasses import dataclass, replace
from datetime import date
from tkinter import ttk
from typing import Literal

from pc_loan_discount import theme as ui
from pc_loan_discount.calculator import (
    analyze_pc_loan,
    buy_now_advantage,
    is_close_call,
    is_small_gap,
    waiting_cost_curve,
)
from pc_loan_discount.models import (
    CURRENCY_PROFILES,
    MARKET_OUTLOOK_DATE,
    MARKET_OUTLOOK_MONTHS,
    MARKET_PRESETS,
    MARKET_SIGNALS,
    AnalysisInputs,
    AnalysisResult,
    ComponentItem,
    CompoundingFrequency,
    CurrencyCode,
    ImportTaxConfig,
    InterestType,
    MarketSignal,
    format_currency,
    market_outlook_is_stale,
    scale_components_for_currency,
)

type _Anchor = Literal["w", "e", "center"]
type _Column = tuple[str, int, _Anchor]

_INTEREST_LABELS: dict[str, InterestType] = {
    "Monthly payments (compound)": InterestType.COMPOUND_AMORTIZED,
    "Simple interest": InterestType.SIMPLE,
    "One payment at the end (compound)": InterestType.COMPOUND_LUMP_SUM,
}

_COMPOUNDING_LABELS: dict[str, CompoundingFrequency] = {
    "Monthly (12/yr)": CompoundingFrequency.MONTHLY,
    "Quarterly (4/yr)": CompoundingFrequency.QUARTERLY,
    "Semi-Annually (2/yr)": CompoundingFrequency.SEMI_ANNUALLY,
    "Annually (1/yr)": CompoundingFrequency.ANNUALLY,
    "Daily (365/yr)": CompoundingFrequency.DAILY,
}

_CURRENCY_LABELS: dict[str, CurrencyCode] = {
    profile.name: code for code, profile in CURRENCY_PROFILES.items()
}

_SENSITIVITY_RATES: tuple[float, ...] = (0.0, 6.0, 10.0, 12.5, 15.5, 18.5, 22.0, 27.5)
_RECALCULATE_DELAY_MS = 250
_MIN_CHART_MONTHS = 24


def _money(amount: float, currency: CurrencyCode, *, signed: bool = False) -> str:
    """Format money without cents for headline figures."""
    return format_currency(round(amount), currency, signed=signed).removesuffix(".00")


def _trend_text(pct: float) -> str:
    """Pair a trend with an arrow so direction never depends on colour."""
    arrow = "▲" if pct > 0.0 else "▼" if pct < 0.0 else "■"
    return f"{arrow} {pct:+.0f}%"


def _tick_step(span: float) -> float:
    """Return a round axis step (1, 2, or 5 times a power of ten) giving about four ticks."""
    magnitude = 10.0 ** math.floor(math.log10(span / 3.0))
    return next(
        (unit * magnitude for unit in (1.0, 2.0, 5.0) if unit * magnitude >= span / 3.0),
        10.0 * magnitude,
    )


def _months(count: int) -> str:
    return f"{count} month" if count == 1 else f"{count} months"


@dataclass
class _ComponentRowWidgets:
    """Widget references for one editable PC component row."""

    frame: ttk.Frame
    name_var: tk.StringVar
    price_var: tk.StringVar
    trend_var: tk.StringVar


@dataclass(frozen=True, slots=True)
class _ChartData:
    """Everything the cost chart needs to redraw itself on resize or hover."""

    curve: tuple[float, ...]
    loan_cost: float
    wait_months: int
    currency: CurrencyCode


class PCLoanDiscountApp:
    """Desktop application comparing a financed PC build against waiting to buy."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PC Loan Discount")
        self._theme = ui.apply_theme(root)
        px = self._theme.px
        width = min(px(1280), root.winfo_screenwidth())
        height = min(px(880), root.winfo_screenheight() - px(80))
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(min(px(1120), width), min(px(720), height))

        self._component_rows: list[_ComponentRowWidgets] = []
        self._pending_calculation: str | None = None
        self._chart_data: _ChartData | None = None
        self._stat_vars: dict[str, tk.StringVar] = {}
        default_profile = CURRENCY_PROFILES[CurrencyCode.ZAR]
        default_tax = default_profile.default_import_tax

        # Currency and tax inputs
        self._currency_label_var = tk.StringVar(value=default_profile.name)
        self._tax_enabled_var = tk.BooleanVar(value=default_tax.enabled)
        self._vat_pct_var = tk.StringVar(value=f"{default_tax.vat_pct:.1f}")
        self._uplift_pct_var = tk.StringVar(value=f"{default_tax.customs_uplift_pct:.1f}")
        self._duty_pct_var = tk.StringVar(value=f"{default_tax.customs_duty_pct:.1f}")
        self._shipping_fee_var = tk.StringVar(value=f"{default_tax.shipping_and_clearance_fee:.0f}")
        self._fx_depreciation_var = tk.StringVar(
            value=f"{default_profile.default_fx_depreciation_pct:.1f}"
        )
        self._tax_note_var = tk.StringVar(value=default_profile.tax_note)

        # Loan inputs
        self._interest_label_var = tk.StringVar(value=next(iter(_INTEREST_LABELS)))
        self._compounding_label_var = tk.StringVar(value=next(iter(_COMPOUNDING_LABELS)))
        self._simple_lump_sum_var = tk.BooleanVar(value=False)
        self._loan_rate_var = tk.StringVar(value=f"{default_profile.default_loan_rate_pct:.1f}")
        self._term_months_var = tk.StringVar(value="12")
        self._sync_wait_var = tk.BooleanVar(value=True)
        self._wait_months_var = tk.StringVar(value="12")
        self._down_payment_var = tk.StringVar(value="0")
        self._discount_rate_var = tk.StringVar(
            value=f"{default_profile.default_discount_rate_pct:.1f}"
        )
        self._early_use_var = tk.StringVar(value="0")
        self._preset_var = tk.StringVar(value=MARKET_PRESETS[0].name)
        self._preset_desc_var = tk.StringVar(value=MARKET_PRESETS[0].description)

        # Labels that name the current currency
        self._down_lbl_var = tk.StringVar()
        self._early_lbl_var = tk.StringVar()
        self._ship_lbl_var = tk.StringVar()
        self._price_hdr_var = tk.StringVar()

        # Results
        self._status_var = tk.StringVar()
        self._verdict_title_var = tk.StringVar()
        self._verdict_sub_var = tk.StringVar()
        self._verdict_note_var = tk.StringVar()

        self._build_ui()
        self._update_currency_labels(CurrencyCode.ZAR)
        self._load_preset(MARKET_PRESETS[0].name)
        self._on_interest_type_change()
        self._on_sync_wait_toggle()
        self._on_tax_toggle()
        self._watch_inputs()
        self.calculate()

    def _current_currency(self) -> CurrencyCode:
        return _CURRENCY_LABELS[self._currency_label_var.get()]

    # Layout

    def _build_ui(self) -> None:
        px = self._theme.px
        outer = ttk.Frame(self.root, style="App.TFrame", padding=px(16))
        outer.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(outer, style="App.TFrame")
        header.pack(fill=tk.X, pady=(0, px(12)))
        ttk.Label(header, text="Build now or wait?", style="AppTitle.TLabel").pack(side=tk.LEFT)
        currency_cb = ttk.Combobox(
            header,
            textvariable=self._currency_label_var,
            values=list(_CURRENCY_LABELS),
            state="readonly",
            width=26,
        )
        currency_cb.pack(side=tk.RIGHT)
        ttk.Label(header, textvariable=self._status_var, style="Error.TLabel").pack(
            side=tk.RIGHT, padx=px(16)
        )
        currency_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_currency_change())

        self._build_market_strip(outer)

        body = ttk.Frame(outer, style="App.TFrame")
        body.pack(fill=tk.BOTH, expand=True, pady=(px(12), 0))
        body.columnconfigure(0, minsize=px(410))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        inputs = ttk.Frame(body, style="App.TFrame")
        inputs.grid(row=0, column=0, sticky="nsew", padx=(0, px(12)))
        self._build_inputs(inputs)
        results = ttk.Frame(body, style="App.TFrame")
        results.grid(row=0, column=1, sticky="nsew")
        self._build_results(results)

    def _build_market_strip(self, parent: ttk.Frame) -> None:
        px = self._theme.px
        checked = f"{MARKET_OUTLOOK_DATE.day} {MARKET_OUTLOOK_DATE:%b %Y}"
        note = (
            f"Where part prices may be in {MARKET_OUTLOOK_MONTHS} months. Our estimates, before "
            f"tax and currency moves, from sources checked {checked}."
        )
        if market_outlook_is_stale(date.today()):
            note += " This research is getting old, so check the sources before relying on it."
        ttk.Label(parent, text=note, style="AppMuted.TLabel").pack(anchor="w", pady=(0, px(6)))

        strip = tk.Frame(parent, bg=ui.LINE)
        strip.pack(fill=tk.X)
        for column, signal in enumerate(MARKET_SIGNALS):
            strip.columnconfigure(column, weight=1, uniform="signal")
            cell = ttk.Frame(strip, padding=(px(12), px(10)))
            cell.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 1, 0))
            self._build_signal(cell, signal)

    def _build_signal(self, cell: ttk.Frame, signal: MarketSignal) -> None:
        px = self._theme.px
        top = ttk.Frame(cell)
        top.pack(fill=tk.X)
        ttk.Label(top, text=signal.part, style="PartName.TLabel").pack(side=tk.LEFT)
        direction = "Up" if signal.estimate_pct > 0.0 else "Down"
        ttk.Label(
            top, text=_trend_text(signal.estimate_pct), style=f"{direction}.Estimate.TLabel"
        ).pack(side=tk.RIGHT)
        headline = ttk.Label(cell, text=signal.headline)
        headline.pack(fill=tk.X, pady=(px(2), 0))
        ttk.Button(
            cell,
            text=signal.source_name,
            style="Link.TButton",
            cursor="hand2",
            command=lambda: webbrowser.open(signal.source_url),
        ).pack(side=tk.BOTTOM, anchor="w", pady=(px(4), 0))
        evidence = ttk.Label(cell, text=signal.evidence, style="Muted.TLabel")
        evidence.pack(fill=tk.X, pady=(px(2), 0))

        def rewrap(event: tk.Event[tk.Misc]) -> None:
            wrap = max(event.width - px(34), px(80))
            headline.config(wraplength=wrap)
            evidence.config(wraplength=wrap)

        cell.bind("<Configure>", rewrap)

    def _build_inputs(self, parent: ttk.Frame) -> None:
        px = self._theme.px
        notebook = ttk.Notebook(parent)
        notebook.pack(fill=tk.BOTH, expand=True)
        for title, build in (
            ("Parts", self._build_parts_tab),
            ("Loan", self._build_loan_tab),
            ("Tax and currency", self._build_tax_tab),
        ):
            tab = ttk.Frame(notebook, padding=px(14))
            notebook.add(tab, text=title)
            build(tab)

    def _build_parts_tab(self, tab: ttk.Frame) -> None:
        px = self._theme.px
        ttk.Label(tab, text="Price scenario", style="Muted.TLabel").pack(anchor="w")
        preset_cb = ttk.Combobox(
            tab,
            textvariable=self._preset_var,
            values=[preset.name for preset in MARKET_PRESETS],
            state="readonly",
        )
        preset_cb.pack(fill=tk.X, pady=(px(3), px(4)))
        preset_cb.bind("<<ComboboxSelected>>", lambda _e: self._load_preset(self._preset_var.get()))
        ttk.Label(
            tab, textvariable=self._preset_desc_var, style="Muted.TLabel", wraplength=px(370)
        ).pack(fill=tk.X, pady=(0, px(12)))

        ttk.Button(tab, text="Add part", command=self._add_blank_component).pack(
            side=tk.BOTTOM, anchor="w", pady=(px(8), 0)
        )

        header = ttk.Frame(tab)
        header.pack(fill=tk.X)
        self._configure_part_columns(header)
        ttk.Label(header, text="Part", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, textvariable=self._price_hdr_var, style="Muted.TLabel").grid(
            row=0, column=1, sticky="w", padx=(px(6), 0)
        )
        ttk.Label(header, text="% a year", style="Muted.TLabel").grid(
            row=0, column=2, sticky="w", padx=(px(6), 0)
        )

        # A scrolling list, so long builds never push the button off screen.
        holder = ttk.Frame(tab)
        holder.pack(fill=tk.BOTH, expand=True)
        canvas = tk.Canvas(holder, bg=ui.PANEL, highlightthickness=0, height=px(120))
        # typeshed types tk.YView.yview with `*args: Any`
        scroll = ttk.Scrollbar(holder, orient=tk.VERTICAL, command=canvas.yview)  # pyright: ignore
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._rows_container = ttk.Frame(canvas)
        window = canvas.create_window(0, 0, anchor="nw", window=self._rows_container)

        def refit(_event: object) -> None:
            canvas.itemconfigure(window, width=canvas.winfo_width())
            content = self._rows_container.winfo_reqheight()
            canvas.configure(scrollregion=(0, 0, 0, content))
            if content > canvas.winfo_height():
                scroll.pack(side=tk.RIGHT, fill=tk.Y)
            else:
                scroll.pack_forget()

        canvas.bind("<Configure>", refit)
        self._rows_container.bind("<Configure>", refit)

    def _configure_part_columns(self, frame: ttk.Frame) -> None:
        px = self._theme.px
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, minsize=px(88))
        frame.columnconfigure(2, minsize=px(72))
        frame.columnconfigure(3, minsize=px(34))

    def _build_loan_tab(self, tab: ttk.Frame) -> None:
        px = self._theme.px
        tab.columnconfigure((0, 1), weight=1, uniform="field")
        self._add_field(tab, 0, 0, "Interest (% APR)", self._loan_rate_var)
        self._add_field(tab, 0, 1, "Loan length (months)", self._term_months_var)
        self._add_field(tab, 2, 0, self._down_lbl_var, self._down_payment_var)
        self._wait_entry = self._add_field(
            tab, 2, 1, "Wait before buying (months)", self._wait_months_var
        )
        ttk.Checkbutton(
            tab,
            text="Wait as long as the loan runs",
            variable=self._sync_wait_var,
            command=self._on_sync_wait_toggle,
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, px(12)))
        self._add_field(tab, 5, 0, "Return on savings (% a year)", self._discount_rate_var)
        self._add_field(tab, 5, 1, self._early_lbl_var, self._early_use_var)

        interest_cb = self._add_choice(
            tab, 7, "Repayment", self._interest_label_var, list(_INTEREST_LABELS)
        )
        interest_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_interest_type_change())
        self._compounding_cb = self._add_choice(
            tab, 9, "Compounding", self._compounding_label_var, list(_COMPOUNDING_LABELS)
        )
        self._simple_lump_chk = ttk.Checkbutton(
            tab,
            text="Pay simple interest in one payment at the end",
            variable=self._simple_lump_sum_var,
        )
        self._simple_lump_chk.grid(row=11, column=0, columnspan=2, sticky="w")

    def _build_tax_tab(self, tab: ttk.Frame) -> None:
        px = self._theme.px
        tab.columnconfigure((0, 1), weight=1, uniform="field")
        ttk.Checkbutton(
            tab,
            text="Add import tax and shipping",
            variable=self._tax_enabled_var,
            command=self._on_tax_toggle,
        ).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(
            tab,
            text="Leave this off for local shop prices, which already include VAT.",
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, px(12)))
        self._tax_entries = (
            self._add_field(tab, 2, 0, "VAT or sales tax (%)", self._vat_pct_var),
            self._add_field(tab, 2, 1, "Customs uplift (%)", self._uplift_pct_var),
            self._add_field(tab, 4, 0, "Customs duty (%)", self._duty_pct_var),
            self._add_field(tab, 4, 1, self._ship_lbl_var, self._shipping_fee_var),
        )
        self._add_field(tab, 6, 0, "Currency weakening (% a year)", self._fx_depreciation_var)
        ttk.Label(
            tab, textvariable=self._tax_note_var, style="Muted.TLabel", wraplength=px(370)
        ).grid(row=8, column=0, columnspan=2, sticky="w")

    def _add_field(
        self,
        parent: ttk.Frame,
        row: int,
        column: int,
        label: str | tk.StringVar,
        variable: tk.StringVar,
    ) -> ttk.Entry:
        """Add a label above an entry in a two-column form and return the entry."""
        px = self._theme.px
        pad = (0, px(6)) if column == 0 else (px(6), 0)
        lbl = ttk.Label(parent, style="Muted.TLabel")
        if isinstance(label, tk.StringVar):
            lbl.config(textvariable=label)
        else:
            lbl.config(text=label)
        lbl.grid(row=row, column=column, sticky="w", padx=pad)
        entry = ttk.Entry(parent, textvariable=variable, width=10, font=self._theme.font())
        entry.grid(row=row + 1, column=column, sticky="ew", padx=pad, pady=(px(3), px(12)))
        return entry

    def _add_choice(
        self, parent: ttk.Frame, row: int, label: str, variable: tk.StringVar, values: list[str]
    ) -> ttk.Combobox:
        """Add a full-width labelled dropdown and return it."""
        px = self._theme.px
        ttk.Label(parent, text=label, style="Muted.TLabel").grid(row=row, column=0, sticky="w")
        combo = ttk.Combobox(parent, textvariable=variable, values=values, state="readonly")
        combo.grid(row=row + 1, column=0, columnspan=2, sticky="ew", pady=(px(3), px(12)))
        return combo

    def _build_results(self, parent: ttk.Frame) -> None:
        px = self._theme.px
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1, minsize=px(160))
        parent.rowconfigure(2, weight=3, minsize=px(120))
        verdict = ttk.Frame(parent, padding=(px(16), px(12)))
        verdict.grid(row=0, column=0, sticky="ew")
        ttk.Label(verdict, textvariable=self._verdict_title_var, style="Verdict.TLabel").pack(
            anchor="w"
        )
        subtitle = ttk.Label(verdict, textvariable=self._verdict_sub_var)
        subtitle.pack(anchor="w")
        note = ttk.Label(verdict, textvariable=self._verdict_note_var, style="Muted.TLabel")
        note.pack(anchor="w", pady=(px(2), 0))

        def rewrap(event: tk.Event[tk.Misc]) -> None:
            subtitle.config(wraplength=event.width - px(36))
            note.config(wraplength=event.width - px(36))

        verdict.bind("<Configure>", rewrap)

        stats = ttk.Frame(verdict)
        stats.pack(fill=tk.X, pady=(px(10), 0))
        for column, name in enumerate(
            ("PC price today", "Monthly payment", "Loan interest", "Break-even APR")
        ):
            stats.columnconfigure(column, weight=1, uniform="stat")
            ttk.Label(stats, text=name, style="Muted.TLabel").grid(row=0, column=column, sticky="w")
            self._stat_vars[name] = tk.StringVar()
            ttk.Label(stats, textvariable=self._stat_vars[name], style="StatValue.TLabel").grid(
                row=1, column=column, sticky="w"
            )

        self._chart_canvas = tk.Canvas(
            parent, height=px(180), bg=ui.PANEL, highlightthickness=0, cursor="crosshair"
        )
        self._chart_canvas.grid(row=1, column=0, sticky="nsew", pady=px(12))
        self._chart_canvas.bind("<Configure>", lambda _e: self._draw_chart())
        self._chart_canvas.bind("<Motion>", lambda e: self._draw_chart(hover_x=e.x))
        self._chart_canvas.bind("<Leave>", lambda _e: self._draw_chart())

        notebook = ttk.Notebook(parent)
        notebook.grid(row=2, column=0, sticky="nsew")
        self._comp_tree = self._add_table(
            notebook,
            "Part by part",
            (
                ("Part", 145, "w"),
                ("Today", 75, "e"),
                ("Trend", 55, "e"),
                ("After waiting", 90, "e"),
                ("Change", 75, "e"),
                ("Cheaper option", 135, "e"),
            ),
        )
        self._summary_tree = self._add_table(
            notebook,
            "Cost breakdown",
            (("", 230, "w"), ("Buy now with loan", 160, "e"), ("Wait and pay cash", 160, "e")),
        )
        self._sched_tree = self._add_table(
            notebook,
            "Loan schedule",
            (
                ("Month", 50, "e"),
                ("Payment", 90, "e"),
                ("Interest", 90, "e"),
                ("Principal", 90, "e"),
                ("Balance", 100, "e"),
                ("In today's money", 110, "e"),
            ),
        )
        self._sens_tree = self._add_table(
            notebook,
            "If your rate changes",
            (
                ("Loan APR", 70, "e"),
                ("Monthly payment", 115, "e"),
                ("Loan cost today", 115, "e"),
                ("Buying now saves", 120, "e"),
                ("Cheaper option", 110, "e"),
            ),
        )

    def _add_table(
        self, notebook: ttk.Notebook, title: str, columns: tuple[_Column, ...]
    ) -> ttk.Treeview:
        """Add a scrollable table tab whose columns are `(heading, width, anchor)`."""
        px = self._theme.px
        tab = ttk.Frame(notebook, padding=(px(8), px(4)))
        notebook.add(tab, text=title)
        ids = [f"c{index}" for index in range(len(columns))]
        tree = ttk.Treeview(tab, columns=ids, show="headings", height=4)
        # typeshed types tk.YView.yview with `*args: Any`
        scroll = ttk.Scrollbar(tab, orient=tk.VERTICAL, command=tree.yview)  # pyright: ignore

        def on_scroll(first: float, last: float) -> None:
            scroll.set(first, last)
            if float(first) <= 0.0 and float(last) >= 1.0:
                scroll.grid_remove()
            else:
                scroll.grid()

        tree.configure(yscrollcommand=on_scroll)
        for column_id, (heading, width, anchor) in zip(ids, columns, strict=True):
            tree.heading(column_id, text=heading, anchor=anchor)
            tree.column(column_id, width=px(width), minwidth=px(50), anchor=anchor)
        tab.rowconfigure(0, weight=1)
        tab.columnconfigure(0, weight=1)
        tab.columnconfigure(1, minsize=px(12))
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        return tree

    # Input behaviour

    def _watch_inputs(self) -> None:
        """Recalculate shortly after any loan, tax, or currency input changes."""
        variables: tuple[tk.Variable, ...] = (
            self._vat_pct_var,
            self._uplift_pct_var,
            self._duty_pct_var,
            self._shipping_fee_var,
            self._fx_depreciation_var,
            self._interest_label_var,
            self._compounding_label_var,
            self._simple_lump_sum_var,
            self._loan_rate_var,
            self._term_months_var,
            self._wait_months_var,
            self._down_payment_var,
            self._discount_rate_var,
            self._early_use_var,
        )
        for variable in variables:
            self._watch(variable)

    def _watch(self, variable: tk.Variable) -> None:
        variable.trace_add("write", self._on_input_change)

    def _on_input_change(self, _name: str, _index: str, _mode: str) -> None:
        if self._pending_calculation is not None:
            self.root.after_cancel(self._pending_calculation)
        self._pending_calculation = self.root.after(_RECALCULATE_DELAY_MS, self.calculate)

    def _update_currency_labels(self, code: CurrencyCode) -> None:
        sym = CURRENCY_PROFILES[code].symbol
        self._down_lbl_var.set(f"Deposit ({sym})")
        self._early_lbl_var.set(f"Value of having it now ({sym}/month)")
        self._ship_lbl_var.set(f"Shipping and clearance ({sym})")
        self._price_hdr_var.set(f"Price ({sym})")

    def _on_currency_change(self) -> None:
        code = self._current_currency()
        profile = CURRENCY_PROFILES[code]
        tax = profile.default_import_tax

        self._update_currency_labels(code)
        self._tax_enabled_var.set(tax.enabled)
        self._vat_pct_var.set(f"{tax.vat_pct:.1f}")
        self._uplift_pct_var.set(f"{tax.customs_uplift_pct:.1f}")
        self._duty_pct_var.set(f"{tax.customs_duty_pct:.1f}")
        self._shipping_fee_var.set(f"{tax.shipping_and_clearance_fee:.0f}")
        self._fx_depreciation_var.set(f"{profile.default_fx_depreciation_pct:.1f}")
        self._loan_rate_var.set(f"{profile.default_loan_rate_pct:.1f}")
        self._discount_rate_var.set(f"{profile.default_discount_rate_pct:.1f}")
        self._tax_note_var.set(profile.tax_note)
        self._on_tax_toggle()
        self._load_preset(self._preset_var.get())

    def _on_tax_toggle(self) -> None:
        state = "normal" if self._tax_enabled_var.get() else "disabled"
        for entry in self._tax_entries:
            entry.config(state=state)
        self.calculate()

    def _on_interest_type_change(self) -> None:
        simple = _INTEREST_LABELS[self._interest_label_var.get()] == InterestType.SIMPLE
        self._compounding_cb.config(state="disabled" if simple else "readonly")
        self._simple_lump_chk.config(state="normal" if simple else "disabled")

    def _on_sync_wait_toggle(self) -> None:
        if self._sync_wait_var.get():
            self._wait_months_var.set(self._term_months_var.get())
            self._wait_entry.config(state="disabled")
        else:
            self._wait_entry.config(state="normal")

    def _clear_component_rows(self) -> None:
        for row in self._component_rows:
            row.frame.destroy()
        self._component_rows.clear()

    def _add_component_row(self, item: ComponentItem) -> None:
        px = self._theme.px
        frame = ttk.Frame(self._rows_container)
        frame.pack(fill=tk.X, pady=px(3))
        self._configure_part_columns(frame)
        row = _ComponentRowWidgets(
            frame=frame,
            name_var=tk.StringVar(value=item.name),
            price_var=tk.StringVar(value=f"{item.current_price:.0f}"),
            trend_var=tk.StringVar(value=f"{item.annual_trend_pct:+.1f}"),
        )
        for column, variable in enumerate((row.name_var, row.price_var, row.trend_var)):
            ttk.Entry(frame, textvariable=variable, width=8, font=self._theme.font()).grid(
                row=0, column=column, sticky="ew", padx=(0 if column == 0 else px(6), 0)
            )
            self._watch(variable)
        ttk.Button(
            frame,
            text="×",
            width=2,
            style="Remove.TButton",
            command=lambda: self._remove_component_row(row),
        ).grid(row=0, column=3, sticky="e", padx=(px(6), 0))
        self._component_rows.append(row)

    def _add_blank_component(self) -> None:
        price = round(1500.0 / CURRENCY_PROFILES[self._current_currency()].zar_per_unit, 0)
        self._add_component_row(
            ComponentItem(name="Other part", current_price=price, annual_trend_pct=0.0)
        )
        self.calculate()

    def _remove_component_row(self, target: _ComponentRowWidgets) -> None:
        if len(self._component_rows) <= 1:
            self._status_var.set("Keep at least one part in the build.")
            return
        target.frame.destroy()
        self._component_rows.remove(target)
        self.calculate()

    def _load_preset(self, preset_name: str) -> None:
        preset = next((p for p in MARKET_PRESETS if p.name == preset_name), MARKET_PRESETS[0])
        self._preset_desc_var.set(preset.description)
        scaled = scale_components_for_currency(preset.components, self._current_currency())
        self._clear_component_rows()
        for item in scaled:
            self._add_component_row(item)
        self.calculate()

    def _parse_inputs(self) -> AnalysisInputs:
        term_months = int(self._term_months_var.get().strip())
        if self._sync_wait_var.get():
            self._wait_months_var.set(str(term_months))
            wait_months = term_months
        else:
            wait_months = int(self._wait_months_var.get().strip())

        components: list[ComponentItem] = []
        for row in self._component_rows:
            components.append(
                ComponentItem(
                    name=row.name_var.get().strip(),
                    current_price=float(row.price_var.get().strip()),
                    annual_trend_pct=float(row.trend_var.get().strip()),
                )
            )

        import_tax = ImportTaxConfig(
            enabled=self._tax_enabled_var.get(),
            vat_pct=float(self._vat_pct_var.get().strip()),
            customs_uplift_pct=float(self._uplift_pct_var.get().strip()),
            customs_duty_pct=float(self._duty_pct_var.get().strip()),
            shipping_and_clearance_fee=float(self._shipping_fee_var.get().strip()),
        )

        return AnalysisInputs(
            components=tuple(components),
            loan_annual_rate_pct=float(self._loan_rate_var.get().strip()),
            term_months=term_months,
            discount_rate_pct=float(self._discount_rate_var.get().strip()),
            currency=self._current_currency(),
            import_tax=import_tax,
            fx_annual_depreciation_pct=float(self._fx_depreciation_var.get().strip()),
            interest_type=_INTEREST_LABELS[self._interest_label_var.get()],
            compounding_frequency=_COMPOUNDING_LABELS[self._compounding_label_var.get()],
            simple_lump_sum=self._simple_lump_sum_var.get(),
            down_payment=float(self._down_payment_var.get().strip()),
            wait_months=wait_months,
            monthly_early_use_value=float(self._early_use_var.get().strip()),
        )

    # Results

    def calculate(self) -> None:
        """Parse inputs, run the financial engine, and refresh all output widgets."""
        if self._pending_calculation is not None:
            self.root.after_cancel(self._pending_calculation)
            self._pending_calculation = None
        if not self._component_rows:
            return
        try:
            inputs = self._parse_inputs()
            result = analyze_pc_loan(inputs)
            steady = analyze_pc_loan(replace(inputs, fx_annual_depreciation_pct=0.0))
            last_month = max(_MIN_CHART_MONTHS, result.wait_months)
            curve = waiting_cost_curve(inputs, last_month)
        except (ValueError, OverflowError) as exc:
            self._status_var.set(f"Results not updated. {self._explain_error(exc)}")
            return

        self._status_var.set("")
        self._render_verdict(inputs, result, steady)
        self._render_component_table(result)
        self._render_summary(result)
        self._render_schedule_table(result)
        self._render_sensitivity_table(inputs)
        self._chart_data = _ChartData(
            curve=curve,
            loan_cost=result.pv_loan_option,
            wait_months=result.wait_months,
            currency=result.currency,
        )
        self._draw_chart()

    @staticmethod
    def _explain_error(exc: Exception) -> str:
        """Turn Python's number-parsing errors into something a person can act on."""
        text = str(exc)
        if isinstance(exc, OverflowError) or "convert" in text or "invalid literal" in text:
            return "One of the boxes is empty or isn't a usable number."
        return text

    def _render_verdict(
        self, inputs: AnalysisInputs, result: AnalysisResult, steady: AnalysisResult
    ) -> None:
        cur = result.currency
        wait = _months(result.wait_months)
        gap = _money(abs(result.net_total_advantage), cur)
        if is_close_call(result):
            title = "Too close to call"
            subtitle = f"Buying now and waiting {wait} come out within {gap} of each other."
        elif result.worth_it:
            title = f"Buy now and save {gap}"
            subtitle = f"The loan costs less than waiting {wait} and paying cash."
        else:
            title = f"Wait and save {gap}"
            subtitle = f"Waiting {wait} and paying cash costs less than the loan."
        self._verdict_title_var.set(title)
        self._verdict_sub_var.set(subtitle)

        notes = ["Savings are in today's money."]
        fx = inputs.fx_annual_depreciation_pct
        if fx != 0.0:
            currency_name = CURRENCY_PROFILES[cur].name.partition(" (")[0]
            move = "weakening" if fx > 0.0 else "strengthening"
            better = "buying now" if steady.worth_it else "waiting"
            amount = _money(abs(steady.net_total_advantage), cur)
            notes.append(
                f"This assumes the {currency_name} keeps {move} {abs(fx):g}% a year. "
                f"If it holds steady, {better} is {amount} cheaper."
            )
        if result.wait_months > MARKET_OUTLOOK_MONTHS:
            notes.append(f"The price research only covers about {MARKET_OUTLOOK_MONTHS} months.")
        self._verdict_note_var.set(" ".join(notes))

        rate = result.break_even_loan_rate_pct
        self._stat_vars["PC price today"].set(_money(result.pc_price_today, cur))
        self._stat_vars["Monthly payment"].set(
            _money(result.monthly_payment, cur) if result.monthly_payment > 0.0 else "None"
        )
        self._stat_vars["Loan interest"].set(_money(result.total_interest_nominal, cur))
        self._stat_vars["Break-even APR"].set("None" if rate is None else f"{rate:.1f}%")

    def _draw_chart(self, hover_x: int | None = None) -> None:
        """Draw the cost of waiting by month against the fixed cost of the loan."""
        data = self._chart_data
        canvas = self._chart_canvas
        canvas.delete("all")
        if data is None or canvas.winfo_width() <= 1:
            return
        px = self._theme.px
        small = self._theme.font(9)
        width, height = canvas.winfo_width(), canvas.winfo_height()
        left, right, top, bottom = px(84), width - px(32), px(62), height - px(34)
        last = len(data.curve) - 1
        low = min(*data.curve, data.loan_cost)
        high = max(*data.curve, data.loan_cost)
        step = _tick_step(max(high - low, high * 0.02, 1.0))
        first_tick, last_tick = math.floor(low / step), math.ceil(high / step)
        if first_tick == last_tick:
            last_tick += 1
        low, high = first_tick * step, last_tick * step

        def x_at(month: float) -> float:
            return left + (right - left) * month / last

        def y_at(cost: float) -> float:
            return bottom - (bottom - top) * (cost - low) / (high - low)

        canvas.create_text(
            px(16),
            px(18),
            anchor="w",
            fill=ui.TEXT,
            font=self._theme.font(10, bold=True),
            text="Cost in today's money, by how long you wait",
        )
        legend_x = px(16)
        for color, label in ((ui.WAIT, "Wait and pay cash"), (ui.LOAN, "Buy now with loan")):
            canvas.create_line(legend_x, px(40), legend_x + px(18), px(40), fill=color, width=px(2))
            item = canvas.create_text(
                legend_x + px(24), px(40), anchor="w", text=label, fill=ui.MUTED, font=small
            )
            legend_x = canvas.bbox(item)[2] + px(18)
        if last > MARKET_OUTLOOK_MONTHS:
            canvas.create_line(
                legend_x,
                px(40),
                legend_x + px(18),
                px(40),
                fill=ui.WAIT,
                width=px(2),
                dash=(px(4), px(3)),
            )
            canvas.create_text(
                legend_x + px(24),
                px(40),
                anchor="w",
                text="Beyond the price research",
                fill=ui.MUTED,
                font=small,
            )

        for tick in range(first_tick, last_tick + 1):
            cost = tick * step
            canvas.create_line(left, y_at(cost), right, y_at(cost), fill=ui.LINE)
            canvas.create_text(
                left - px(8),
                y_at(cost),
                anchor="e",
                text=_money(cost, data.currency),
                fill=ui.MUTED,
                font=small,
            )
        month_step = max(1, -(-last // 48)) * 6
        for month in range(0, last + 1, month_step):
            canvas.create_text(
                x_at(month),
                bottom + px(14),
                text="Now" if month == 0 else f"{month} mo",
                fill=ui.MUTED,
                font=small,
            )

        canvas.create_line(
            left, y_at(data.loan_cost), right, y_at(data.loan_cost), fill=ui.LOAN, width=px(2)
        )
        points = [(x_at(month), y_at(cost)) for month, cost in enumerate(data.curve)]
        split = min(MARKET_OUTLOOK_MONTHS, last)
        canvas.create_line(points[: split + 1], fill=ui.WAIT, width=px(2))
        if split < last:
            canvas.create_line(points[split:], fill=ui.WAIT, width=px(2), dash=(px(4), px(3)))

        month = data.wait_months
        if hover_x is not None and left <= hover_x <= right:
            month = round((hover_x - left) / (right - left) * last)
        self._draw_chart_marker(x_at(month), y_at(data.curve[month]), top, bottom, month, data)

    def _draw_chart_marker(
        self, x: float, y: float, top: int, bottom: int, month: int, data: _ChartData
    ) -> None:
        """Mark one month on the waiting line and state its cost beside the title."""
        px = self._theme.px
        canvas = self._chart_canvas
        radius = px(5)
        canvas.create_line(x, top, x, bottom, fill=ui.DISABLED)
        canvas.create_oval(
            x - radius,
            y - radius,
            x + radius,
            y + radius,
            fill=ui.WAIT,
            outline=ui.PANEL,
            width=px(2),
        )
        when = "Pay cash now" if month == 0 else f"Wait {_months(month)}"
        canvas.create_text(
            canvas.winfo_width() - px(20),
            px(18),
            anchor="e",
            text=(
                f"{when}: {_money(data.curve[month], data.currency)}"
                f"   Loan: {_money(data.loan_cost, data.currency)}"
            ),
            fill=ui.TEXT,
            font=self._theme.font(9),
        )

    @staticmethod
    def _fill_table(tree: ttk.Treeview, rows: list[tuple[str, ...]]) -> None:
        tree.delete(*tree.get_children())
        for row in rows:
            tree.insert("", tk.END, values=row)

    def _render_component_table(self, result: AnalysisResult) -> None:
        cur = result.currency
        rows: list[tuple[str, ...]] = []
        for proj in result.component_projections:
            advantage = buy_now_advantage(result, proj)
            if is_small_gap(advantage, proj.landed_price_today):
                verdict = "About the same"
            else:
                choice = "Buy now" if advantage > 0.0 else "Wait"
                verdict = f"{choice}, by {_money(abs(advantage), cur)}"
            rows.append(
                (
                    proj.name,
                    _money(proj.landed_price_today, cur),
                    _trend_text(proj.annual_trend_pct),
                    _money(proj.projected_landed_price, cur),
                    _money(proj.price_change, cur, signed=True),
                    verdict,
                )
            )
        self._fill_table(self._comp_tree, rows)

    def _render_summary(self, result: AnalysisResult) -> None:
        cur = result.currency
        pairs: tuple[tuple[str, float, float], ...] = (
            ("Parts", result.pc_base_price_today, result.pc_base_price_future_nominal),
            ("Import tax", result.import_tax_today, result.import_tax_future_nominal),
            ("Shipping and clearance", result.shipping_today, result.shipping_future_nominal),
            ("Loan interest", result.total_interest_nominal, 0.0),
            ("Total paid", result.total_outlay_loan_nominal, result.pc_price_future_nominal),
            ("PC use missed, in today's money", 0.0, result.pv_early_use_benefit),
            (
                "Total cost in today's money",
                result.pv_loan_option,
                result.pv_wait_option + result.pv_early_use_benefit,
            ),
        )
        self._fill_table(
            self._summary_tree,
            [
                (name, format_currency(loan, cur), format_currency(wait, cur))
                for name, loan, wait in pairs
            ],
        )

    def _render_schedule_table(self, result: AnalysisResult) -> None:
        def show(amount: float) -> str:
            return format_currency(amount, result.currency)

        self._fill_table(
            self._sched_tree,
            [
                (
                    str(entry.month),
                    show(entry.payment),
                    show(entry.interest_portion),
                    show(entry.principal_portion),
                    show(entry.remaining_balance),
                    show(entry.present_value),
                )
                for entry in result.schedule
            ],
        )

    def _render_sensitivity_table(self, inputs: AnalysisInputs) -> None:
        cur = inputs.currency
        rows: list[tuple[str, ...]] = []
        for apr in sorted({*_SENSITIVITY_RATES, inputs.loan_annual_rate_pct}):
            sim = analyze_pc_loan(replace(inputs, loan_annual_rate_pct=apr))
            choice = "Too close" if is_close_call(sim) else "Buy now" if sim.worth_it else "Wait"
            rows.append(
                (
                    f"{apr:g}%",
                    _money(sim.monthly_payment, cur),
                    _money(sim.pv_loan_option, cur),
                    _money(sim.net_total_advantage, cur, signed=True),
                    choice,
                )
            )
        self._fill_table(self._sens_tree, rows)


def launch_gui() -> None:
    """Create and run the desktop Tkinter application."""
    ui.enable_high_dpi()
    root = tk.Tk()
    PCLoanDiscountApp(root)
    root.mainloop()
