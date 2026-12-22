# Python Discount Application (`pc-loan-discount`)

Desktop Python application (defaulting to South African Rand `ZAR`) to discount simple or compound interest loans over a period and compare them against projected landed PC component costs—accounting for South African import tax (SARS 15% VAT on 110% ATV = 16.5% effective + optional customs duty + courier clearance/shipping), Rand FX weakening, and per-component hardware price trends (RAM, GPU, CPU, NVMe SSD).

## Features

- **South African Rand (`ZAR`) default & multi-currency**: Built-in locale profiles for `ZAR (R)`, `USD ($)`, `EUR (€)`, and `GBP (£)`.
- **South African import tax & FX model**: Models SARS customs valuation (`Customs Duty + VAT × (110% ATV + Duty) + Shipping/Clearance`) plus annual ZAR weakening against USD so both today's and future landed costs reflect real local prices. Off by default for `ZAR`, because the default build uses local shop prices that already include VAT. Turn it on when you enter prices for parts you import yourself.
- **Loan discounting**: Supports Simple Interest (monthly instalments or lump sum), Compound Interest (amortized monthly), and Compound Interest (lump sum at maturity) with selectable compounding frequency (monthly, quarterly, semi-annually, annually, daily).
- **South African shop prices**: The default build uses December 2026 prices from Evetech and Wootware, including VAT. The sources are listed next to the prices in `models.py`. Other currencies convert these prices without South African VAT.
- **PC component price trends**: Itemize your build (RAM, GPU, CPU, NVMe SSD, Motherboard/PSU/Case, or custom parts) with per-component annual price trends and built-in scenarios (*Current outlook*, *Memory and GPU spike*, *Memory eases early*, *Normal yearly price drops*, *Flat prices*).
- **Market outlook**: A 12-month price estimate for each part, with the evidence and a link to its source. The estimates are this project's own reading of the sources, not published forecasts. To refresh them, edit `MARKET_SIGNALS`, `MARKET_OUTLOOK_DATE`, and the reference prices in `models.py`. The app warns when the research is more than 90 days old.
- **Cost of waiting chart**: Shows what the build costs in today's money for every month you wait, against the cost of the loan, and which parts are cheaper to buy now or later.
- **Net Present Value (NPV) verdict & thresholds**: Discounts every loan payment and future landed PC cost back to today's money using your discount rate / opportunity cost, plus optional monthly early-use value, break-even loan APR, break-even global component trend, payment schedule, and APR sensitivity table.

## Setup

Required after every clone (syncs dependencies and activates the repository's `.githooks/`):

```bash
make setup
```

## Run

Desktop GUI (`tkinter`, Python stdlib — zero runtime dependencies):

```bash
make dev
```

Quick terminal summary report (defaults to `ZAR` shop prices, with import tax off):

```bash
uv run python -m pc_loan_discount --cli
uv run python -m pc_loan_discount --cli --currency ZAR --loan-rate 15.5 --import-tax --duty-pct 15
uv run python -m pc_loan_discount --cli --currency USD --no-import-tax --loan-rate 12
```

## Build Standalone Executable

Creates a single-file desktop executable in `dist/pc-loan-discount.exe` (Windows) using PyInstaller:

```bash
make build
```

## Test & Quality Checks

```bash
make test       # run pytest with coverage
make lint       # ruff check + format check
make typecheck  # pyright (strict)
make audit      # pip-audit dependency vulnerability scan
make check      # lint + typecheck + test (same as CI)
```
