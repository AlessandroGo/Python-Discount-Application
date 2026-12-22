"""Domain models, regional currency/tax presets, and PC market trend presets."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class InterestType(StrEnum):
    """Supported loan interest calculation methods."""

    SIMPLE = "simple"
    COMPOUND_AMORTIZED = "compound_amortized"
    COMPOUND_LUMP_SUM = "compound_lump_sum"


class CompoundingFrequency(StrEnum):
    """Compounding frequency for compound-interest loans."""

    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMI_ANNUALLY = "semi_annually"
    ANNUALLY = "annually"
    DAILY = "daily"

    @property
    def periods_per_year(self) -> int:
        """Number of compounding periods per year."""
        mapping: dict[CompoundingFrequency, int] = {
            CompoundingFrequency.MONTHLY: 12,
            CompoundingFrequency.QUARTERLY: 4,
            CompoundingFrequency.SEMI_ANNUALLY: 2,
            CompoundingFrequency.ANNUALLY: 1,
            CompoundingFrequency.DAILY: 365,
        }
        return mapping[self]


class CurrencyCode(StrEnum):
    """Supported display and pricing currencies."""

    ZAR = "ZAR"
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"


@dataclass(frozen=True, slots=True)
class ImportTaxConfig:
    """Import tax, customs uplift (e.g. SARS 10% ATV), and shipping/clearance rules.

    Formula applied to base component price `P`:
      - customs_duty = P * (customs_duty_pct / 100)
      - taxable_value (ATV) = P * (1 + customs_uplift_pct / 100) + customs_duty
      - vat = taxable_value * (vat_pct / 100)
      - landed_cost = P + customs_duty + vat + shipping_and_clearance_fee
    """

    enabled: bool = True
    vat_pct: float = 15.0
    customs_uplift_pct: float = 10.0
    customs_duty_pct: float = 0.0
    shipping_and_clearance_fee: float = 1200.0

    @property
    def effective_tax_rate_pct(self) -> float:
        """Combined percentage added on top of base value (excluding flat shipping/clearance)."""
        if not self.enabled:
            return 0.0
        duty = self.customs_duty_pct / 100.0
        uplift = self.customs_uplift_pct / 100.0
        vat = self.vat_pct / 100.0
        total_rate = duty + vat * (1.0 + uplift + duty)
        return total_rate * 100.0


@dataclass(frozen=True, slots=True)
class CurrencyProfile:
    """Locale defaults for currency symbol, import tax rules, rates, and typical prices."""

    code: CurrencyCode
    name: str
    symbol: str
    zar_per_unit: float
    default_loan_rate_pct: float
    default_discount_rate_pct: float
    default_fx_depreciation_pct: float
    default_import_tax: ImportTaxConfig
    tax_note: str


# VAT included in the reference build's South African shop prices.
SHOP_PRICE_VAT_PCT = 15.0

CURRENCY_PROFILES: dict[CurrencyCode, CurrencyProfile] = {
    CurrencyCode.ZAR: CurrencyProfile(
        code=CurrencyCode.ZAR,
        name="South African Rand (ZAR)",
        symbol="R",
        zar_per_unit=1.0,
        default_loan_rate_pct=15.5,
        default_discount_rate_pct=8.5,
        default_fx_depreciation_pct=5.0,
        # Off because the reference build uses local shop prices, which already include VAT.
        default_import_tax=ImportTaxConfig(
            enabled=False,
            vat_pct=15.0,
            customs_uplift_pct=10.0,
            customs_duty_pct=0.0,
            shipping_and_clearance_fee=1200.0,
        ),
        tax_note=(
            "For parts you import yourself, SARS charges 15% VAT on 110% of the value "
            "(16.5% when there is no customs duty), plus any duty and courier fees."
        ),
    ),
    CurrencyCode.USD: CurrencyProfile(
        code=CurrencyCode.USD,
        name="US Dollar (USD)",
        symbol="$",
        zar_per_unit=17.7,
        default_loan_rate_pct=12.0,
        default_discount_rate_pct=5.0,
        default_fx_depreciation_pct=0.0,
        default_import_tax=ImportTaxConfig(
            enabled=True,
            vat_pct=8.0,
            customs_uplift_pct=0.0,
            customs_duty_pct=0.0,
            shipping_and_clearance_fee=0.0,
        ),
        tax_note="Typical US state sales tax (~8%) with no customs uplift.",
    ),
    CurrencyCode.EUR: CurrencyProfile(
        code=CurrencyCode.EUR,
        name="Euro (EUR)",
        symbol="€",
        zar_per_unit=19.0,
        default_loan_rate_pct=9.5,
        default_discount_rate_pct=4.0,
        default_fx_depreciation_pct=0.0,
        default_import_tax=ImportTaxConfig(
            enabled=True,
            vat_pct=20.0,
            customs_uplift_pct=0.0,
            customs_duty_pct=0.0,
            shipping_and_clearance_fee=25.0,
        ),
        tax_note="Standard EU import VAT (~20%) + courier handling.",
    ),
    CurrencyCode.GBP: CurrencyProfile(
        code=CurrencyCode.GBP,
        name="British Pound (GBP)",
        symbol="£",
        zar_per_unit=22.6,
        default_loan_rate_pct=10.5,
        default_discount_rate_pct=4.5,
        default_fx_depreciation_pct=0.0,
        default_import_tax=ImportTaxConfig(
            enabled=True,
            vat_pct=20.0,
            customs_uplift_pct=0.0,
            customs_duty_pct=0.0,
            shipping_and_clearance_fee=20.0,
        ),
        tax_note="Standard UK import VAT (20%) + courier handling.",
    ),
}


@dataclass(frozen=True, slots=True)
class ComponentItem:
    """A single PC build component with base price and expected annual USD/global trend."""

    name: str
    current_price: float
    annual_trend_pct: float


@dataclass(frozen=True, slots=True)
class MarketPreset:
    """Named preset of South African shop prices (in ZAR, with VAT) and annual trends."""

    name: str
    description: str
    components: tuple[ComponentItem, ...]


@dataclass(frozen=True, slots=True)
class AnalysisInputs:
    """Inputs for comparing a financed PC build now vs. waiting to buy later."""

    components: tuple[ComponentItem, ...]
    loan_annual_rate_pct: float
    term_months: int
    discount_rate_pct: float
    currency: CurrencyCode = CurrencyCode.ZAR
    import_tax: ImportTaxConfig = ImportTaxConfig()
    fx_annual_depreciation_pct: float = 5.0
    interest_type: InterestType = InterestType.COMPOUND_AMORTIZED
    compounding_frequency: CompoundingFrequency = CompoundingFrequency.MONTHLY
    simple_lump_sum: bool = False
    down_payment: float = 0.0
    wait_months: int | None = None
    monthly_early_use_value: float = 0.0


@dataclass(frozen=True, slots=True)
class ComponentProjection:
    """Projected nominal and discounted future cost for one PC component."""

    name: str
    base_price_today: float
    landed_price_today: float
    annual_trend_pct: float
    projected_base_price: float
    projected_landed_price: float
    price_change: float
    discounted_future_price: float


@dataclass(frozen=True, slots=True)
class MonthlyCashFlow:
    """Single month entry in the loan repayment and discounting schedule."""

    month: int
    payment: float
    interest_portion: float
    principal_portion: float
    remaining_balance: float
    present_value: float


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """Full comparison output answering whether taking a PC loan is net worth it."""

    currency: CurrencyCode
    currency_symbol: str
    pc_base_price_today: float
    import_tax_today: float
    shipping_today: float
    pc_price_today: float
    down_payment: float
    loan_principal: float
    term_months: int
    wait_months: int
    monthly_payment: float
    total_loan_payments_nominal: float
    total_interest_nominal: float
    total_outlay_loan_nominal: float
    pv_loan_option: float
    pc_base_price_future_nominal: float
    import_tax_future_nominal: float
    shipping_future_nominal: float
    pc_price_future_nominal: float
    pv_wait_option: float
    pv_early_use_benefit: float
    net_financial_advantage: float
    net_total_advantage: float
    nominal_savings_vs_waiting: float
    effective_component_cagr_pct: float
    effective_import_tax_rate_pct: float
    break_even_loan_rate_pct: float | None
    break_even_component_trend_pct: float | None
    worth_it: bool
    component_projections: tuple[ComponentProjection, ...]
    schedule: tuple[MonthlyCashFlow, ...]


def format_currency(amount: float, currency: CurrencyCode, *, signed: bool = False) -> str:
    """Format a monetary value using the locale currency symbol (e.g. R34,500.00)."""
    symbol = CURRENCY_PROFILES[currency].symbol
    if signed:
        prefix = "+" if amount >= 0.0 else "-"
        return f"{prefix}{symbol}{abs(amount):,.2f}"
    if amount < 0.0:
        return f"-{symbol}{abs(amount):,.2f}"
    return f"{symbol}{amount:,.2f}"


def scale_components_for_currency(
    components: tuple[ComponentItem, ...],
    currency: CurrencyCode,
) -> tuple[ComponentItem, ...]:
    """Convert preset prices from ZAR shop prices into the selected currency.

    South African VAT is removed for other currencies, because their profiles add local tax.
    """
    if currency == CurrencyCode.ZAR:
        return components
    divisor = CURRENCY_PROFILES[currency].zar_per_unit * (1.0 + SHOP_PRICE_VAT_PCT / 100.0)
    return tuple(
        ComponentItem(
            name=item.name,
            current_price=round(item.current_price / divisor, 0),
            annual_trend_pct=item.annual_trend_pct,
        )
        for item in components
    )


@dataclass(frozen=True, slots=True)
class MarketSignal:
    """Researched 12-month price outlook for one part category.

    `estimate_pct` is this app's own reading of the cited evidence, not a figure the source
    published. Sources mostly forecast wholesale contract prices one or two quarters ahead.
    """

    part: str
    estimate_pct: float
    headline: str
    evidence: str
    source_name: str
    source_url: str


MARKET_OUTLOOK_DATE = date(2026, 12, 22)
MARKET_OUTLOOK_MONTHS = 12
MARKET_OUTLOOK_STALE_DAYS = 90

RAM_SIGNAL = MarketSignal(
    part="RAM",
    estimate_pct=8.0,
    headline="Still rising, but slowing",
    evidence="Wholesale prices are forecast to level off in late 2027 and fall from 2028.",
    source_name="TrendForce, 27 Nov 2026",
    source_url="https://www.trendforce.com/presscenter/news/20261127-13327.html",
)
SSD_SIGNAL = MarketSignal(
    part="SSD",
    estimate_pct=-12.0,
    headline="Turning down in 2027",
    evidence="Wholesale flash is forecast to fall 0-5% in Q1 and keep falling. Shops lag behind.",
    source_name="TrendForce, 19 Nov 2026",
    source_url="https://www.trendforce.com/presscenter/news/20261119-13314.html",
)
GPU_SIGNAL = MarketSignal(
    part="GPU",
    estimate_pct=15.0,
    headline="More increases expected",
    evidence="A December Radeon rise was reportedly pushed to 2027 as video memory costs climb.",
    source_name="PC Gamer, 21 Dec 2026",
    source_url=(
        "https://www.pcgamer.com/hardware/graphics-cards/its-a-christmas-miracle-the-last-amd-"
        "gpu-price-hike-of-the-year-has-been-cancelled-to-save-more-misery-until-2027/"
    ),
)
CPU_SIGNAL = MarketSignal(
    part="CPU",
    estimate_pct=5.0,
    headline="Small rise possible",
    evidence="Intel is reported to be planning about 10% in March. Intel has not confirmed it.",
    source_name="Shattered.io",
    source_url="https://shattered.io/intel-cpu-price-hike-march-2027/",
)
PLATFORM_SIGNAL = MarketSignal(
    part="Board, PSU, case",
    estimate_pct=6.0,
    headline="Boards edging up",
    evidence="Rising circuit board and copper costs are reported to be lifting motherboard prices.",
    source_name="PC Central, 20 Nov 2026",
    source_url=(
        "https://pccentral.net/asus-b850-prices-jump-30-percent-japan-motherboard-"
        "component-costs-rise-15-percent-q1-2027/"
    ),
)

MARKET_SIGNALS: tuple[MarketSignal, ...] = (
    RAM_SIGNAL,
    SSD_SIGNAL,
    GPU_SIGNAL,
    CPU_SIGNAL,
    PLATFORM_SIGNAL,
)


def market_outlook_is_stale(today: date) -> bool:
    """Return whether the bundled market research is too old to rely on."""
    return (today - MARKET_OUTLOOK_DATE).days > MARKET_OUTLOOK_STALE_DAYS


def _build_with_trends(
    *, ram: float, gpu: float, cpu: float, ssd: float, platform: float
) -> tuple[ComponentItem, ...]:
    """Return the reference mid-range build with the given annual trends.

    Prices are rounded South African shop prices including VAT, looked up on 22 Dec 2026.
    Some shop pages were saved copies up to three days old.
      - RAM: between the cheapest in-stock DDR5-6000 kits at Evetech (R9,999) and Wootware
        (R11,399).
      - GPU: between the cheapest in-stock RTX 5070 at Evetech (R17,999) and the Gigabyte
        Windforce OC at Wootware (R18,999).
      - CPU: R6,399 at both Evetech and Wootware, without a cooler.
      - SSD: WD Blue SN5100 at Evetech (R4,999).
      - Motherboard, PSU, case: about R4,400 for a B850 ATX WiFi board (Evetech R4,299,
        Wootware R4,579), R2,300 for a 750W Gold PSU, and R1,300 for a case (both Evetech).
    """
    return (
        ComponentItem(name="RAM (32GB DDR5)", current_price=10700.0, annual_trend_pct=ram),
        ComponentItem(name="GPU (RTX 5070 class)", current_price=18500.0, annual_trend_pct=gpu),
        ComponentItem(name="CPU (Ryzen 7 9700X)", current_price=6400.0, annual_trend_pct=cpu),
        ComponentItem(name="SSD (2TB NVMe)", current_price=5000.0, annual_trend_pct=ssd),
        ComponentItem(
            name="Motherboard, PSU, case", current_price=8000.0, annual_trend_pct=platform
        ),
    )


DEFAULT_COMPONENTS: tuple[ComponentItem, ...] = _build_with_trends(
    ram=RAM_SIGNAL.estimate_pct,
    gpu=GPU_SIGNAL.estimate_pct,
    cpu=CPU_SIGNAL.estimate_pct,
    ssd=SSD_SIGNAL.estimate_pct,
    platform=PLATFORM_SIGNAL.estimate_pct,
)


MARKET_PRESETS: tuple[MarketPreset, ...] = (
    MarketPreset(
        name="Current outlook (Dec 2026)",
        description="Our 12-month estimates from the research shown above.",
        components=DEFAULT_COMPONENTS,
    ),
    MarketPreset(
        name="Memory and GPU spike",
        description="What if: AI demand keeps memory short and graphics cards jump again.",
        components=_build_with_trends(ram=25.0, gpu=35.0, cpu=10.0, ssd=5.0, platform=12.0),
    ),
    MarketPreset(
        name="Memory eases early",
        description="What if: RAM turns down in 2027 and SSD prices drop quickly.",
        components=_build_with_trends(ram=-10.0, gpu=5.0, cpu=0.0, ssd=-25.0, platform=3.0),
    ),
    MarketPreset(
        name="Normal yearly price drops",
        description="What if: parts go back to getting cheaper every year.",
        components=_build_with_trends(ram=-8.0, gpu=-10.0, cpu=-10.0, ssd=-12.0, platform=-2.0),
    ),
    MarketPreset(
        name="Flat prices",
        description="Part prices stay put, so only interest, currency, and tax matter.",
        components=_build_with_trends(ram=0.0, gpu=0.0, cpu=0.0, ssd=0.0, platform=0.0),
    ),
)
