"""Plotly figures using the shared dark CarbonLens palette."""
from __future__ import annotations

import re

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.components.theme import AMBER, CARBON, GREY, MUTED, RED, SCOPE_COLORS, SEAWEED, TEAL, WHITE
from app.components.i18n import display_category, t

GAP = dict(line=dict(color=WHITE, width=2))
_LATIN_OR_NUMBER = re.compile(
    r"[A-Za-z][A-Za-z0-9]*(?:[./][A-Za-z0-9]+)*(?:[ /_-][A-Za-z][A-Za-z0-9]*(?:[./][A-Za-z0-9]+)*)*|[+-]?\d[\d,]*(?:\.\d+)?(?:-\d+)*(?:%|/[A-Za-z0-9]+)?"
)


def _plot_text(value: str) -> str:
    if st.session_state.get("lang") != "ar":
        return value
    return _LATIN_OR_NUMBER.sub(lambda match: f"\u2066{match.group(0)}\u2069", value)


def _title(key: str, unit: str | None = None, **kwargs) -> dict:
    value = t(key, isolate=False, **kwargs)
    if unit:
        value = f"{value} ({unit})"
    value = _plot_text(value)
    if st.session_state.get("lang") == "ar":
        return dict(text=value, x=1, xanchor="right")
    return dict(text=value, x=0, xanchor="left")


def _axis_label(value: str) -> str:
    return _plot_text(value)


def scope_stack_monthly(monthly: pd.DataFrame, anomaly_months: list[str]) -> go.Figure:
    f = go.Figure()
    for col, key, s in (("scope1_t", "scope.one", 1), ("scope2_t", "scope.two", 2), ("scope3_t", "scope.three", 3)):
        name = t(key, isolate=False)
        display_name = _plot_text(name)
        f.add_bar(x=monthly.month, y=monthly[col], name=display_name, marker=dict(color=SCOPE_COLORS[s], **GAP),
                  hovertemplate=f"{display_name}<br>%{{x}}: %{{y:,.0f}} t CO2e<extra></extra>")
    for m in anomaly_months:
        tot = float(monthly.set_index("month").loc[m, "total_t"])
        f.add_annotation(x=m, y=tot, text=_plot_text(t("chart.anomaly", isolate=False)), showarrow=True, arrowhead=0,
                         ay=-28, font=dict(color=AMBER, size=11), arrowcolor=AMBER)
    f.update_layout(barmode="stack", title=_title("chart.monthly", "t CO2e"), height=380,
                    yaxis_title=_axis_label("t CO2e"), margin=dict(l=10, r=60, t=75, b=10))
    return f


def intensity_trend(monthly: pd.DataFrame, flags: list[dict]) -> go.Figure:
    f = go.Figure()
    f.add_scatter(x=monthly.month, y=monthly.onsite_intensity_kg_t, mode="lines+markers", name=_plot_text(t("chart.onsite", isolate=False)),
                  line=dict(color=TEAL, width=2), marker=dict(size=8, color=TEAL, line=dict(color=WHITE, width=2)),
                  hovertemplate="%{x}: %{y:,.0f} kg CO2e/t<extra></extra>")
    avg = monthly.onsite_t.sum() / monthly.production_t.sum() * 1000
    f.add_hline(y=avg, line=dict(color=MUTED, width=2, dash="dot"), annotation_text=_plot_text(t("chart.average", value=avg, isolate=False)),
                annotation_font_color=CARBON, annotation_position="bottom right")
    fm = sorted({x["month"] for x in flags})
    if fm:
        sub = monthly[monthly.month.isin(fm)]
        txt = ["; ".join(f"{display_category(x['stage'])} {display_category(x['carrier'])} {x['excess_pct']:+.0f}%" for x in flags if x["month"] == m) for m in sub.month]
        f.add_scatter(x=sub.month, y=sub.onsite_intensity_kg_t, mode="markers+text", name=t("chart.anomaly", isolate=False), text=["A"] * len(sub),
                      textposition="top center", textfont=dict(color=AMBER, size=16),
                      marker=dict(size=14, color=AMBER, symbol="diamond", line=dict(color=WHITE, width=2)),
                      customdata=txt, hovertemplate="%{x}<br>%{customdata}<extra>Anomaly</extra>")
    f.update_layout(title=_title("chart.intensity", "Scope 1+2 · kg CO2e/t"), height=360,
                    yaxis_title=_axis_label("kg CO2e/t"), margin=dict(l=10, r=60, t=75, b=10))
    return f


