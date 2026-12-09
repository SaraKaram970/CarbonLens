"""Dark CarbonLens palette and shared Plotly template."""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

SKY = "#74b3ce"
CYAN = "#508991"
MINT = "#09bc8a"
JET = "#172a3a"
TEAL_DARK = "#004346"
INK = "#e6f0f5"
GRID = "rgba(116,179,206,.08)"
LINE = "rgba(116,179,206,.16)"
SURFACE = "#1d3548"
AMBER = "#e3a63f"
RED = "#ec6b5c"
GREY = "#8fa7b8"

# Legacy names retained for chart callers.
TEAL = SKY
CARBON = INK
SEAWEED = MINT
MUTED = CYAN
WHITE = SURFACE
ALABASTER = LINE

SCOPE_COLORS = {
    1: MINT,
    2: SKY,
    3: CYAN,
    "Scope 1": MINT,
    "Scope 2": SKY,
    "Scope 3": CYAN,
}

pio.templates["carbonlens"] = go.layout.Template(layout=go.Layout(
    font=dict(family='Inter, "Noto Sans Arabic", sans-serif', color=INK, size=13),
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    colorway=[MINT, SKY, CYAN, GREY, AMBER, RED],
    xaxis=dict(gridcolor=GRID, linecolor=LINE, zerolinecolor=LINE, zeroline=False, ticks="", color=INK),
    yaxis=dict(gridcolor=GRID, linecolor=LINE, zerolinecolor=LINE, zeroline=False, ticks="", color=INK),
    legend=dict(orientation="h", yanchor="bottom", y=1.04, x=0, bgcolor="rgba(0,0,0,0)", font=dict(color=INK)),
    margin=dict(l=10, r=10, t=75, b=10),
    bargap=0.25,
    hoverlabel=dict(bgcolor=SURFACE, bordercolor=LINE, font_color=INK),
    title=dict(font=dict(size=15, color=INK), x=0, xanchor="left", y=0.96, yanchor="top"),
))
pio.templates.default = "carbonlens"
