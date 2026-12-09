"""Inline SVG marks and abstract product-flow illustrations."""


_STAGE_VISUALS = {
    "collect": """
      <svg class="cl-visual-svg cl-visual-collect" viewBox="0 0 180 72" aria-hidden="true">
        <path class="cl-visual-stroke" d="M56 14h43l17 17v29H56z"/>
        <path class="cl-visual-stroke" d="M99 14v18h17M67 40h36M67 47h22"/>
        <rect class="cl-visual-track" x="30" y="58" width="82" height="5" rx="2.5"/>
        <rect class="cl-visual-progress" x="30" y="58" width="82" height="5" rx="2.5"/>
        <rect class="cl-visual-pill" x="122" y="38" width="35" height="19" rx="9.5"/>
        <path class="cl-visual-check" d="m132 47 4 4 9-10"/>
      </svg>
    """,
    "calculate": """
      <svg class="cl-visual-svg cl-visual-calculate" viewBox="0 0 180 72" aria-hidden="true">
        <path class="cl-visual-axis" d="M35 59h112"/>
        <rect class="cl-scope-one" x="49" y="31" width="20" height="28" rx="3"/>
        <rect class="cl-scope-two" x="81" y="21" width="20" height="38" rx="3"/>
        <rect class="cl-scope-three" x="113" y="12" width="20" height="47" rx="3"/>
      </svg>
    """,
    "diagnose": """
      <svg class="cl-visual-svg cl-visual-diagnose" viewBox="0 0 180 72" aria-hidden="true">
        <path class="cl-visual-grid" d="M28 20h124M28 37h124M28 54h124"/>
        <path class="cl-diagnose-line" d="m30 48 24-5 22 3 22-18 20 9 31-19"/>
        <circle class="cl-anomaly-ring" cx="98" cy="28" r="8"/>
        <circle class="cl-anomaly-dot" cx="98" cy="28" r="3.5"/>
      </svg>
    """,
    "decide": """
      <svg class="cl-visual-svg cl-visual-decide" viewBox="0 0 180 72" aria-hidden="true">
        <path class="cl-visual-stroke" d="M35 20h12M35 36h12M35 52h12"/>
        <rect class="cl-rank-track" x="56" y="15" width="88" height="7" rx="3.5"/>
        <rect class="cl-rank-first" x="56" y="15" width="68" height="7" rx="3.5"/>
        <rect class="cl-rank-track" x="56" y="31" width="88" height="7" rx="3.5"/>
        <rect class="cl-rank-second" x="56" y="31" width="50" height="7" rx="3.5"/>
        <rect class="cl-rank-track" x="56" y="47" width="88" height="7" rx="3.5"/>
        <rect class="cl-rank-third" x="56" y="47" width="34" height="7" rx="3.5"/>
        <rect class="cl-visual-pill" x="112" y="52" width="37" height="16" rx="8"/>
        <path class="cl-visual-check" d="m122 60 3 3 8-8"/>
      </svg>
    """,
}

_ICONS = {
    "overview": '<path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"/>',
    "data": '<path d="M4 6h6l2 2h8v10H4z"/><path d="M9 13h7m-3-3 3 3-3 3"/>',
    "inventory": '<path d="M4 19V5m0 14h16"/><path d="M7 15h3v4H7zM12 10h3v9h-3zM17 6h3v13h-3z"/>',
    "diagnosis": '<circle cx="10" cy="10" r="6"/><path d="m14.5 14.5 5 5M7 11l2-2 2 1 3-3"/>',
    "cbam": '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v5h4M9 12h7M9 16h7"/>',
    "optimization": '<path d="M5 5v14M12 5v14M19 5v14"/><circle cx="5" cy="10" r="2"/><circle cx="12" cy="15" r="2"/><circle cx="19" cy="8" r="2"/>',
    "reports": '<path d="M5 3h10l4 4v14H5z"/><path d="M15 3v5h4M8 12h8M8 16h8"/>',
    "workbook": '<path d="M5 3h10l4 4v14H5z"/><path d="M15 3v5h4M8 12h8M8 16h8"/>',
    "table": '<path d="M4 5h16v14H4zM4 10h16M9 5v14M15 5v14"/>',
    "energy": '<path d="m13 3-8 11h6l-1 7 9-12h-6z"/>',
    "upload": '<path d="M12 15V4m-4 4 4-4 4 4M4 15v5h16v-5"/>',
    "download": '<path d="M12 4v11m-4-4 4 4 4-4M4 16v4h16v-4"/>',
}


def flow_illustration(stage: str) -> str:
    return _STAGE_VISUALS[stage]


def flow_connector() -> str:
    return (
        '<svg class="cl-flow-connector-svg" viewBox="0 0 17 8" preserveAspectRatio="none" aria-hidden="true">'
        '<path d="M0 4H17"/>'
        "</svg>"
    )


def line_icon(name: str, class_name: str = "cl-line-icon") -> str:
    paths = _ICONS[name]
    return (
        f'<svg class="{class_name}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths}</svg>'
    )