def hbar(df: pd.DataFrame, x: str, y: str, title: str, color: str = TEAL, unit: str = "t CO2e") -> go.Figure:
    d = df.sort_values(x)
    labels = [_plot_text(display_category(value)) for value in d[y]]
    max_value = float(d[x].max()) if not d.empty else 0
    f = go.Figure(go.Bar(x=d[x], y=labels, orientation="h", marker=dict(color=color, **GAP), text=[f"{v:,.0f}" for v in d[x]],
                         textposition="outside", textfont=dict(color=CARBON), cliponaxis=False,
                         hovertemplate=f"%{{y}}: %{{x:,.0f}} {unit}<extra></extra>"))
    title_with_unit = f"{title} ({unit})"
    chart_title = dict(text=_plot_text(title_with_unit), x=1, xanchor="right") if st.session_state.get("lang") == "ar" else title_with_unit
    f.update_layout(title=chart_title, height=max(260, 38 * len(d) + 80), showlegend=False, xaxis_title=_axis_label(unit),
                    xaxis_range=[0, max_value * 1.15 if max_value else 1], margin=dict(l=10, r=65, t=75, b=10))
    return f


def pcf_stack(pcf: dict) -> go.Figure:
    prods = list(pcf)
    labels = [display_category(product) for product in prods]
    f = go.Figure()
    for k, name, s in (("scope1", "Scope 1", 1), ("scope2", "Scope 2", 2), ("scope3", "Scope 3", 3)):
        display_name = _plot_text(t(f"scope.{['one', 'two', 'three'][s - 1]}", isolate=False))
        f.add_bar(x=[_plot_text(label) for label in labels], y=[pcf[p][k] for p in prods], name=display_name,
                  marker=dict(color=SCOPE_COLORS[s], **GAP), cliponaxis=False,
                  text=[f"{pcf[p][k]:,.0f}" for p in prods], textposition="inside", insidetextfont=dict(color="#0c1925"),
                  hovertemplate=f"{name} %{{x}}: %{{y:,.0f}} kg CO2e/t<extra></extra>")
    f.update_layout(barmode="stack", title=_title("chart.pcf", "kg CO2e/t"), height=360,
                    margin=dict(l=10, r=60, t=75, b=10))
    return f


def cbam_compare(c: dict) -> go.Figure:
    """Cost per t: default (red) vs actual (teal), labelled."""
    vals = [c["default"]["cost_per_t"], c["actual"]["cost_per_t"]]
    f = go.Figure(go.Bar(x=[_plot_text(t("chart.default_values", isolate=False)),
                            _plot_text(t("chart.actual_data", isolate=False))], y=vals, marker=dict(color=[RED, TEAL], **GAP),
                         text=[f"€{v:,.2f}/t" for v in vals], textposition="outside", textfont=dict(color=CARBON),
                         cliponaxis=False,
                         hovertemplate="%{x}: €%{y:,.2f}/t<extra></extra>"))
    f.update_layout(title=_title("chart.cbam_cost_product", "EUR/t", product=c["product"]), height=330,
                    showlegend=False, yaxis_title=_axis_label("EUR/t"),
                    yaxis_range=[0, max(vals) * 1.2], margin=dict(l=10, r=65, t=75, b=10))
    return f


