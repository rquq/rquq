#!/usr/bin/env python3
"""Generate clean, static, GitHub-native SVG cards for rquq's profile README.

Pure Python standard library only.
- --static-only: writes header-dark.svg and header-light.svg into --out-dir.
- --pulse-only:  writes pulse-dark.svg and pulse-light.svg into --out-dir.
- --fetch-github: fetches live GitHub GraphQL stats via GITHUB_TOKEN or `gh api`
  and exits non-zero without writing files on failure.
- --stats-file: reads a JSON snapshot and exits non-zero if missing.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
FONT_MONO = "ui-monospace, 'SFMono-Regular', Menlo, Consolas, 'Liberation Mono', monospace"

DEFAULT_STATS: dict[str, Any] = {
    "login": "rquq",
    "name": "Dương Đăng Quang",
    "total_contributions": 148,
    "public_repos": 7,
    "peak_day": 22,
    "peak_date": "2026-10-13",
    "monthly": [
        {"month": "2025-12", "count": 9},
        {"month": "2026-01", "count": 0},
        {"month": "2026-02", "count": 5},
        {"month": "2026-03", "count": 0},
        {"month": "2026-04", "count": 17},
        {"month": "2026-05", "count": 10},
        {"month": "2026-06", "count": 0},
        {"month": "2026-07", "count": 0},
        {"month": "2026-08", "count": 0},
        {"month": "2026-09", "count": 1},
        {"month": "2026-10", "count": 106},
        {"month": "2026-11", "count": 0},
        {"month": "2026-12", "count": 0},
    ],
    "languages": [
        {"name": "Python", "bytes": 880751, "pct": 89.2, "color": "#3572A5"},
        {"name": "Jupyter Notebook", "bytes": 95578, "pct": 9.7, "color": "#DA5B0B"},
        {"name": "HTML", "bytes": 6416, "pct": 0.6, "color": "#e34c26"},
        {"name": "Verilog", "bytes": 2253, "pct": 0.2, "color": "#b2b7f8"},
        {"name": "Makefile", "bytes": 1186, "pct": 0.1, "color": "#427819"},
        {"name": "Dockerfile", "bytes": 1028, "pct": 0.1, "color": "#384d54"},
        {"name": "Shell", "bytes": 106, "pct": 0.0, "color": "#89e051"},
    ],
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    name
    repositories(first: 100, privacy: PUBLIC, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        isArchived
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "surface": "#161b22",
        "border": "#30363d",
        "divider": "#21262d",
        "accent": "#58a6ff",
        "text_primary": "#e6edf3",
        "text_secondary": "#c9d1d9",
        "text_muted": "#8b949e",
        "bar_fill": "#39d353",
        "bar_zero": "#30363d",
        "dot_color": "#8b949e",
        "track": "#21262d",
        "other_lang": "#8b949e",
    },
    "light": {
        "surface": "#f6f8fa",
        "border": "#d0d7de",
        "divider": "#d8dee4",
        "accent": "#0969da",
        "text_primary": "#1f2328",
        "text_secondary": "#24292f",
        "text_muted": "#57606a",
        "bar_fill": "#2da44e",
        "bar_zero": "#d0d7de",
        "dot_color": "#57606a",
        "track": "#eaeef2",
        "other_lang": "#6e7781",
    },
}

MONTH_NAMES = {
    "01": "Jan", "02": "Feb", "03": "Mar", "04": "Apr",
    "05": "May", "06": "Jun", "07": "Jul", "08": "Aug",
    "09": "Sep", "10": "Oct", "11": "Nov", "12": "Dec",
}


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def parse_graphql_user(raw_user: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw_user, dict):
        raise TypeError("GraphQL user payload is missing or null")
    login = str(raw_user["login"])
    cal = raw_user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    monthly: dict[str, int] = defaultdict(int)
    peak_day = 0
    peak_date = ""
    for d in days:
        ym = str(d["date"])[:7]
        cnt = int(d["contributionCount"])
        monthly[ym] += cnt
        if cnt > peak_day:
            peak_day = cnt
            peak_date = str(d["date"])
    months_sorted = sorted(monthly.items())

    lang_bytes: dict[str, int] = defaultdict(int)
    lang_colors: dict[str, str] = {}
    original_repos = 0
    for repo in raw_user["repositories"]["nodes"]:
        if str(repo.get("name", "")).lower() == login.lower():
            continue
        original_repos += 1
        if repo.get("isArchived"):
            continue
        for edge in repo["languages"]["edges"]:
            name = str(edge["node"]["name"])
            color = str(edge["node"].get("color") or "#8b949e")
            lang_bytes[name] += int(edge["size"])
            lang_colors[name] = color

    total_bytes = sum(lang_bytes.values()) or 1
    languages = [
        {
            "name": k,
            "bytes": v,
            "pct": round(100.0 * v / total_bytes, 1),
            "color": lang_colors[k],
        }
        for k, v in sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)
    ]
    return {
        "login": login,
        "name": raw_user.get("name") or login,
        "total_contributions": int(cal["totalContributions"]),
        "public_repos": original_repos,
        "peak_day": peak_day,
        "peak_date": peak_date,
        "monthly": [{"month": m, "count": c} for m, c in months_sorted],
        "languages": languages,
    }


def fetch_github_stats(login: str) -> dict[str, Any]:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "rquq-profile-generator",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if "errors" in data:
            raise RuntimeError(f"GraphQL error: {data['errors']}")
        return parse_graphql_user(data["data"]["user"])

    proc = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={GRAPHQL_QUERY}", "-F", f"login={login}"],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    data = json.loads(proc.stdout)
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return parse_graphql_user(data["data"]["user"])


def svg_wrap(width: int, height: int, body: str, desc: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{esc(desc)}">\n'
        f"  <title>{esc(desc)}</title>\n"
        f"{body}\n</svg>\n"
    )


def build_header(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 840, 116
    body = f"""  <style>
    .sans {{ font-family: {FONT_SANS}; }}
    .mono {{ font-family: {FONT_MONO}; }}
  </style>
  <defs>
    <clipPath id="hdrClip">
      <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="10"/>
    </clipPath>
    <pattern id="subtleDots" width="16" height="16" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="{t['dot_color']}" opacity="0.16"/>
    </pattern>
  </defs>
  <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <g clip-path="url(#hdrClip)">
    <rect x="650" y="0" width="190" height="{h}" fill="url(#subtleDots)" opacity="0.48"/>
    <rect x="0.75" y="0.75" width="4.5" height="{h-1.5}" fill="{t['accent']}"/>
  </g>
  <text x="30" y="50" class="sans" font-size="28" font-weight="700" letter-spacing="-0.4" fill="{t['text_primary']}">Dương Đăng Quang</text>
  <text x="31" y="74" class="sans" font-size="14" font-weight="400" fill="{t['text_secondary']}">CS Honors · University of Information Technology — VNUHCM</text>
  <text x="31" y="95" class="mono" font-size="12" font-weight="500" fill="{t['text_muted']}">@rquq · Ho Chi Minh City</text>

  <text x="{w-28}" y="62" text-anchor="end" class="mono" font-size="12" font-weight="600" fill="{t['accent']}">NLP · CV · GANs · Algorithms</text>
