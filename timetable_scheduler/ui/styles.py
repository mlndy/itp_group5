"""Dark ttk styling helpers for the desktop UI."""

from __future__ import annotations

from tkinter import ttk

COLORS = {
    "window": "#101311",
    "card": "#181C19",
    "surface": "#222823",
    "raised": "#2A312B",
    "border": "#38433A",
    "text": "#F3F6F3",
    "muted": "#A7B1A9",
    "accent": "#2FA77B",
    "accent_hover": "#3BBA8C",
    "info": "#5B91D1",
    "success": "#61C985",
    "warning": "#F2B84B",
    "error": "#E86D72",
    "disabled": "#6E786F",
}


def configure_styles(root) -> None:
    """Apply a dark clam ttk style suitable for the desktop UI."""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    style.configure(".", font=("Segoe UI", 10), background=COLORS["window"], foreground=COLORS["text"])
    style.configure("App.TFrame", background=COLORS["window"])
    style.configure("Topbar.TFrame", background=COLORS["card"], relief="flat")
    style.configure("Card.TFrame", background=COLORS["card"], relief="flat", borderwidth=1)
    style.configure("Surface.TFrame", background=COLORS["surface"], relief="flat")
    style.configure("Raised.TFrame", background=COLORS["raised"], relief="flat")

    style.configure("Eyebrow.TLabel", background=COLORS["window"], foreground=COLORS["accent"], font=("Segoe UI", 9, "bold"))
    style.configure("Title.TLabel", background=COLORS["window"], foreground=COLORS["text"], font=("Segoe UI", 24, "bold"))
    style.configure("Subtitle.TLabel", background=COLORS["window"], foreground=COLORS["muted"], font=("Segoe UI", 10))
    style.configure("Step.TLabel", background=COLORS["surface"], foreground=COLORS["muted"], font=("Segoe UI", 9, "bold"))
    style.configure("ActiveStep.TLabel", background=COLORS["surface"], foreground=COLORS["accent"], font=("Segoe UI", 9, "bold"))
    style.configure("FieldLabel.TLabel", background=COLORS["card"], foreground=COLORS["text"], font=("Segoe UI", 11, "bold"))
    style.configure("Filename.TLabel", background=COLORS["card"], foreground=COLORS["muted"], font=("Segoe UI", 10))
    style.configure("Message.TLabel", background=COLORS["card"], foreground=COLORS["muted"], font=("Segoe UI", 9))
    style.configure("SurfaceMessage.TLabel", background=COLORS["surface"], foreground=COLORS["muted"], font=("Segoe UI", 9))
    style.configure("Ready.TLabel", background=COLORS["card"], foreground=COLORS["success"], font=("Segoe UI", 9, "bold"))
    style.configure("Waiting.TLabel", background=COLORS["card"], foreground=COLORS["muted"], font=("Segoe UI", 9, "bold"))
    style.configure("Error.TLabel", background=COLORS["card"], foreground=COLORS["error"], font=("Segoe UI", 9, "bold"))
    style.configure("Stage.TLabel", background=COLORS["window"], foreground=COLORS["text"], font=("Segoe UI", 12, "bold"))
    style.configure("Success.TLabel", background=COLORS["window"], foreground=COLORS["success"], font=("Segoe UI", 11, "bold"))
    style.configure("Percent.TLabel", background=COLORS["card"], foreground=COLORS["accent"], font=("Segoe UI", 20, "bold"))
    style.configure("MetricLabel.TLabel", background=COLORS["card"], foreground=COLORS["muted"], font=("Segoe UI", 9, "bold"))
    style.configure("MetricValue.TLabel", background=COLORS["card"], foreground=COLORS["text"], font=("Segoe UI", 13, "bold"))
    style.configure("OutputLabel.TLabel", background=COLORS["surface"], foreground=COLORS["text"], font=("Segoe UI", 10, "bold"))

    style.configure(
        "TButton",
        background=COLORS["surface"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        focusthickness=0,
        padding=(14, 8),
    )
    style.map(
        "TButton",
        background=[("disabled", COLORS["card"]), ("active", COLORS["raised"])],
        foreground=[("disabled", COLORS["disabled"]), ("active", COLORS["text"])],
    )
    style.configure(
        "Primary.TButton",
        background=COLORS["accent"],
        foreground=COLORS["text"],
        bordercolor=COLORS["accent"],
        font=("Segoe UI", 10, "bold"),
        padding=(16, 10),
    )
    style.map(
        "Primary.TButton",
        background=[("disabled", COLORS["surface"]), ("active", COLORS["accent_hover"])],
        foreground=[("disabled", COLORS["disabled"]), ("active", COLORS["text"])],
    )
    style.configure(
        "Danger.TButton",
        background=COLORS["surface"],
        foreground=COLORS["error"],
        bordercolor=COLORS["border"],
        padding=(14, 8),
    )
    style.map("Danger.TButton", background=[("active", COLORS["raised"])])
    style.configure(
        "Dark.Horizontal.TProgressbar",
        troughcolor=COLORS["surface"],
        background=COLORS["accent"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["accent"],
        darkcolor=COLORS["accent"],
        thickness=12,
    )
    style.configure("TNotebook", background=COLORS["window"], borderwidth=0, tabmargins=(0, 0, 0, 8))
    style.configure(
        "TNotebook.Tab",
        background=COLORS["surface"],
        foreground=COLORS["muted"],
        padding=(18, 10),
        borderwidth=0,
        font=("Segoe UI", 9, "bold"),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", COLORS["accent"]), ("active", COLORS["raised"])],
        foreground=[("selected", COLORS["text"]), ("active", COLORS["text"])],
    )