def cbam_waterfall(c: dict) -> go.Figure:
    d = c["drivers"]
    f = go.Figure(go.Waterfall(
        x=[_plot_text(t("chart.waterfall_default", isolate=False)), _plot_text(t("chart.waterfall_emissions", isolate=False)),
           _plot_text(t("chart.waterfall_benchmark", isolate=False)), _plot_text(t("chart.waterfall_actual", isolate=False))],
        measure=["absolute", "relative", "relative", "total"],
        y=[c["default"]["cost_per_t"], -d["emissions_effect_per_t"], -d["benchmark_effect_per_t"], 0],
        text=[f"€{c['default']['cost_per_t']:,.2f}", f"−€{d['emissions_effect_per_t']:,.2f}", f"+€{-d['benchmark_effect_per_t']:,.2f}",
              f"€{c['actual']['cost_per_t']:,.2f}"],
        textposition="outside", cliponaxis=False, connector=dict(line=dict(color=GREY, width=1)),
        decreasing=dict(marker=dict(color=SEAWEED)), increasing=dict(marker=dict(color=AMBER)), totals=dict(marker=dict(color=TEAL))))
    cumulative = [
        c["default"]["cost_per_t"],
        c["default"]["cost_per_t"] - d["emissions_effect_per_t"],
        c["default"]["cost_per_t"] - d["emissions_effect_per_t"] - d["benchmark_effect_per_t"],
        c["actual"]["cost_per_t"],
    ]
    low, high = min(0, min(cumulative)), max(cumulative)
    padding = max(abs(low), abs(high), 1) * .15
    f.update_layout(title=_title("chart.cbam_waterfall", "EUR/t"), height=360, showlegend=False,
                    yaxis_title=_axis_label("EUR/t"), yaxis_range=[low - padding, high + padding],
                    margin=dict(l=10, r=65, t=75, b=10))
    return f


def benchmark_chart(rows: list[dict], product: str) -> go.Figure:
    r = [x for x in rows if x["product"] == product]
    names = [_plot_text(t("chart.plant_chain", product=display_category(product), isolate=False))] + [
        _plot_text(t("chart.worldsteel_route", route=display_category(x["route"]), isolate=False)) for x in r
    ]
    vals = [r[0]["plant"]] + [x["benchmark"] for x in r]
    cols = [TEAL] + [MUTED] * len(r)
    f = go.Figure(go.Bar(x=vals, y=names, orientation="h", marker=dict(color=cols, line=dict(color=CARBON, width=0.5)),
                         text=[f"{v:.2f}" for v in vals], textposition="outside", textfont=dict(color=CARBON), cliponaxis=False,
                         hovertemplate="%{y}: %{x:.2f} t CO2e/t crude steel<extra></extra>"))
    f.update_layout(title=_title("chart.benchmark", "t CO2e/t crude steel"), height=300, showlegend=False,
                    yaxis=dict(autorange="reversed"), xaxis_range=[0, max(vals) * 1.15],
                    margin=dict(l=10, r=65, t=75, b=10))
    return f


def before_after(labels: list[str], before: list[float], after: list[float], title: str, unit: str) -> go.Figure:
    f = go.Figure()
    labels = [_plot_text(display_category(label)) for label in labels]
    f.add_bar(x=labels, y=before, name=_plot_text(t("chart.before", isolate=False)), marker=dict(color=TEAL, **GAP), text=[f"{v:,.0f}" for v in before],
              textposition="outside", cliponaxis=False, textfont=dict(color=CARBON))
    f.add_bar(x=labels, y=after, name=_plot_text(t("chart.after", isolate=False)), marker=dict(color=SEAWEED, **GAP), text=[f"{v:,.0f}" for v in after],
              textposition="outside", cliponaxis=False, textfont=dict(color=CARBON))
    max_value = max(before + after) if before or after else 0
    chart_title = dict(text=_plot_text(title), x=1, xanchor="right") if st.session_state.get("lang") == "ar" else title
    f.update_layout(barmode="group", title=chart_title, height=330, yaxis_title=_axis_label(unit),
                    yaxis_range=[0, max_value * 1.2 if max_value else 1], margin=dict(l=10, r=65, t=75, b=10))
    return f