"""
    return svg_wrap(w, h, body, "Dương Đăng Quang (@rquq) — CS Honors, UIT VNUHCM")


def build_pulse(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    w, h = 840, 174

    total_contrib = int(stats.get("total_contributions", 0))
    public_repos = int(stats.get("public_repos", 0))
    peak_day = int(stats.get("peak_day", 0))
    monthly = list(stats.get("monthly", [])) or [{"month": "2026-01", "count": 0}]
    n_months = len(monthly)
    mm_counts = Counter(str(m.get("month", ""))[-2:] for m in monthly)

    max_cnt = max([int(m["count"]) for m in monthly] + [1])
    chart_x, chart_y, chart_w, chart_h = 26, 78, 496, 62
    slot = chart_w / n_months
    bar_w = min(22.0, max(12.0, slot - 12.0))
    baseline_y = chart_y + chart_h

    bars_svg = [
        f'<line x1="{chart_x}" y1="{baseline_y}" x2="{chart_x + chart_w}" y2="{baseline_y}" stroke="{t["border"]}" stroke-width="1"/>'
    ]
    for i, m in enumerate(monthly):
        cnt = int(m["count"])
        cx = chart_x + i * slot + slot / 2
        bx = cx - bar_w / 2
        if cnt > 0:
            bh = max(4.0, (cnt / max_cnt) * (chart_h - 6))
            by = baseline_y - bh
            bars_svg.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2.5" fill="{t["bar_fill"]}"/>'
                f'<text x="{cx:.1f}" y="{by-4.5:.1f}" text-anchor="middle" class="mono" font-size="9" font-weight="600" fill="{t["text_secondary"]}">{cnt}</text>'
            )
        else:
            bars_svg.append(
                f'<rect x="{bx+4:.1f}" y="{baseline_y-2.5:.1f}" width="{max(4.0, bar_w-8):.1f}" height="2.5" rx="1" fill="{t["bar_zero"]}"/>'
            )
        ym = str(m.get("month", ""))
        mm = ym[-2:]
        m_name = MONTH_NAMES.get(mm, mm)
        if mm_counts[mm] > 1 and i == 0 and len(ym) >= 4:
            lbl = f"{m_name[0]}'{ym[2:4]}"
        else:
            lbl = m_name
        bars_svg.append(
            f'<text x="{cx:.1f}" y="{baseline_y+16:.1f}" text-anchor="middle" class="mono" font-size="9" font-weight="400" fill="{t["text_muted"]}">{lbl}</text>'
        )

    # Languages (GitHub Linguist colors, merge <1% into Other summing to 100.0%)
    languages = list(stats.get("languages", []))
    shown_langs = []
    other_pct = 0.0
    for item in languages:
        pct = float(item.get("pct", 0.0))
        if len(shown_langs) < 3 and pct >= 1.0:
            shown_langs.append(
                {"name": str(item["name"]), "pct": pct, "color": str(item.get("color") or t["accent"])}
            )
        else:
            other_pct += pct
    if other_pct >= 0.05:
        other_rounded = round(max(0.0, 100.0 - sum(x["pct"] for x in shown_langs)), 1)
        shown_langs.append({"name": "Other", "pct": other_rounded, "color": t["other_lang"]})
    if not shown_langs:
        shown_langs = [{"name": "Python", "pct": 100.0, "color": "#3572A5"}]

    lang_x, lang_y, lang_w, lang_h = 564, 62, 250, 10
    min_seg = 6.0
    widths = [max(min_seg, lang_w * (item["pct"] / 100.0)) if item["pct"] > 0 else 0.0 for item in shown_langs]
    excess = sum(widths) - lang_w
    if excess > 0:
        widest = max(range(len(widths)), key=lambda idx: widths[idx])
        widths[widest] = max(min_seg, widths[widest] - excess)

    segs_svg = []
    legend_svg = []
    cursor_x = float(lang_x)
    row_start = 94 if len(shown_langs) >= 4 else 98
    row_step = 19 if len(shown_langs) >= 4 else 23
    for i, item in enumerate(shown_langs):
        sw = widths[i]
        if sw > 0:
            segs_svg.append(
                f'<rect x="{cursor_x:.1f}" y="{lang_y}" width="{sw:.1f}" height="{lang_h}" fill="{item["color"]}"/>'
            )
            cursor_x += sw
        ly = row_start + i * row_step
        legend_svg.append(
            f'<circle cx="{lang_x+4.5}" cy="{ly-4}" r="4" fill="{item["color"]}"/>'
            f'<text x="{lang_x+15}" y="{ly}" class="sans" font-size="12" font-weight="500" fill="{t["text_secondary"]}">{esc(item["name"])}</text>'
            f'<text x="{lang_x+lang_w}" y="{ly}" text-anchor="end" class="mono" font-size="11.5" font-weight="500" fill="{t["text_muted"]}">{item["pct"]:.1f}%</text>'
        )

    body = f"""  <style>
    .sans {{ font-family: {FONT_SANS}; }}
    .mono {{ font-family: {FONT_MONO}; }}
  </style>
  <defs>
    <clipPath id="langClip">
      <rect x="{lang_x}" y="{lang_y}" width="{lang_w}" height="{lang_h}" rx="5"/>
    </clipPath>
  </defs>
  <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>

  <!-- Left: Rolling year activity -->
  <text x="26" y="30" class="mono" font-size="10.5" font-weight="600" letter-spacing="0.8" fill="{t['text_muted']}">CONTRIBUTIONS · PAST YEAR</text>
  <text x="26" y="54" class="sans" font-size="12.5" fill="{t['text_muted']}">
    <tspan font-weight="700" font-size="14" fill="{t['text_primary']}">{total_contrib}</tspan>
    <tspan dx="4">contributions</tspan>
    <tspan dx="12" fill="{t['text_muted']}" opacity="0.6">·</tspan>
    <tspan dx="12" font-weight="700" font-size="14" fill="{t['text_primary']}">{public_repos}</tspan>
    <tspan dx="4">original repos</tspan>
    <tspan dx="12" fill="{t['text_muted']}" opacity="0.6">·</tspan>
    <tspan dx="12" font-weight="700" font-size="14" fill="{t['text_primary']}">{peak_day}</tspan>
    <tspan dx="4">busiest day</tspan>
  </text>
  {"".join(bars_svg)}

  <!-- Subtle divider -->
  <line x1="542" y1="22" x2="542" y2="{h-22}" stroke="{t['divider']}" stroke-width="1"/>

  <!-- Right: Languages -->
  <text x="{lang_x}" y="30" class="mono" font-size="10.5" font-weight="600" letter-spacing="0.8" fill="{t['text_muted']}">LANGUAGES</text>
  <text x="{lang_x}" y="49" class="sans" font-size="11.5" fill="{t['text_muted']}">Original non-archived public repos</text>
  <rect x="{lang_x}" y="{lang_y}" width="{lang_w}" height="{lang_h}" rx="5" fill="{t['track']}"/>
  <g clip-path="url(#langClip)">
    {"".join(segs_svg)}
  </g>
  {"".join(legend_svg)}
