"""Arabic deterministic explanations using the same result context and number strings."""
from __future__ import annotations

import calendar

MONTH_NAMES = {
    1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو",
    7: "يوليو", 8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر",
}


def template_answer(agent, question: str, intent: str, numbers_used: list[str]) -> str:
    ctx = agent.ctx
    result = agent.res
    if intent == "month":
        from carbonlens.analysis.hotspots import month_drivers

        hotspots = result.analysis["hotspots"]
        month = agent._month_in(question) or hotspots["highest_month_total"]
        drivers = month_drivers(result.emissions, result.monthly, month)
        name = MONTH_NAMES[int(month[5:7])]
        facts = (
            f"في {name} {month[:4]} بلغت انبعاثات الموقع "
            f"{_fmt(drivers['onsite_t'])} t CO2e مقارنة بمتوسط "
            f"{_fmt(drivers['avg_onsite_t'])} t. "
            f"أثر الإنتاج {drivers['production_effect_t']:+,.0f} t، وأثر الشدة "
            f"{drivers['intensity_effect_t']:+,.0f} t."
        )
    elif intent == "cbam_saving":
        parts = []
        for product, cbam in ctx["cbam"].items():
            parts.append(
                f"للمنتج **{product} (CN {cbam['cn_code']})**: التكلفة بالقيم الافتراضية "
                f"€{cbam['default']['cost_eur_per_t']:,.2f}/t، وبالبيانات الفعلية "
                f"€{cbam['actual']['cost_eur_per_t']:,.2f}/t؛ التوفير "
                f"€{cbam['saving_eur_per_t']:,.2f}/t."
            )
        cbam = next(iter(ctx["cbam"].values()))
        parts.append(
            f"يعتمد الفرق على أثر الانبعاثات وأثر معيار التخصيص المجاني. الكريات سلائف ذات صلة بـ CBAM، "
            f"وتعتمد النتيجة الفعلية على قيمة SEE الموثقة من المورد، مثل عنصر الجاهزية G5.2."
        )
        facts = " ".join(parts)
    elif intent == "pcf":
        facts = " ".join(
            f"**{product}: {_fmt(data['total'])} kg CO2e/t** "
            f"(Scope 1 {_fmt(data['scope1'])}، Scope 2 {_fmt(data['scope2'])}، Scope 3 {_fmt(data['scope3'])}). "
            "هذه بصمة من المهد إلى البوابة وفق حدود EPD، وليست انبعاثات CBAM المباشرة."
            for product, data in ctx["pcf_kg_per_t"].items()
        )
    elif intent == "readiness":
        readiness = ctx["readiness"]
        facts = (
            f"جاهزية بيانات CBAM هي {readiness['score_pct']:.0f}%. "
            f"العناصر المفتوحة: {'؛ '.join(readiness['gaps'][:8])}. "
            "يُعد CarbonLens بيانات جاهزة للتحقق؛ وتبقى مسؤولية التحقق على جهة تحقق معتمدة والمستورد في الاتحاد الأوروبي."
        )
    elif intent == "anomaly":
        anomalies = ctx["anomalies"]
        facts = (
            "لم تُرصد حالات شذوذ في شدة استهلاك الطاقة الشهرية."
            if not anomalies else
            "حالات الشذوذ المرصودة: " + "؛ ".join(
                f"{item['month']}، {item['stage']}، {item['carrier'].replace('_', ' ')}: "
                f"{item['intensity']:,.1f} {item['unit']} مقابل وسيط {item['median_intensity']:,.1f} "
                f"({item['excess_pct']:+.0f}%)"
                for item in anomalies
            )
        )
    elif intent == "benchmark":
        rows = [row for row in ctx["benchmark_t_per_t_crude_steel"] if row["route"] in ("DRI-EAF", "Global average")]
        facts = "المقارنة بعد مواءمة الحدود إلى طن الفولاذ الخام وفق worldsteel: " + "؛ ".join(
            f"سلسلة {row['product']}، {row['route']}: {row['plant']} مقابل {row['benchmark']} t CO2e/t"
            for row in rows
        ) + ". لا تجوز مقارنة PCF مباشرةً عند اختلاف الحدود."
    elif intent == "options":
        facts = "أهم الخيارات المرتبة: " + "؛ ".join(
            f"{item['rank']}. {item['name']} — خفض {_fmt(item['reduction_tco2e_per_yr'])} t CO2e/yr"
            for item in ctx["top_options"][:5]
        )
    else:
        kpis = ctx["kpis"]
        readiness = ctx.get("readiness", {})
        facts = (
            f"إجمالي الانبعاثات {_fmt(kpis['total_tco2e']['value'])} t CO2e/yr "
            f"(Scope 1 {_fmt(kpis['scope1']['value'])}، Scope 2 {_fmt(kpis['scope2']['value'])}، "
            f"Scope 3 {_fmt(kpis['scope3']['value'])})؛ جاهزية البيانات "
            f"{readiness.get('score_pct', 0):.0f}%. يمكنك السؤال عن CBAM أو PCF أو الشذوذ أو خيارات الخفض."
        )
    return f"{facts}\n\nNumbers used: " + (", ".join(numbers_used) if numbers_used else "لا توجد أرقام محددة.")


def _fmt(value) -> str:
    return f"{value:,.0f}"