def macc_chart(m: dict) -> go.Figure:
    f = go.Figure()
    for i in m["included"]:
        col = SEAWEED if i["cost_eur_per_t"] < 0 else TEAL
        display_name = display_category(i["name"])
        f.add_bar(x=[i["x_start"] + i["reduction_t"] / 2], y=[i["cost_eur_per_t"]], width=[i["reduction_t"]],
                  name=_plot_text(display_name),
                  marker=dict(color=col, line=dict(color=WHITE, width=2)), text=[_plot_text(display_name[:28])], textposition="outside",
                  cliponaxis=False, textfont=dict(color=CARBON),
                  hovertemplate=f"{_plot_text(display_name)}<br>%{{y:,.0f}} EUR/t CO2e<br>{i['reduction_t']:,.0f} t/yr<extra></extra>")
    costs = [item["cost_eur_per_t"] for item in m["included"]]
    low, high = (min(costs), max(costs)) if costs else (0, 1)
    padding = max(abs(low), abs(high), 1) * .15
    f.update_layout(title=_title("chart.macc"), height=380, showlegend=False,
                    xaxis_title=_axis_label(t("chart.cumulative", isolate=False)),
                    yaxis_title=_axis_label(t("chart.eur_per_t", isolate=False)),
                    yaxis_range=[low - padding, high + padding], margin=dict(l=10, r=65, t=75, b=35))
    return f


def readiness_gauge(score: float) -> go.Figure:
    f = go.Figure(go.Indicator(mode="gauge+number", value=score, number=dict(suffix="%", font=dict(color=CARBON)),
                               gauge=dict(axis=dict(range=[0, 100]), bar=dict(color=SEAWEED), bgcolor="#1d3548", borderwidth=0,
                                          steps=[dict(range=[0, 100], color="#1d3548")])))
    f.update_layout(height=220, margin=dict(l=20, r=20, t=20, b=0))
    return f


def quality_bar(mix: dict) -> go.Figure:
    cols = {
        "Actual": SEAWEED,
        "Literature": TEAL,
        "Calculated": MUTED,
        "Estimated": GREY,
        "Simulated": AMBER,
    }
    f = go.Figure()
    order = ("Actual", "Literature", "Calculated", "Estimated", "Simulated")
    categories = [key for key in order if key in mix] + [key for key in mix if key not in order]
    for key in categories:
        value = max(0.0, float(mix[key]))
        visible_name = t("quality.reference_data", isolate=False) if key == "Simulated" else t(f"badge.{key.lower()}", isolate=False)
        color = cols.get(key, GREY)
        label = f"{visible_name} · {value:.0%}" if value > 0 else ""
        f.add_bar(
            y=["activity"], x=[value * 100], orientation="h", name=_plot_text(visible_name),
            text=[_plot_text(label)], textposition="inside", insidetextanchor="middle",
            insidetextfont=dict(color="#0c1925"), cliponaxis=False,
            marker=dict(color=color, line=dict(color=WHITE, width=1.5)),
            customdata=[visible_name],
            hovertemplate="%{customdata}: %{x:.1f}%<extra></extra>",
        )
    if not any(float(value) > 0 for value in mix.values()):
        f.add_annotation(text=t("chart.no_data", isolate=False), x=.5, y=.5, xref="paper", yref="paper",
                         showarrow=False, font=dict(color=GREY, size=12))
    f.update_layout(
        barmode="stack", height=150, showlegend=True,
        xaxis=dict(range=[0, 100], visible=False), yaxis=dict(visible=False),
        legend=dict(orientation="h", x=0, xanchor="left", y=-.35, yanchor="top"),
        margin=dict(l=0, r=0, t=0, b=25),
    )
    return f