"""
    return svg_wrap(w, h, body, f"GitHub activity: {total_contrib} contributions, {public_repos} original repos, busiest day {peak_day}")


def grid_to_rects(
    rows: list[str],
    palette: dict[str, str],
    ox: float,
    oy: float,
    px: float = 2.0,
) -> str:
    """Convert an ASCII pixel-art matrix into run-length merged crisp SVG rects."""
    out: list[str] = []
    for r, row in enumerate(rows):
        c = 0
        n = len(row)
        while c < n:
            ch = row[c]
            if ch == "." or ch not in palette:
                c += 1
                continue
            start = c
            while c < n and row[c] == ch:
                c += 1
            x = ox + start * px
            y = oy + r * px
            w = (c - start) * px
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{px:.1f}" fill="{palette[ch]}"/>')
    return "".join(out)


def build_astral_express(theme_name: str) -> str:
    t = THEMES[theme_name]
    is_dark = theme_name == "dark"
    w, h = 840, 62
    px = 2.0

    # HSR Astral Express color palette (art-deco navy, ivory, crimson, brass gold, cyan headlamp)
    pal = {
        "N": "#1b2540",  # midnight navy hull/roof
        "D": "#3a4563" if is_dark else "#111829",  # undercarriage/wheels visible on both cards
        "I": "#f2ead7",  # ivory-cream upper body
        "R": "#c83745",  # signature crimson stripe
        "G": "#e8b954" if is_dark else "#c89220",  # brass gold trim
        "H": "#f7d87c",  # bright gold highlight
        "W": "#ffe49e",  # warm lit window
        "L": "#fff6d6",  # window glint
        "C": "#4de8ff" if is_dark else "#0ea5e9",  # astral cyan headlamp/glow
        "S": "#6e7a94",  # steel linkage
    }

    # Parlor Car (26x12 cells -> 52x24 px) + 2-cell coupler + Locomotive (34x13 cells -> 68x26 px)
    # Bottom row sits at y=49; keep wheel bottom flush at rail top y=49
    parlor_car = [
        "..GGGGGGGGGGGGGGGGGGGGGG..",
        ".NNNNNNNNNNNNNNNNNNNNNNNN.",
        "GNNNNNNNNNNNNNNNNNNNNNNNNG",
        "NIIWLLWIIWLLWIIWLLWIIWLLIN",
        "NIIWWWWIIWWWWIIWWWWIIWWWIN",
        "NIIIIIIIIIIIIIIIIIIIIIIIIN",
        "GRRRRRRRRRRRRRRRRRRRRRRRRG",
        "GNNNNNNNNNNNNNNNNNNNNNNNNG",
        "GDDDDDDDDDDDDDDDDDDDDDDDDG",
        "..DGGGGD..........DGGGGD..",
        "..DGDGD............DGDGD..",
        "...DDD..............DDD...",
    ]
    loco = [
        "..............HHGG................",
        "....GGGGGGGGGGNNNNGG..............",
        "..GNNNNNNNNNNNNNNNNNNNG...........",
        ".GNNNNNNNGGNNNNNNNNNNNNNG.........",
        ".NIIWLLWGIINNNNNNNNNNNNNNNG.......",
        ".NIIWWWWGIINNNIIRRRIIIIINNNNG.....",
        ".NIIIIIIGIIINIIIIIIIIIIINNNNNGG...",
        "GRRRRRRRRRRRRRRRRRRRRRRRRRRNNNHC..",
        "GNNNNNNNNNNNNNNNNNNNNNNNNNNNNNHCC.",
        "GDDDDDDDDDDDDDDDDDDDDDDDDDDDDGNNNG",
        "..DGGGGD..DGGGGD..DGGGGD..GGDGDGG.",
        "..DGDGD...DGDGD...DGDGD....GGGG...",
        "...DDD.....DDD.....DDD............",
    ]
    # Center the 124px train strictly around x=420 and keep wheels flush on rail y=49
    train_ox = 358.0
    parlor_oy = 49.0 - len(parlor_car) * px
    loco_oy = 49.0 - len(loco) * px
    parlor_svg = grid_to_rects(parlor_car, pal, train_ox, parlor_oy, px)
    coupler_svg = f'<rect x="{train_ox + 52:.1f}" y="41" width="6" height="4" fill="{pal["G"]}"/>'
    loco_svg = grid_to_rects(loco, pal, train_ox + 56, loco_oy, px)

    # Trailing pixel stardust behind the parlor car (attached to moving train group)
    dust_data = [
        (train_ox - 10, 34, "#4de8ff" if is_dark else "#0284c7", 0.0),
        (train_ox - 20, 40, "#f4cb66" if is_dark else "#b45309", 0.4),
        (train_ox - 32, 30, "#4de8ff" if is_dark else "#0284c7", 0.8),
        (train_ox - 46, 38, "#f4cb66" if is_dark else "#b45309", 1.2),
        (train_ox - 16, 26, "#4de8ff" if is_dark else "#0284c7", 0.2),
    ]
    dust_svg = "".join(
        f'<rect class="pix-twinkle" style="animation-delay:{d:.1f}s" x="{x:.1f}" y="{y:.1f}" width="2" height="2" fill="{col}"/>'
        for x, y, col, d in dust_data
    )

    # Crisp 5x5 pixel HSR 4-point star emblem near each end of the rail
    star_grid = [
        "..H..",
        ".GGG.",
        "HGLGH",
        ".GGG.",
        "..H..",
    ]
    star_l = grid_to_rects(star_grid, pal, 24, 18, 2.0)
    star_r = grid_to_rects(star_grid, pal, w - 34, 18, 2.0)

    # Sparse static 2x2 pixel stars in the sky
    sky_stars = [
        (92, 16, t["text_muted"], 0.45),
        (178, 26, t["accent"], 0.55),
        (274, 14, pal["G"], 0.50),
        (418, 12, t["text_muted"], 0.40),
        (542, 20, t["accent"], 0.52),
        (660, 14, pal["G"], 0.48),
        (748, 24, t["text_muted"], 0.42),
    ]
    sky_svg = "".join(
        f'<rect x="{x}" y="{y}" width="2" height="2" fill="{col}" opacity="{op}"/>'
        for x, y, col, op in sky_stars
    )

    # Subtle rail ties repeating along the star-rail
    rail_col = "#3d4652" if is_dark else "#cbd5e1"
    rail_glow = "#4de8ff" if is_dark else "#0ea5e9"
    ties = "".join(
        f'<rect x="{x}" y="50" width="4" height="2" fill="{rail_col}" opacity="0.65"/>'
        for x in range(18, w - 18, 18)
    )

    cone_color = "#4de8ff" if is_dark else "#0284c7"
    cone_op = "0.24" if is_dark else "0.14"

    body = f"""  <style>
    @keyframes expressCruise {{
      0% {{ transform: translateX(-570px); }}
      100% {{ transform: translateX(570px); }}
    }}
    @keyframes railChug {{
      0%, 100% {{ transform: translateY(0px); }}
      50% {{ transform: translateY(-1px); }}
    }}
    @keyframes pixTwinkle {{
      0%, 100% {{ opacity: 0.92; }}
      50% {{ opacity: 0.25; }}
    }}
    .express-cruise {{ animation: expressCruise 21s linear -10.5s infinite; }}
    .rail-chug {{ animation: railChug 0.72s steps(1, end) infinite; }}
    .pix-twinkle {{ animation: pixTwinkle 1.6s steps(2, end) infinite; }}
    @media (prefers-reduced-motion: reduce) {{
      .express-cruise, .rail-chug, .pix-twinkle {{ animation: none !important; }}
    }}
  </style>
  <defs>
    <clipPath id="exClip">
      <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="10"/>
    </clipPath>
    <linearGradient id="headCone" gradientUnits="userSpaceOnUse" x1="{train_ox+122}" y1="36" x2="{train_ox+206}" y2="36">
      <stop offset="0%" stop-color="{cone_color}" stop-opacity="{cone_op}"/>
      <stop offset="100%" stop-color="{cone_color}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="railShimmer" gradientUnits="userSpaceOnUse" x1="12" y1="49" x2="{w-12}" y2="49">
      <stop offset="0%" stop-color="{rail_glow}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{rail_glow}" stop-opacity="{0.42 if is_dark else 0.34}"/>
      <stop offset="100%" stop-color="{rail_glow}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <g clip-path="url(#exClip)" shape-rendering="crispEdges">
    {sky_svg}
    {star_l}
    {star_r}
    <!-- Star-rail track -->
    <rect x="12" y="49" width="{w-24}" height="1" fill="{rail_col}"/>
    <rect x="12" y="50" width="{w-24}" height="1" fill="url(#railShimmer)"/>
    {ties}
    <!-- Moving Astral Express pixel train (native x centered for reduced-motion) -->
    <g class="express-cruise">
      <g class="rail-chug">
        <polygon points="{train_ox+122},38 {train_ox+206},26 {train_ox+206},49 {train_ox+122},42" fill="url(#headCone)" shape-rendering="auto"/>
        <rect x="{train_ox-2:.1f}" y="48" width="128" height="2" fill="{rail_glow}" opacity="{0.28 if is_dark else 0.22}"/>
        {dust_svg}
        {parlor_svg}
        {coupler_svg}
        {loco_svg}
      </g>
    </g>
  </g>
"""
    return svg_wrap(w, h, body, "Pixel-art Astral Express gliding along a star-rail track")


def generate_all(
    stats: dict[str, Any],
    out_dir: Path,
    *,
    pulse_only: bool = False,
    static_only: bool = False,
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for theme in ("dark", "light"):
        files: dict[str, str] = {}
        if not static_only:
            files[f"pulse-{theme}.svg"] = build_pulse(theme, stats)
        if not pulse_only:
            files[f"header-{theme}.svg"] = build_header(theme)
            files[f"astral-express-{theme}.svg"] = build_astral_express(theme)
        for fname, content in files.items():
            dest = out_dir / fname
            dest.write_text(content, encoding="utf-8")
            written.append(dest)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate clean GitHub profile SVGs for rquq.")
    parser.add_argument("--login", default="rquq", help="GitHub username")
    parser.add_argument("--fetch-github", action="store_true", help="Fetch live stats from GitHub GraphQL API")
    parser.add_argument("--stats-file", type=Path, help="Read stats JSON from file (fails if missing)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pulse-only", action="store_true", help="Only regenerate dynamic pulse-*.svg files")
    mode.add_argument("--static-only", action="store_true", help="Only regenerate static header-*.svg files")
    parser.add_argument("--out-dir", type=Path, default=ASSETS_DIR, help="Output directory")
    args = parser.parse_args()

    stats = DEFAULT_STATS
    if args.fetch_github:
        try:
            stats = fetch_github_stats(args.login)
            print(
                f"Fetched live stats for {args.login}: "
                f"{stats['total_contributions']} contributions, "
                f"{stats['public_repos']} original repos, "
                f"{len(stats['monthly'])} monthly buckets"
            )
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            json.JSONDecodeError,
            KeyError,
            TypeError,
            RuntimeError,
            subprocess.CalledProcessError,
        ) as exc:
            print(f"ERROR: could not fetch live GitHub stats: {exc}", file=sys.stderr)
            sys.exit(1)
    elif args.stats_file is not None:
        if not args.stats_file.exists():
            print(f"ERROR: stats file not found: {args.stats_file}", file=sys.stderr)
            sys.exit(1)
        stats = json.loads(args.stats_file.read_text(encoding="utf-8"))

    written = generate_all(stats, args.out_dir, pulse_only=args.pulse_only, static_only=args.static_only)
    print(f"Generated {len(written)} SVG files in {args.out_dir}")


if __name__ == "__main__":
    main()
