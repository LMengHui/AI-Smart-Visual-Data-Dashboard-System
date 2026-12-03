from .. import numfmt

PALETTES = {
    "dark": [
        "#38bdf8",
        "#22d3ee",
        "#a3e635",
        "#fbbf24",
        "#fb7185",
        "#c084fc",
        "#34d399",
        "#f472b6",
    ],
    "light": [
        "#2563eb",
        "#0ea5e9",
        "#16a34a",
        "#f59e0b",
        "#db2777",
        "#7c3aed",
        "#0d9488",
        "#ea580c",
    ],
}

TEXT_COLOR = {"dark": "#cbd5e1", "light": "#334155"}
SUB_COLOR = {"dark": "#7c8ea3", "light": "#7a8798"}
SPLIT_COLOR = {"dark": "rgba(148,163,184,0.18)", "light": "rgba(148,163,184,0.28)"}
PANEL_COLOR = {"dark": "rgba(15,28,46,0.62)", "light": "#ffffff"}


def palette(theme):
    return PALETTES.get(theme or "dark", PALETTES["dark"])


def text_color(theme):
    return TEXT_COLOR.get(theme or "dark", TEXT_COLOR["dark"])


def sub_color(theme):
    return SUB_COLOR.get(theme or "dark", SUB_COLOR["dark"])


def split_color(theme):
    return SPLIT_COLOR.get(theme or "dark", SPLIT_COLOR["dark"])


def panel_color(theme):
    return PANEL_COLOR.get(theme or "dark", PANEL_COLOR["dark"])


def axis_style(theme):
    return {
        "axisLine": {"lineStyle": {"color": split_color(theme)}},
        "axisTick": {"show": False},
        "axisLabel": {"color": sub_color(theme), "fontSize": 11},
        "splitLine": {"lineStyle": {"color": split_color(theme), "type": "dashed"}},
    }


def grid(top=48, bottom=34, left=48, right=24, legend=True):
    return {
        "left": left,
        "right": right,
        "top": top if not legend else top + 12,
        "bottom": bottom,
        "containLabel": True,
    }


def legend_style(theme):
    return {
        "show": True,
        "top": 8,
        "right": 12,
        "itemWidth": 10,
        "itemHeight": 10,
        "textStyle": {"color": sub_color(theme), "fontSize": 11},
    }


def tooltip_style(theme):
    return {
        "trigger": "axis",
        "backgroundColor": "rgba(15,23,42,0.92)" if theme == "dark" else "rgba(255,255,255,0.96)",
        "borderColor": split_color(theme),
        "borderWidth": 1,
        "textStyle": {"color": "#e2e8f0" if theme == "dark" else "#1f2937", "fontSize": 12},
        "axisPointer": {"type": "line", "lineStyle": {"color": sub_color(theme)}},
    }


def value_label(decimals=2):
    return {"show": False, "decimals": decimals}


def formatted(value, decimals=2):
    return numfmt.thousands(numfmt.round_half_up(value or 0, decimals), decimals)


def compact(value):
    return numfmt.compact(value)


def unit_suffix(unit):
    return unit or ""


def title_option(title, theme, subtitle=""):
    return {
        "text": title,
        "left": 12,
        "top": 4,
        "textStyle": {"color": text_color(theme), "fontSize": 13, "fontWeight": 600},
        "subtext": subtitle,
        "subtextStyle": {"color": sub_color(theme), "fontSize": 11},
    }
