"""Colours, fonts, and ttk styling for the desktop interface."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import ttk

BG = "#13151a"
PANEL = "#1b1e24"
FIELD = "#252932"
LINE = "#343a46"
TEXT = "#eceef2"
MUTED = "#a3abb9"
DISABLED = "#6d7583"
SELECTED = "#2c3f5a"
LOAN = "#3987e5"
WAIT = "#d95926"
ERROR = "#ff8f85"
PRICE_UP = "#f2a65a"
PRICE_DOWN = "#4cc38a"

_FONT_PREFERENCES = ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Inter", "Noto Sans")


def enable_high_dpi() -> None:
    """Ask Windows for sharp rendering on scaled displays. Must run before `tk.Tk()`."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            return


@dataclass(frozen=True, slots=True)
class Theme:
    """Resolved font family and display scale for one root window."""

    family: str
    scale: float

    def px(self, value: float) -> int:
        """Convert a size designed at 96 DPI to this display's pixels."""
        return round(value * self.scale)

    def font(self, size: int = 10, *, bold: bool = False) -> tuple[str, int, str]:
        """Return a Tk font description in the interface family."""
        return (self.family, size, "bold" if bold else "normal")


def apply_theme(root: tk.Tk) -> Theme:
    """Style every ttk widget class used by the app and return the resolved theme."""
    installed = set(tkfont.families(root))
    family = next(
        (name for name in _FONT_PREFERENCES if name in installed),
        str(tkfont.nametofont("TkDefaultFont").actual("family")),
    )
    theme = Theme(family=family, scale=max(1.0, root.winfo_fpixels("1i") / 96.0))
    px = theme.px

    root.configure(bg=BG)
    dropdown = {
        "background": FIELD,
        "foreground": TEXT,
        "selectBackground": SELECTED,
        "selectForeground": TEXT,
        "font": theme.font(),
    }
    for option, value in dropdown.items():
        # typeshed leaves option_add's parameters untyped
        root.option_add(f"*TCombobox*Listbox.{option}", value)  # pyright: ignore

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        ".",
        background=PANEL,
        foreground=TEXT,
        font=theme.font(),
        bordercolor=LINE,
        lightcolor=PANEL,
        darkcolor=PANEL,
        troughcolor=PANEL,
        focuscolor=LOAN,
    )
    style.configure("App.TFrame", background=BG)
    style.configure("TFrame", background=PANEL)
    style.configure("TLabel", background=PANEL, foreground=TEXT)
    style.configure("Muted.TLabel", foreground=MUTED, font=theme.font(9))
    style.configure("Error.TLabel", background=BG, foreground=ERROR)
    style.configure("Up.Estimate.TLabel", foreground=PRICE_UP)
    style.configure("Down.Estimate.TLabel", foreground=PRICE_DOWN)
    style.configure("AppMuted.TLabel", background=BG, foreground=MUTED, font=theme.font(9))
    style.configure("AppTitle.TLabel", background=BG, font=theme.font(14, bold=True))
    style.configure("PartName.TLabel", font=theme.font(10, bold=True))
    style.configure("Estimate.TLabel", font=theme.font(16, bold=True))
    style.configure("Verdict.TLabel", font=theme.font(20, bold=True))
    style.configure("StatValue.TLabel", font=theme.font(12, bold=True))

    for name in ("TEntry", "TCombobox"):
        style.configure(
            name,
            fieldbackground=FIELD,
            foreground=TEXT,
            insertcolor=TEXT,
            background=FIELD,
            arrowcolor=MUTED,
            arrowsize=px(12),
            lightcolor=FIELD,
            darkcolor=FIELD,
            selectbackground=SELECTED,
            selectforeground=TEXT,
            padding=px(5),
        )
        style.map(
            name,
            fieldbackground=[("disabled", PANEL), ("readonly", FIELD)],
            foreground=[("disabled", DISABLED)],
            bordercolor=[("focus", LOAN)],
            lightcolor=[("focus", LOAN)],
            background=[("active", LINE)],
        )
    style.map(
        "TCombobox",
        selectbackground=[("readonly", FIELD)],
        selectforeground=[("disabled", DISABLED), ("readonly", TEXT)],
    )

    style.configure(
        "TCheckbutton",
        indicatorbackground=FIELD,
        indicatorforeground=TEXT,
        indicatorsize=px(14),
        padding=px(2),
    )
    style.map(
        "TCheckbutton",
        background=[("active", PANEL)],
        foreground=[("disabled", DISABLED)],
        indicatorbackground=[("disabled", PANEL), ("selected", LOAN)],
    )

    style.configure(
        "TButton", background=FIELD, bordercolor=LINE, padding=(px(10), px(5)), relief="flat"
    )
    style.map("TButton", background=[("active", LINE)], bordercolor=[("focus", LOAN)])
    style.configure("Remove.TButton", foreground=MUTED, padding=(px(2), px(4)))
    style.configure(
        "Link.TButton",
        background=PANEL,
        foreground=MUTED,
        borderwidth=0,
        width=0,
        padding=0,
        font=(family, 9, "underline"),
    )
    style.map(
        "Link.TButton",
        background=[("active", PANEL)],
        foreground=[("active", TEXT), ("focus", TEXT)],
    )

    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=0)
    style.configure(
        "TNotebook.Tab", background=BG, foreground=MUTED, padding=(px(12), px(7)), borderwidth=0
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", PANEL)],
        foreground=[("selected", TEXT), ("active", TEXT)],
        lightcolor=[("selected", PANEL), ("!selected", BG)],
        bordercolor=[("selected", LINE), ("!selected", BG)],
        padding=[("selected", (px(12), px(7)))],
        expand=[("selected", 0)],
    )

    style.configure(
        "Treeview",
        background=PANEL,
        fieldbackground=PANEL,
        foreground=TEXT,
        borderwidth=0,
        rowheight=px(26),
    )
    style.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", TEXT)])
    style.configure(
        "Treeview.Heading",
        background=PANEL,
        foreground=MUTED,
        font=theme.font(9),
        relief="flat",
        padding=(px(4), px(5)),
    )
    style.map("Treeview.Heading", background=[("active", PANEL)])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    style.layout(
        "Vertical.TScrollbar",
        [
            (
                "Vertical.Scrollbar.trough",
                {"sticky": "ns", "children": [("Vertical.Scrollbar.thumb", {"sticky": "nswe"})]},
            )
        ],
    )
    style.configure(
        "Vertical.TScrollbar",
        background=LINE,
        troughcolor=PANEL,
        bordercolor=PANEL,
        lightcolor=LINE,
        darkcolor=LINE,
        arrowsize=px(9),
        gripcount=0,
    )
    style.map("Vertical.TScrollbar", background=[("active", DISABLED)])
    return theme
