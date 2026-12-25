#!/usr/bin/env python3
"""Generate dual-theme holographic prism SVG assets for rquq's GitHub profile.

Pure Python standard library only.
- --static-only: writes all static SVGs into --out-dir (main branch assets/).
- --pulse-only:  writes the 4 dynamic pulse SVGs into --out-dir (pulse-data branch).
- --fetch-github: fetches live GitHub GraphQL stats via GITHUB_TOKEN or `gh api`
  and exits non-zero without writing files on failure.
- --stats-file: reads a JSON snapshot and exits non-zero if the file is missing.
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

FONT_SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif"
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
        "card_bg_0": "#070b18",
        "card_bg_1": "#0d1329",
        "card_bg_2": "#181036",
        "pill_bg": "#111a36",
        "pill_bg_opacity": "0.84",
        "text_primary": "#f8fbff",
        "text_secondary": "#d2dcf7",
        "text_muted": "#9aa9ce",
        "grid_line": "#7dd3fc",
        "grid_opacity": "0.08",
        "cyan": "#00f5ff",
        "blue": "#3b82f6",
        "violet": "#a855f7",
        "magenta": "#ff2e93",
        "coral": "#ff6b4a",
        "gold": "#ffd166",
        "mint": "#2ef2a5",
        "txt_cyan": "#4ff9ff",
        "txt_blue": "#74aeff",
        "txt_violet": "#c896ff",
        "txt_magenta": "#ff85c8",
        "txt_coral": "#ff8f73",
        "txt_gold": "#ffd97d",
        "txt_mint": "#52f7b8",
        "sparkle_core": "#ffffff",
        "aurora_op": "0.38",
        "aurora_op_strong": "0.50",
        "sheen_op": "0.18",
        "spec_op": "0.48",
        "track_bg": "#1d2847",
        "gem_zero": "#475a8a",
        "beam_color": "#ffffff",
        "wave_op_1": "0.62",
        "wave_op_2": "0.44",
        "wave_op_3": "0.34",
        "footer_text": "#ffffff",
    },
    "light": {
        "card_bg_0": "#f8fbff",
        "card_bg_1": "#f0f5ff",
        "card_bg_2": "#fdf2ff",
        "pill_bg": "#ffffff",
        "pill_bg_opacity": "0.92",
        "text_primary": "#0f172a",
        "text_secondary": "#1e293b",
        "text_muted": "#475569",
        "grid_line": "#6366f1",
        "grid_opacity": "0.09",
        "cyan": "#06b6d4",
        "blue": "#2563eb",
        "violet": "#8b5cf6",
        "magenta": "#ec4899",
        "coral": "#f97316",
        "gold": "#f59e0b",
        "mint": "#10b981",
        "txt_cyan": "#075985",
        "txt_blue": "#1d4ed8",
        "txt_violet": "#5b21b6",
        "txt_magenta": "#9d174d",
        "txt_coral": "#9a3412",
        "txt_gold": "#92400e",
        "txt_mint": "#065f46",
        "sparkle_core": "#6d28d9",
        "aurora_op": "0.26",
        "aurora_op_strong": "0.38",
        "sheen_op": "0.34",
        "spec_op": "0.86",
        "track_bg": "#e2e8f8",
        "gem_zero": "#94a3b8",
        "beam_color": "#7c3aed",
        "wave_op_1": "0.52",
        "wave_op_2": "0.38",
        "wave_op_3": "0.30",
        "footer_text": "#0f172a",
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
            color = str(edge["node"].get("color") or "#00f5ff")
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


def star_path(cx: float, cy: float, r_outer: float, r_inner: float | None = None) -> str:
    ri = r_inner if r_inner is not None else r_outer * 0.23
    return (
        f"M {cx:.1f} {cy - r_outer:.1f} "
        f"Q {cx + ri * 0.35:.1f} {cy - ri * 0.35:.1f} {cx + r_outer:.1f} {cy:.1f} "
        f"Q {cx + ri * 0.35:.1f} {cy + ri * 0.35:.1f} {cx:.1f} {cy + r_outer:.1f} "
        f"Q {cx - ri * 0.35:.1f} {cy + ri * 0.35:.1f} {cx - r_outer:.1f} {cy:.1f} "
        f"Q {cx - ri * 0.35:.1f} {cy - ri * 0.35:.1f} {cx:.1f} {cy - r_outer:.1f} Z"
    )


def faded_top_highlight(grad_id: str, x1: float, x2: float, y: float, opacity: str) -> tuple[str, str]:
    grad = (
        f'<linearGradient id="{grad_id}" gradientUnits="userSpaceOnUse" x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}">'
        f'<stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>'
        f'<stop offset="50%" stop-color="#ffffff" stop-opacity="{opacity}"/>'
        f'<stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>'
        f'</linearGradient>'
    )
    rect = f'<rect x="{x1:.1f}" y="{y:.1f}" width="{x2-x1:.1f}" height="1.6" rx="0.8" fill="url(#{grad_id})"/>'
    return grad, rect


def base_style(extra: str = "") -> str:
    return f"""<style>
    .sans {{ font-family: {FONT_SANS}; }}
    .mono {{ font-family: {FONT_MONO}; }}
    @keyframes driftA {{
      0%, 100% {{ transform: translate(0px, 0px) scale(1); }}
      50% {{ transform: translate(22px, -14px) scale(1.06); }}
    }}
    @keyframes driftB {{
      0%, 100% {{ transform: translate(0px, 0px) scale(1); }}
      50% {{ transform: translate(-20px, 14px) scale(1.05); }}
    }}
    @keyframes twinkle {{
      0%, 100% {{ opacity: 0.96; transform: scale(1) rotate(0deg); }}
      50% {{ opacity: 0.45; transform: scale(0.76) rotate(10deg); }}
    }}
    @keyframes floatCrystal {{
      0%, 100% {{ transform: translateY(0px); }}
      50% {{ transform: translateY(-5px); }}
    }}
    @keyframes facetFlash {{
      0%, 100% {{ opacity: 0.14; }}
      50% {{ opacity: 0.56; }}
    }}
    @keyframes orbitGlow {{
      0% {{ stroke-dashoffset: 0; }}
      100% {{ stroke-dashoffset: -1200; }}
    }}
    @keyframes orbitHead {{
      0% {{ stroke-dashoffset: -78; }}
      100% {{ stroke-dashoffset: -1278; }}
    }}
    @keyframes orbitTail {{
      0% {{ stroke-dashoffset: 0; }}
      100% {{ stroke-dashoffset: -1200; }}
    }}
    @keyframes sheenSweep {{
      0% {{ transform: translateX(-280px) skewX(-22deg); opacity: 0; }}
      12% {{ opacity: 1; }}
      48% {{ opacity: 1; }}
      60%, 100% {{ transform: translateX(1080px) skewX(-22deg); opacity: 0; }}
    }}
    @keyframes waveShift {{
      0%, 100% {{ transform: translateX(0px); }}
      50% {{ transform: translateX(-24px); }}
    }}
    .drift-a {{ animation: driftA 12s ease-in-out infinite; }}
    .drift-b {{ animation: driftB 14s ease-in-out infinite; }}
    .twinkle {{ animation: twinkle 3.6s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }}
    .float-crystal {{ animation: floatCrystal 5.8s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }}
    .facet-flash {{ animation: facetFlash 3.8s ease-in-out infinite; }}
    .orbit-beam {{ animation: orbitGlow 9s linear infinite; }}
    .orbit-head {{ animation: orbitHead 9s linear infinite; }}
    .orbit-tail {{ animation: orbitTail 9s linear infinite; }}
    .sheen {{ opacity: 0; animation: sheenSweep 7.2s ease-in-out infinite; }}
    .wave-anim {{ animation: waveShift 10s ease-in-out infinite; }}
    @media (prefers-reduced-motion: reduce) {{
      .drift-a, .drift-b, .twinkle, .float-crystal, .facet-flash, .orbit-beam, .orbit-head, .orbit-tail, .sheen, .wave-anim {{
        animation: none !important;
      }}
      .sheen {{ opacity: 0 !important; }}
    }}
    {extra}
  </style>"""


def svg_wrap(width: int, height: int, body: str, desc: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{esc(desc)}">\n'
        f"  <title>{esc(desc)}</title>\n"
        f"{body}\n</svg>\n"
    )


def build_hero(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 900, 286
    is_dark = theme_name == "dark"

    # Brilliant-cut 14-facet prism diamond (table y=52, girdle y=100, culet y=244, center x=722)
    facets = [
        ("636,100 676,52 693,100", "mint", "cyan", 0.30, None),
        ("676,52 722,52 693,100", "cyan", "blue", 0.44, 0.0),
        ("722,52 693,100 751,100", "blue", "violet", 0.14, None),
        ("722,52 768,52 751,100", "violet", "magenta", 0.24, 1.3),
        ("768,52 808,100 751,100", "magenta", "coral", 0.18, None),
        ("636,100 693,100 700,148", "cyan", "blue", 0.26, 2.1),
        ("636,100 700,148 722,244", "mint", "cyan", 0.10, None),
        ("693,100 751,100 722,162", "blue", "violet", 0.34, 0.7),
        ("693,100 722,162 700,148", "cyan", "violet", 0.18, None),
        ("751,100 722,162 744,148", "violet", "magenta", 0.16, None),
        ("700,148 722,162 722,244", "blue", "violet", 0.10, None),
        ("744,148 722,162 722,244", "magenta", "violet", 0.20, 2.8),
        ("751,100 808,100 744,148", "magenta", "coral", 0.22, None),
        ("808,100 744,148 722,244", "gold", "magenta", 0.14, 1.9),
    ]
    gem_defs = []
    gem_polys = []
    gem_hi = []
    for i, (pts, k1, k2, hi_op, flash_delay) in enumerate(facets):
        gem_defs.append(
            f'<linearGradient id="gf{i}" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="{t[k1]}"/>'
            f'<stop offset="100%" stop-color="{t[k2]}"/>'
            f'</linearGradient>'
        )
        gem_polys.append(
            f'<polygon points="{pts}" fill="url(#gf{i})" stroke="#ffffff" stroke-opacity="{0.62 if is_dark else 0.78}" stroke-width="0.9" stroke-linejoin="round"/>'
        )
        if flash_delay is not None:
            gem_hi.append(
                f'<polygon class="facet-flash" style="animation-delay:{flash_delay:.1f}s" points="{pts}" fill="#ffffff" opacity="0.22"/>'
            )
        else:
            gem_hi.append(
                f'<polygon points="{pts}" fill="#ffffff" opacity="{hi_op * (0.85 if is_dark else 0.95):.2f}"/>'
            )

    fan_cols = ["magenta", "coral", "gold", "mint", "cyan", "violet"]
    fan_ys = [84, 110, 136, 162, 188, 214, 240]
    fan_svg = []
    for i, ck in enumerate(fan_cols):
        gem_defs.append(
            f'<linearGradient id="fn{i}" gradientUnits="userSpaceOnUse" x1="766" y1="150" x2="898" y2="150">'
            f'<stop offset="0%" stop-color="{t[ck]}" stop-opacity="{0.72 if is_dark else 0.56}"/>'
            f'<stop offset="100%" stop-color="{t[ck]}" stop-opacity="{0.14 if is_dark else 0.16}"/>'
            f'</linearGradient>'
        )
        fan_svg.append(
            f'<polygon points="766,150 898,{fan_ys[i]} 898,{fan_ys[i+1]}" fill="url(#fn{i})"/>'
        )

    anim_sparkles = [
        (318, 54, 6.8, t["cyan"] if is_dark else t["txt_cyan"], 0.0),
        (534, 46, 7.2, t["gold"] if is_dark else t["txt_gold"], 1.1),
        (856, 46, 8.2, t["sparkle_core"] if is_dark else t["txt_magenta"], 0.5),
        (838, 232, 7.0, t["mint"] if is_dark else t["txt_mint"], 1.9),
    ]
    static_sparkles = [
        (468, 238, 5.0, t["magenta"]),
        (572, 224, 5.5, t["cyan"]),
        (606, 86, 4.6, t["gold"]),
        (66, 250, 4.5, t["violet"]),
    ]
    sparkles_svg = []
    for cx, cy, r, col, delay in anim_sparkles:
        sparkles_svg.append(
            f'<g class="twinkle" style="animation-delay:{delay:.2f}s">'
            f'<path d="{star_path(cx, cy, r)}" fill="{col}" filter="url(#glowSoft)"/>'
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(1.1, r*0.18):.1f}" fill="#ffffff" opacity="0.95"/>'
            f'</g>'
        )
    for cx, cy, r, col in static_sparkles:
        sparkles_svg.append(
            f'<path d="{star_path(cx, cy, r)}" fill="{col}" opacity="{0.82 if is_dark else 0.72}"/>'
        )

    starfield_dots = [
        (110, 32, 1.3), (242, 24, 1.4), (392, 68, 1.3), (492, 92, 1.4),
        (556, 178, 1.4), (620, 226, 1.2), (812, 82, 1.5), (874, 128, 1.2),
        (778, 258, 1.3), (656, 260, 1.2), (288, 258, 1.3), (188, 250, 1.1),
        (456, 206, 1.2), (34, 152, 1.3), (872, 198, 1.4),
    ]
    dot_cols = [t["cyan"], t["magenta"], t["gold"], t["mint"]]
    dots_svg = "".join(
        f'<circle cx="{x}" cy="{y}" r="{r}" fill="{dot_cols[i % len(dot_cols)]}" opacity="{0.68 if is_dark else 0.52}"/>'
        for i, (x, y, r) in enumerate(starfield_dots)
    )

    hi_grad, hi_rect = faded_top_highlight("heroTopHi", 42, 858, 3.5, t["spec_op"])
    # Unified userSpaceOnUse gradient shared by BOTH back and front ring arcs
    ring_back = '<path d="M 616 152 A 106 31 0 0 1 828 152" fill="none" stroke="url(#ringGrad)" stroke-width="2.3" transform="rotate(-14 722 152)" opacity="0.80"/>'
    ring_front = '<path d="M 616 152 A 106 31 0 0 0 828 152" fill="none" stroke="url(#ringGrad)" stroke-width="2.4" transform="rotate(-14 722 152)" opacity="0.96"/>'

    ray_color = "#ffffff" if is_dark else "#7c3aed"
    glint_halo = t["cyan"] if is_dark else "#ec4899"

    body = f"""  {base_style()}
  <defs>
    <clipPath id="heroClip">
      <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="26"/>
    </clipPath>
    <linearGradient id="heroBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['card_bg_0']}"/>
      <stop offset="52%" stop-color="{t['card_bg_1']}"/>
      <stop offset="100%" stop-color="{t['card_bg_2']}"/>
    </linearGradient>
    <linearGradient id="prismBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="25%" stop-color="{t['blue']}"/>
      <stop offset="50%" stop-color="{t['violet']}"/>
      <stop offset="75%" stop-color="{t['magenta']}"/>
      <stop offset="100%" stop-color="{t['gold']}"/>
    </linearGradient>
    <linearGradient id="ringGrad" gradientUnits="userSpaceOnUse" x1="616" y1="152" x2="828" y2="152">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="35%" stop-color="{t['blue']}"/>
      <stop offset="68%" stop-color="{t['violet']}"/>
      <stop offset="100%" stop-color="{t['magenta']}"/>
    </linearGradient>
    <linearGradient id="beamGrad" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="900" y2="286">
      <stop offset="0%" stop-color="{t['beam_color']}" stop-opacity="0.95"/>
      <stop offset="45%" stop-color="{t['cyan']}" stop-opacity="1"/>
      <stop offset="100%" stop-color="{t['magenta']}" stop-opacity="0.95"/>
    </linearGradient>
    <linearGradient id="nameGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{'#67e8f9' if is_dark else '#0284c7'}"/>
      <stop offset="30%" stop-color="{'#ffffff' if is_dark else '#4f46e5'}"/>
      <stop offset="58%" stop-color="{'#d8b4fe' if is_dark else '#9333ea'}"/>
      <stop offset="82%" stop-color="{'#ff7ac6' if is_dark else '#db2777'}"/>
      <stop offset="100%" stop-color="{'#ffd166' if is_dark else '#ea580c'}"/>
    </linearGradient>
    <linearGradient id="rayGrad" gradientUnits="userSpaceOnUse" x1="234" y1="143" x2="684" y2="143">
      <stop offset="0%" stop-color="{t['magenta']}" stop-opacity="0.92"/>
      <stop offset="22%" stop-color="{ray_color}" stop-opacity="{0.28 if is_dark else 0.34}"/>
      <stop offset="78%" stop-color="{ray_color}" stop-opacity="{0.76 if is_dark else 0.62}"/>
      <stop offset="100%" stop-color="{ray_color}" stop-opacity="0.98"/>
    </linearGradient>
    <linearGradient id="sheenGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#ffffff" stop-opacity="{t['sheen_op']}"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="aurA" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="{t['aurora_op_strong']}"/>
      <stop offset="100%" stop-color="{t['cyan']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="aurMid" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['blue']}" stop-opacity="{0.30 if is_dark else 0.20}"/>
      <stop offset="100%" stop-color="{t['blue']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="aurB" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['violet']}" stop-opacity="{t['aurora_op_strong']}"/>
      <stop offset="100%" stop-color="{t['violet']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="aurC" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['magenta']}" stop-opacity="{t['aurora_op']}"/>
      <stop offset="100%" stop-color="{t['magenta']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="aurD" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['mint']}" stop-opacity="{t['aurora_op']}"/>
      <stop offset="100%" stop-color="{t['mint']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="aurE" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['gold']}" stop-opacity="{0.28 if is_dark else 0.22}"/>
      <stop offset="100%" stop-color="{t['gold']}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="pillRainbow" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="50%" stop-color="{t['violet']}"/>
      <stop offset="100%" stop-color="{t['magenta']}"/>
    </linearGradient>
    <linearGradient id="pillMint" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['mint']}"/>
      <stop offset="100%" stop-color="{t['cyan']}"/>
    </linearGradient>
    <linearGradient id="pillGold" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['gold']}"/>
      <stop offset="100%" stop-color="{t['coral']}"/>
    </linearGradient>
    <filter id="glowSoft" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="2.8" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <filter id="glowCrystal" x="-35%" y="-35%" width="170%" height="170%">
      <feGaussianBlur stdDeviation="7.5" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <pattern id="dotGrid" width="26" height="26" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="{t['grid_line']}" opacity="{t['grid_opacity']}"/>
    </pattern>
    {hi_grad}
    {"".join(gem_defs)}
  </defs>

  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="26" fill="url(#heroBg)"/>

  <g clip-path="url(#heroClip)">
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#dotGrid)"/>

    <!-- Drifting aurora mesh (added aurMid bloom at top-center to fill dark patch) -->
    <g class="drift-a">
      <ellipse cx="160" cy="58" rx="290" ry="175" fill="url(#aurA)"/>
      <ellipse cx="470" cy="46" rx="225" ry="125" fill="url(#aurMid)"/>
      <ellipse cx="725" cy="96" rx="270" ry="190" fill="url(#aurB)"/>
    </g>
    <g class="drift-b">
      <ellipse cx="520" cy="250" rx="280" ry="165" fill="url(#aurC)"/>
      <ellipse cx="180" cy="260" rx="220" ry="130" fill="url(#aurD)"/>
      <ellipse cx="810" cy="230" rx="200" ry="130" fill="url(#aurE)"/>
    </g>

    <path d="M -20 232 C 190 128, 420 264, 678 126 C 788 70, 860 88, 920 34" fill="none" stroke="url(#prismBorder)" stroke-width="2" opacity="{0.26 if is_dark else 0.24}"/>

    {dots_svg}

    <!-- STATIC light path: refracted fan, floor shadow, and horizontal beam NEVER float! -->
    {"".join(fan_svg)}
    <ellipse cx="722" cy="257" rx="64" ry="6.5" fill="url(#aurB)" opacity="0.9"/>
    <circle cx="722" cy="142" r="96" fill="url(#aurA)" opacity="0.54"/>
    <!-- Beam extends behind left girdle (to x=686) so float never exposes its end -->
    <rect x="234" y="142" width="452" height="2.4" rx="1.2" fill="url(#rayGrad)"/>

    <rect class="sheen" x="0" y="-40" width="160" height="{h+80}" fill="url(#sheenGrad)"/>

    <!-- ONLY the diamond, 3D orbital ring, and crown glint gently float -->
    <g class="float-crystal">
      {ring_back}
      <g filter="url(#glowCrystal)">
        {"".join(gem_polys)}
      </g>
      {"".join(gem_hi)}
      {ring_front}
      <path d="{star_path(676, 52, 16, 3.2)}" fill="{glint_halo}" opacity="0.85" filter="url(#glowSoft)"/>
      <path d="{star_path(676, 52, 12.5, 2.5)}" fill="#ffffff"/>
    </g>

    {"".join(sparkles_svg)}
    {hi_rect}

    <!-- Kicker pill (tightened width=244 to match text padding cleanly) -->
    <rect x="44" y="40" width="244" height="28" rx="14" fill="{t['pill_bg']}" fill-opacity="{t['pill_bg_opacity']}" stroke="url(#pillRainbow)" stroke-width="1.4"/>
    <circle cx="62" cy="54" r="4" fill="{t['mint']}"/>
    <text x="74" y="58.5" class="mono" font-size="11" font-weight="700" letter-spacing="0.9" fill="{t['text_secondary']}">UIT — VNUHCM · HO CHI MINH</text>

    <text x="44" y="128" class="sans" font-size="47" font-weight="800" letter-spacing="-0.6" fill="url(#nameGrad)">Dương Đăng Quang</text>
    <rect x="44" y="141" width="188" height="4.2" rx="2.1" fill="url(#prismBorder)"/>
    <circle cx="242" cy="143.1" r="3.4" fill="{t['gold']}"/>

    <text x="44" y="177" class="sans" font-size="16" font-weight="600" fill="{t['text_secondary']}">
      <tspan fill="{t['txt_cyan']}" font-weight="700">@rquq</tspan>
      <tspan fill="{t['text_muted']}" dx="7">·</tspan>
      <tspan dx="7">CS Honors · AI &amp; Competitive Programming</tspan>
    </text>

    <g transform="translate(44, 206)">
      <rect x="0" y="0" width="122" height="32" rx="16" fill="{t['pill_bg']}" fill-opacity="{t['pill_bg_opacity']}" stroke="url(#pillRainbow)" stroke-width="1.4"/>
      <circle cx="17" cy="16" r="3.6" fill="{t['cyan']}"/>
      <text x="28" y="20.5" class="sans" font-size="12.5" font-weight="700" fill="{t['text_primary']}">NLP &amp; LLMs</text>

      <rect x="134" y="0" width="126" height="32" rx="16" fill="{t['pill_bg']}" fill-opacity="{t['pill_bg_opacity']}" stroke="url(#pillMint)" stroke-width="1.4"/>
      <circle cx="151" cy="16" r="3.6" fill="{t['mint']}"/>
      <text x="162" y="20.5" class="sans" font-size="12.5" font-weight="700" fill="{t['text_primary']}">Algorithms</text>

      <rect x="272" y="0" width="112" height="32" rx="16" fill="{t['pill_bg']}" fill-opacity="{t['pill_bg_opacity']}" stroke="url(#pillGold)" stroke-width="1.4"/>
      <circle cx="289" cy="16" r="3.6" fill="{t['coral']}"/>
      <text x="300" y="20.5" class="sans" font-size="12.5" font-weight="700" fill="{t['text_primary']}">PyTorch</text>
    </g>
  </g>

  <!-- Crisp border + sleek tapered comet beams (long soft tail behind short bright head) -->
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="26" fill="none" stroke="url(#prismBorder)" stroke-width="2.1" opacity="{0.84 if is_dark else 0.80}"/>
  <rect class="orbit-tail" pathLength="1200" x="2" y="2" width="{w-4}" height="{h-4}" rx="26" fill="none" stroke="url(#beamGrad)" stroke-width="2.2" stroke-dasharray="150 450" stroke-linecap="round" opacity="{0.34 if is_dark else 0.30}"/>
  <rect class="orbit-head" pathLength="1200" x="2" y="2" width="{w-4}" height="{h-4}" rx="26" fill="none" stroke="url(#beamGrad)" stroke-width="2.9" stroke-dasharray="72 528" stroke-linecap="round" opacity="{0.96 if is_dark else 0.90}"/>
"""
    return svg_wrap(w, h, body, "Dương Đăng Quang (@rquq) — UIT VNUHCM Computer Science Honors")


def build_divider(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 900, 28
    is_dark = theme_name == "dark"
    comet = "#ffffff" if is_dark else "#7c3aed"
    body = f"""  {base_style()}
  <defs>
    <linearGradient id="divLine" gradientUnits="userSpaceOnUse" x1="8" y1="14" x2="892" y2="14">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="0"/>
      <stop offset="18%" stop-color="{t['cyan']}" stop-opacity="0.95"/>
      <stop offset="38%" stop-color="{t['blue']}" stop-opacity="1"/>
      <stop offset="52%" stop-color="{t['violet']}" stop-opacity="1"/>
      <stop offset="68%" stop-color="{t['magenta']}" stop-opacity="1"/>
      <stop offset="84%" stop-color="{t['gold']}" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="{t['mint']}" stop-opacity="0"/>
    </linearGradient>
    <filter id="divGlow" filterUnits="userSpaceOnUse" x="0" y="0" width="900" height="28">
      <feGaussianBlur stdDeviation="2.6" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <rect x="8" y="12.6" width="884" height="2.8" rx="1.4" fill="url(#divLine)" filter="url(#divGlow)"/>
  <path class="orbit-beam" pathLength="1200" d="M 40 14 L 860 14" fill="none" stroke="{comet}" stroke-width="2.2" stroke-dasharray="100 1100" stroke-linecap="round" opacity="{0.92 if is_dark else 0.78}"/>
  <path class="twinkle" d="{star_path(450, 14, 10.5, 2.6)}" fill="url(#divLine)" filter="url(#divGlow)"/>
  <circle cx="450" cy="14" r="2.2" fill="{'#ffffff' if is_dark else '#fef3c7'}"/>
  <path d="{star_path(252, 14, 4.8, 1.3)}" fill="{t['cyan']}" opacity="0.9"/>
  <path d="{star_path(648, 14, 4.8, 1.3)}" fill="{t['gold']}" opacity="0.9"/>
"""
    return svg_wrap(w, h, body, "Prismatic divider")


def build_bento_card(
    theme_name: str,
    *,
    kicker: str,
    title: str,
    sub: str,
    pill: str,
    icon_kind: str,
    c1_key: str,
    c2_key: str,
    txt_key: str,
    tile_c1: str,
    tile_c2: str,
) -> str:
    t = THEMES[theme_name]
    w, h = 274, 178
    is_dark = theme_name == "dark"
    c1, c2, tc = t[c1_key], t[c2_key], t[txt_key]
    hi_grad, hi_rect = faded_top_highlight("bcTopHi", 26, w - 26, 3.5, t["spec_op"])

    def icon_svg(kind: str, cx: float, cy: float) -> str:
        if kind == "trophy":
            return (
                f'<path d="M{cx-8} {cy-7} H{cx+8} V{cy-1} A8 8 0 0 1 {cx-8} {cy-1} Z" fill="none" stroke="#ffffff" stroke-width="2" stroke-linejoin="round"/>'
                f'<path d="M{cx-8} {cy-5} H{cx-12} A3 3 0 0 0 {cx-12} {cy+1} H{cx-7}" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>'
                f'<path d="M{cx+8} {cy-5} H{cx+12} A3 3 0 0 1 {cx+12} {cy+1} H{cx+7}" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>'
                f'<line x1="{cx}" y1="{cy+7}" x2="{cx}" y2="{cy+11}" stroke="#ffffff" stroke-width="2"/>'
                f'<line x1="{cx-5}" y1="{cy+11}" x2="{cx+5}" y2="{cy+11}" stroke="#ffffff" stroke-width="2" stroke-linecap="round"/>'
            )
        if kind == "medal":
            return (
                f'<path d="M{cx-6} {cy-10} L{cx-2} {cy-2} M{cx+6} {cy-10} L{cx+2} {cy-2}" stroke="#ffffff" stroke-width="2" stroke-linecap="round"/>'
                f'<circle cx="{cx}" cy="{cy+4}" r="7.5" fill="none" stroke="#ffffff" stroke-width="2"/>'
                f'<path d="{star_path(cx, cy+4, 4.2, 1.5)}" fill="#ffffff"/>'
            )
        return (
            f'<polygon points="{cx},{cy-8} {cx+12},{cy-2} {cx},{cy+4} {cx-12},{cy-2}" fill="none" stroke="#ffffff" stroke-width="2" stroke-linejoin="round"/>'
            f'<path d="M{cx-7} {cy+1.5} V{cy+7.5} C{cx-3} {cy+11}, {cx+3} {cy+11}, {cx+7} {cy+7.5} V{cy+1.5}" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>'
            f'<line x1="{cx+12}" y1="{cy-2}" x2="{cx+12}" y2="{cy+7}" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>'
        )

    body = f"""  {base_style()}
  <defs>
    <clipPath id="bcClip"><rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22"/></clipPath>
    <linearGradient id="bcBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{c1}"/>
      <stop offset="100%" stop-color="{c2}"/>
    </linearGradient>
    <radialGradient id="bcAur" cx="14%" cy="14%" r="90%">
      <stop offset="0%" stop-color="{c1}" stop-opacity="{0.44 if is_dark else 0.28}"/>
      <stop offset="55%" stop-color="{c2}" stop-opacity="{0.22 if is_dark else 0.16}"/>
      <stop offset="100%" stop-color="{t['card_bg_1']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="bcAur2" cx="92%" cy="92%" r="65%">
      <stop offset="0%" stop-color="{c2}" stop-opacity="{0.22 if is_dark else 0.14}"/>
      <stop offset="100%" stop-color="{t['card_bg_1']}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="bcTile" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{tile_c1}"/>
      <stop offset="100%" stop-color="{tile_c2}"/>
    </linearGradient>
    {hi_grad}
  </defs>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="{t['card_bg_1']}"/>
  <g clip-path="url(#bcClip)">
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#bcAur)"/>
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#bcAur2)"/>
    <rect x="2" y="2" width="{w-4}" height="4.5" fill="url(#bcBorder)"/>
    {hi_rect}
  </g>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="none" stroke="url(#bcBorder)" stroke-width="1.9"/>

  <!-- Deeper saturated jewel icon tile so white icon has strong contrast in both themes -->
  <rect x="18" y="22" width="42" height="42" rx="13" fill="url(#bcTile)"/>
  <ellipse cx="32" cy="30" rx="11" ry="5" fill="#ffffff" opacity="0.26"/>
  {icon_svg(icon_kind, 39, 43)}

  <path d="{star_path(w - 22, 26, 6.2)}" fill="{c1}" opacity="0.9"/>

  <text x="72" y="39" class="mono" font-size="9.6" font-weight="800" letter-spacing="0.8" fill="{tc}">{esc(kicker)}</text>
  <text x="72" y="60" class="sans" font-size="16.5" font-weight="800" fill="{t['text_primary']}">{esc(title)}</text>
  <text x="18" y="102" class="sans" font-size="12.6" font-weight="600" fill="{t['text_secondary']}">{esc(sub)}</text>

  <rect x="18" y="122" width="{w-36}" height="32" rx="16" fill="{t['pill_bg']}" fill-opacity="{t['pill_bg_opacity']}" stroke="url(#bcBorder)" stroke-width="1.2"/>
  <circle cx="33" cy="138" r="3.4" fill="{c2}"/>
  <text x="44" y="142" class="mono" font-size="10.4" font-weight="700" fill="{t['text_primary']}">{esc(pill)}</text>
"""
    return svg_wrap(w, h, body, f"{kicker}: {title} — {sub}")


def stack_icon(name: str, cx: float, cy: float) -> str:
    if name == "Python":
        return (
            f'<rect x="{cx-8}" y="{cy-8}" width="10" height="9" rx="3" fill="none" stroke="#ffffff" stroke-width="1.9"/>'
            f'<rect x="{cx-2}" y="{cy-1}" width="10" height="9" rx="3" fill="none" stroke="#ffffff" stroke-width="1.9"/>'
            f'<circle cx="{cx-4.5}" cy="{cy-4.5}" r="1.2" fill="#ffffff"/>'
            f'<circle cx="{cx+4.5}" cy="{cy+4.5}" r="1.2" fill="#ffffff"/>'
        )
    if name == "C++":
        return (
            f'<text x="{cx}" y="{cy+4}" text-anchor="middle" class="mono" font-size="10.5" font-weight="900" letter-spacing="-0.4" fill="#ffffff">C++</text>'
        )
    if name == "Java":
        return (
            f'<path d="M{cx-6} {cy-1} H{cx+5} V{cy+4.5} A4.8 4.8 0 0 1 {cx-6} {cy+4.5} Z" fill="none" stroke="#ffffff" stroke-width="1.8"/>'
            f'<path d="M{cx+5} {cy} H{cx+8} A2 2 0 0 1 {cx+8} {cy+4} H{cx+5}" fill="none" stroke="#ffffff" stroke-width="1.6"/>'
            f'<path d="M{cx-2.5} {cy-3.5} Q{cx-3.5} {cy-6.5} {cx-1.5} {cy-8.5} M{cx+2} {cy-3.5} Q{cx+1} {cy-6.5} {cx+3} {cy-8.5}" fill="none" stroke="#ffffff" stroke-width="1.5" stroke-linecap="round"/>'
        )
    if name == "Linux":
        return (
            f'<rect x="{cx-8.5}" y="{cy-7.5}" width="17" height="15" rx="3" fill="none" stroke="#ffffff" stroke-width="1.8"/>'
            f'<polyline points="{cx-4.5},{cy-2.5} {cx-0.5},{cy} {cx-4.5},{cy+2.5}" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<line x1="{cx+1}" y1="{cy+2.5}" x2="{cx+5}" y2="{cy+2.5}" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>'
        )
    if name == "PyTorch":
        return (
            f'<path d="M{cx+1.5} {cy-8.5} A8 8 0 1 1 {cx-5.8} {cy-4.2} L{cx-3.6} {cy-2} A5 5 0 1 0 {cx+1.5} {cy-5} Z" fill="#ffffff"/>'
            f'<circle cx="{cx+4.8}" cy="{cy-6.2}" r="1.7" fill="#ffffff"/>'
        )
    if name == "Hugging Face":
        return (
            f'<circle cx="{cx}" cy="{cy}" r="8.2" fill="none" stroke="#ffffff" stroke-width="1.8"/>'
            f'<circle cx="{cx-2.9}" cy="{cy-1.8}" r="1.2" fill="#ffffff"/>'
            f'<circle cx="{cx+2.9}" cy="{cy-1.8}" r="1.2" fill="#ffffff"/>'
            f'<path d="M{cx-3.8} {cy+2.2} Q{cx} {cy+5.8} {cx+3.8} {cy+2.2}" fill="none" stroke="#ffffff" stroke-width="1.6" stroke-linecap="round"/>'
        )
    if name == "Jupyter":
        return (
            f'<path d="M{cx-7.5} {cy-2} A8.5 4.2 0 0 1 {cx+7.5} {cy-2}" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>'
            f'<path d="M{cx-7.5} {cy+2} A8.5 4.2 0 0 0 {cx+7.5} {cy+2}" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>'
            f'<circle cx="{cx-6}" cy="{cy-6.5}" r="1.7" fill="#ffffff"/>'
            f'<circle cx="{cx+6.8}" cy="{cy-5.8}" r="1.4" fill="#ffffff"/>'
            f'<circle cx="{cx-0.5}" cy="{cy+7.2}" r="1.6" fill="#ffffff"/>'
        )
    return (
        f'<circle cx="{cx-4.5}" cy="{cy-4.5}" r="2.3" fill="none" stroke="#ffffff" stroke-width="1.8"/>'
        f'<circle cx="{cx-4.5}" cy="{cy+4.5}" r="2.3" fill="none" stroke="#ffffff" stroke-width="1.8"/>'
        f'<circle cx="{cx+4.5}" cy="{cy}" r="2.3" fill="none" stroke="#ffffff" stroke-width="1.8"/>'
        f'<line x1="{cx-4.5}" y1="{cy-2.2}" x2="{cx-4.5}" y2="{cy+2.2}" stroke="#ffffff" stroke-width="1.8"/>'
        f'<path d="M{cx-2.2} {cy-4.5} C{cx+2} {cy-4.5} {cx+2} {cy} {cx+2.2} {cy}" fill="none" stroke="#ffffff" stroke-width="1.8"/>'
    )


def build_stack_panel(
    theme_name: str,
    *,
    heading: str,
    items: list[tuple[str, str, str, str, str]],
    border_c1: str,
    border_c2: str,
    heading_txt: str,
    spark_col: str,
) -> str:
    t = THEMES[theme_name]
    w, h = 416, 182
    is_dark = theme_name == "dark"
    pill_w, pill_h = 180, 48
    gap_x = 16
    start_x = (w - (2 * pill_w + gap_x)) / 2
    row_ys = [56, 116]

    hi_grad, hi_rect = faded_top_highlight("spTopHi", 28, w - 28, 3.5, t["spec_op"])
    defs = [
        f'<linearGradient id="spBorder" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{t[border_c1]}"/><stop offset="100%" stop-color="{t[border_c2]}"/></linearGradient>',
        f'<radialGradient id="spAur" cx="20%" cy="15%" r="85%">'
        f'<stop offset="0%" stop-color="{t[border_c1]}" stop-opacity="{0.30 if is_dark else 0.18}"/>'
        f'<stop offset="100%" stop-color="{t["card_bg_1"]}" stop-opacity="0"/></radialGradient>',
        f'<radialGradient id="spAur2" cx="88%" cy="88%" r="70%">'
        f'<stop offset="0%" stop-color="{t[border_c2]}" stop-opacity="{0.22 if is_dark else 0.14}"/>'
        f'<stop offset="100%" stop-color="{t["card_bg_1"]}" stop-opacity="0"/></radialGradient>',
        hi_grad,
    ]
    pills_svg = []
    for idx, (label, tc1, tc2, b1_k, b2_k) in enumerate(items):
        row = idx // 2
        col = idx % 2
        px = start_x + col * (pill_w + gap_x)
        py = row_ys[row]
        b1, b2 = t[b1_k], t[b2_k]
        defs.append(
            f'<linearGradient id="sb{idx}" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="{b1}"/><stop offset="100%" stop-color="{b2}"/></linearGradient>'
            f'<linearGradient id="stTile{idx}" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="{tc1}"/><stop offset="100%" stop-color="{tc2}"/></linearGradient>'
        )
        pills_svg.append(
            f'<g>'
            f'<rect x="{px:.1f}" y="{py}" width="{pill_w}" height="{pill_h}" rx="15" fill="{t["pill_bg"]}" fill-opacity="{t["pill_bg_opacity"]}"/>'
            f'<rect x="{px:.1f}" y="{py}" width="{pill_w}" height="{pill_h}" rx="15" fill="url(#sb{idx})" opacity="{0.18 if is_dark else 0.12}"/>'
            f'<rect x="{px:.1f}" y="{py}" width="{pill_w}" height="{pill_h}" rx="15" fill="none" stroke="url(#sb{idx})" stroke-width="1.6"/>'
            f'<rect x="{px+8:.1f}" y="{py+8}" width="32" height="32" rx="10" fill="url(#stTile{idx})"/>'
            f'<ellipse cx="{px+20:.1f}" cy="{py+14}" rx="8" ry="3.5" fill="#ffffff" opacity="0.28"/>'
            f'{stack_icon(label, px + 24, py + 24)}'
            f'<text x="{px+50:.1f}" y="{py+29}" class="sans" font-size="13.8" font-weight="700" fill="{t["text_primary"]}">{esc(label)}</text>'
            f'</g>'
        )

    names = ", ".join(x[0] for x in items)
    body = f"""  {base_style()}
  <defs>
    <clipPath id="spClip"><rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22"/></clipPath>
    {"".join(defs)}
  </defs>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="{t['card_bg_1']}"/>
  <g clip-path="url(#spClip)">
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#spAur)"/>
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#spAur2)"/>
    {hi_rect}
  </g>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="none" stroke="url(#spBorder)" stroke-width="1.8"/>
  <text x="22" y="34" class="mono" font-size="11" font-weight="800" letter-spacing="1.5" fill="{t[heading_txt]}">✦  {esc(heading)}</text>
  <path d="{star_path(w - 26, 30, 5.8)}" fill="{t[spark_col]}" opacity="0.9"/>
  {"".join(pills_svg)}
"""
    return svg_wrap(w, h, body, f"{heading}: {names}")


def build_project_card(
    theme_name: str,
    *,
    tag: str,
    tag_w: int,
    title: str,
    line1: str,
    line2: str,
    lang: str,
    lang_color: str,
    badge: str,
    accent_a_key: str,
    accent_b_key: str,
    accent_c_key: str,
    txt_tag_key: str,
    arrow_txt_key: str,
) -> str:
    t = THEMES[theme_name]
    w, h = 416, 192
    is_dark = theme_name == "dark"
    c1, c2, c3, t_tag, t_arrow = t[accent_a_key], t[accent_b_key], t[accent_c_key], t[txt_tag_key], t[arrow_txt_key]
    hi_grad, hi_rect = faded_top_highlight("pcTopHi", 26, w - 26, 3.5, t["spec_op"])

    body = f"""  {base_style()}
  <defs>
    <clipPath id="pcClip"><rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22"/></clipPath>
    <linearGradient id="pcBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{c1}"/>
      <stop offset="50%" stop-color="{c2}"/>
      <stop offset="100%" stop-color="{c3}"/>
    </linearGradient>
    <radialGradient id="pcAur" cx="85%" cy="15%" r="85%">
      <stop offset="0%" stop-color="{c1}" stop-opacity="{0.38 if is_dark else 0.25}"/>
      <stop offset="55%" stop-color="{c2}" stop-opacity="{0.20 if is_dark else 0.14}"/>
      <stop offset="100%" stop-color="{t['card_bg_1']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="pcAur2" cx="12%" cy="92%" r="65%">
      <stop offset="0%" stop-color="{c3}" stop-opacity="{0.20 if is_dark else 0.12}"/>
      <stop offset="100%" stop-color="{t['card_bg_1']}" stop-opacity="0"/>
    </radialGradient>
    {hi_grad}
  </defs>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="{t['card_bg_1']}"/>
  <g clip-path="url(#pcClip)">
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#pcAur)"/>
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#pcAur2)"/>
    <rect x="2" y="2" width="{w-4}" height="5" fill="url(#pcBorder)"/>
    {hi_rect}
  </g>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="none" stroke="url(#pcBorder)" stroke-width="2"/>

  <rect x="22" y="22" width="{tag_w}" height="25" rx="12.5" fill="{t['pill_bg']}" fill-opacity="{t['pill_bg_opacity']}" stroke="{c1}" stroke-width="1.3"/>
  <circle cx="36" cy="34.5" r="3.2" fill="{c1}"/>
  <text x="45" y="38.5" class="mono" font-size="9.8" font-weight="800" letter-spacing="0.65" fill="{t_tag}">{esc(tag)}</text>

  <circle cx="{w-30}" cy="34.5" r="12.5" fill="{t['pill_bg']}" stroke="{c2}" stroke-width="1.3"/>
  <text x="{w-30}" y="39" text-anchor="middle" class="sans" font-size="13" font-weight="800" fill="{t_arrow}">↗</text>

  <text x="22" y="84" class="sans" font-size="21" font-weight="800" fill="{t['text_primary']}">{esc(title)}</text>
  <text x="22" y="108" class="sans" font-size="12.6" font-weight="500" fill="{t['text_secondary']}">{esc(line1)}</text>
  <text x="22" y="127" class="sans" font-size="12.3" font-weight="500" fill="{t['text_muted']}">{esc(line2)}</text>

  <circle cx="28" cy="158" r="5" fill="{lang_color}"/>
  <text x="39" y="162" class="mono" font-size="11.5" font-weight="700" fill="{t['text_secondary']}">{esc(lang)}</text>

  <rect x="{w-162}" y="145" width="140" height="27" rx="13.5" fill="url(#pcBorder)" opacity="{0.26 if is_dark else 0.18}" stroke="url(#pcBorder)" stroke-width="1.2"/>
  <text x="{w-92}" y="162.5" text-anchor="middle" class="mono" font-size="10.8" font-weight="700" fill="{t['text_primary']}">{esc(badge)}</text>
"""
    return svg_wrap(w, h, body, f"Featured repository: {title}")


def build_pulse_activity(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    w, h = 416, 218
    is_dark = theme_name == "dark"

    total_contrib = int(stats.get("total_contributions", 0))
    public_repos = int(stats.get("public_repos", 0))
    peak_day = int(stats.get("peak_day", 0))
    monthly = list(stats.get("monthly", [])) or [{"month": "2026-01", "count": 0}]
    n_months = len(monthly)

    # Disambiguate any month whose name repeats in the rolling window (e.g. D'25 vs Dec, J'26 vs Jan)
    mm_counts = Counter(str(m.get("month", ""))[-2:] for m in monthly)

    max_cnt = max([int(m["count"]) for m in monthly] + [1])
    chart_x, chart_y, chart_w, chart_h = 20, 122, 376, 62
    slot = chart_w / n_months
    bar_w = min(19.0, max(10.0, slot - 8.0))
    baseline_y = chart_y + chart_h

    bars_svg = [
        f'<line x1="{chart_x}" y1="{baseline_y}" x2="{chart_x + chart_w}" y2="{baseline_y}" stroke="{t["track_bg"]}" stroke-width="1.4"/>'
    ]
    for i, m in enumerate(monthly):
        cnt = int(m["count"])
        cx = chart_x + i * slot + slot / 2
        bx = cx - bar_w / 2
        if cnt > 0:
            ratio = math.sqrt(cnt / max_cnt)
            bh = max(10.0, ratio * (chart_h - 4))
            by = baseline_y - bh
            bars_svg.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="5" fill="url(#barSpectrum)"/>'
                f'<rect x="{bx+2.8:.1f}" y="{by+2.2:.1f}" width="{max(3.0, bar_w-5.6):.1f}" height="{min(bh*0.35, 13):.1f}" rx="2.5" fill="#ffffff" opacity="{0.32 if is_dark else 0.44}"/>'
                f'<text x="{cx:.1f}" y="{by-4.2:.1f}" text-anchor="middle" class="mono" font-size="8.8" font-weight="800" fill="{t["text_primary"]}">{cnt}</text>'
            )
        else:
            bars_svg.append(
                f'<polygon points="{cx:.1f},{baseline_y-6:.1f} {cx+4:.1f},{baseline_y-2:.1f} {cx:.1f},{baseline_y+2:.1f} {cx-4:.1f},{baseline_y-2:.1f}" fill="{t["gem_zero"]}" opacity="0.58"/>'
            )
        ym = str(m.get("month", ""))
        mm = ym[-2:]
        m_name = MONTH_NAMES.get(mm, mm)
        if mm_counts[mm] > 1 and i == 0 and len(ym) >= 4:
            lbl = f"{m_name[0]}'{ym[2:4]}"
        else:
            lbl = m_name
        bars_svg.append(
            f'<text x="{cx:.1f}" y="{baseline_y+17:.1f}" text-anchor="middle" class="mono" font-size="8.4" font-weight="600" fill="{t["text_muted"]}">{lbl}</text>'
        )

    kpis = [
        ("CONTRIBUTIONS", str(total_contrib), t["cyan"], t["txt_cyan"], 20),
        ("ORIGINAL REPOS", str(public_repos), t["magenta"], t["txt_magenta"], 149),
        ("BUSIEST DAY", str(peak_day), t["gold"], t["txt_gold"], 278),
    ]
    kpis_svg = []
    for lbl, val, border_col, txt_col, kx in kpis:
        kpis_svg.append(
            f'<rect x="{kx}" y="46" width="118" height="48" rx="13" fill="{t["pill_bg"]}" fill-opacity="{t["pill_bg_opacity"]}" stroke="{border_col}" stroke-width="1.3"/>'
            f'<text x="{kx+11}" y="63" class="mono" font-size="8.8" font-weight="800" letter-spacing="0.4" fill="{txt_col}">{lbl}</text>'
            f'<text x="{kx+11}" y="84" class="sans" font-size="20" font-weight="800" fill="{t["text_primary"]}">{val}</text>'
        )

    hi_grad, hi_rect = faded_top_highlight("paTopHi", 26, w - 26, 3.5, t["spec_op"])
    body = f"""  {base_style()}
  <defs>
    <clipPath id="paClip"><rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22"/></clipPath>
    <linearGradient id="paBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="55%" stop-color="{t['violet']}"/>
      <stop offset="100%" stop-color="{t['magenta']}"/>
    </linearGradient>
    <linearGradient id="barSpectrum" gradientUnits="userSpaceOnUse" x1="0" y1="{baseline_y}" x2="0" y2="{chart_y}">
      <stop offset="0%" stop-color="{t['blue']}"/>
      <stop offset="32%" stop-color="{t['cyan']}"/>
      <stop offset="66%" stop-color="{t['violet']}"/>
      <stop offset="88%" stop-color="{t['magenta']}"/>
      <stop offset="100%" stop-color="{t['gold']}"/>
    </linearGradient>
    <radialGradient id="paAur" cx="15%" cy="35%" r="80%">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="{0.26 if is_dark else 0.16}"/>
      <stop offset="100%" stop-color="{t['card_bg_1']}" stop-opacity="0"/>
    </radialGradient>
    {hi_grad}
  </defs>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="{t['card_bg_1']}"/>
  <g clip-path="url(#paClip)">
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#paAur)"/>
    {hi_rect}
  </g>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="none" stroke="url(#paBorder)" stroke-width="1.8"/>
  <text x="20" y="31" class="mono" font-size="10.6" font-weight="800" letter-spacing="1.2" fill="{t['txt_cyan']}">✦  GITHUB PULSE · ROLLING YEAR</text>
  <path d="{star_path(w - 26, 27, 5.8)}" fill="{t['cyan']}" opacity="0.9"/>
  {"".join(kpis_svg)}
  {"".join(bars_svg)}
"""
    return svg_wrap(w, h, body, f"GitHub Pulse: {total_contrib} contributions, {public_repos} original repos, busiest day {peak_day}")


def build_pulse_langs(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    w, h = 416, 218
    is_dark = theme_name == "dark"

    languages = list(stats.get("languages", []))
    shown_langs = []
    other_pct = 0.0
    for item in languages:
        pct = float(item.get("pct", 0.0))
        if len(shown_langs) < 3 and pct >= 1.0:
            shown_langs.append({"name": item["name"], "pct": pct})
        else:
            other_pct += pct
    if other_pct >= 0.05:
        other_rounded = round(max(0.0, 100.0 - sum(x["pct"] for x in shown_langs)), 1)
        shown_langs.append({"name": "Other", "pct": other_rounded})
    if not shown_langs:
        shown_langs = [{"name": "Python", "pct": 100.0}]

    prism_lang_colors = [t["cyan"], t["coral"], t["violet"], t["gold"]]
    for i, item in enumerate(shown_langs):
        item["vis_color"] = prism_lang_colors[i % len(prism_lang_colors)]

    # Reserve at least 16px width for every visible segment, taking deficit from the widest segment
    lang_x, lang_y, lang_w, lang_h = 20, 72, 376, 22
    min_seg = 16.0
    widths = [max(min_seg, lang_w * (item["pct"] / 100.0)) if item["pct"] > 0 else 0.0 for item in shown_langs]
    excess = sum(widths) - lang_w
    if excess > 0:
        widest = max(range(len(widths)), key=lambda idx: widths[idx])
        widths[widest] = max(min_seg, widths[widest] - excess)

    skew = 8.0
    overlap = 0.6
    segs_svg = []
    seams_svg = []
    legend_svg = []
    cursor_x = float(lang_x)
    for i, item in enumerate(shown_langs):
        sw = widths[i]
        if i == 0:
            x_tl = x_bl = lang_x - 2.0
        else:
            x_tl = cursor_x + skew / 2 - overlap
            x_bl = cursor_x - skew / 2 - overlap
        if i == len(shown_langs) - 1:
            x_tr = x_br = lang_x + lang_w + 2.0
        else:
            x_tr = cursor_x + sw + skew / 2 + overlap
            x_br = cursor_x + sw - skew / 2 + overlap
        pts = f"{x_tl:.1f},{lang_y} {x_tr:.1f},{lang_y} {x_br:.1f},{lang_y+lang_h} {x_bl:.1f},{lang_y+lang_h}"
        segs_svg.append(f'<polygon points="{pts}" fill="{item["vis_color"]}"/>')
        if i > 0:
            sx_top = cursor_x + skew / 2
            sx_bot = cursor_x - skew / 2
            seams_svg.append(
                f'<line x1="{sx_top:.1f}" y1="{lang_y}" x2="{sx_bot:.1f}" y2="{lang_y+lang_h}" '
                f'stroke="#ffffff" stroke-opacity="{0.72 if is_dark else 0.85}" stroke-width="1.3"/>'
            )
        cursor_x += sw

        row_start = 118 if len(shown_langs) >= 4 else 128
        row_step = 22 if len(shown_langs) >= 4 else 28
        ly = row_start + i * row_step
        legend_svg.append(
            f'<circle cx="{lang_x+6}" cy="{ly-4.5}" r="5" fill="{item["vis_color"]}"/>'
            f'<text x="{lang_x+20}" y="{ly}" class="sans" font-size="13.5" font-weight="600" fill="{t["text_secondary"]}">{esc(item["name"])}</text>'
            f'<text x="{lang_x+lang_w}" y="{ly}" text-anchor="end" class="mono" font-size="13" font-weight="700" fill="{t["text_primary"]}">{item["pct"]:.1f}%</text>'
        )

    hi_grad, hi_rect = faded_top_highlight("lgTopHi", 26, w - 26, 3.5, t["spec_op"])
    body = f"""  {base_style()}
  <defs>
    <clipPath id="lgClip"><rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22"/></clipPath>
    <clipPath id="langBarClip"><rect x="{lang_x}" y="{lang_y}" width="{lang_w}" height="{lang_h}" rx="11"/></clipPath>
    <linearGradient id="lgBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['violet']}"/>
      <stop offset="50%" stop-color="{t['magenta']}"/>
      <stop offset="100%" stop-color="{t['gold']}"/>
    </linearGradient>
    <linearGradient id="barSheenVert" gradientUnits="userSpaceOnUse" x1="0" y1="{lang_y}" x2="0" y2="{lang_y+lang_h*0.62}">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="{0.36 if is_dark else 0.48}"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="lgAur" cx="85%" cy="28%" r="78%">
      <stop offset="0%" stop-color="{t['magenta']}" stop-opacity="{0.28 if is_dark else 0.16}"/>
      <stop offset="55%" stop-color="{t['violet']}" stop-opacity="{0.16 if is_dark else 0.10}"/>
      <stop offset="100%" stop-color="{t['card_bg_1']}" stop-opacity="0"/>
    </radialGradient>
    <filter id="langGlow" filterUnits="userSpaceOnUse" x="6" y="56" width="404" height="54">
      <feGaussianBlur stdDeviation="4.5" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    {hi_grad}
  </defs>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="{t['card_bg_1']}"/>
  <g clip-path="url(#lgClip)">
    <rect x="2" y="2" width="{w-4}" height="{h-4}" fill="url(#lgAur)"/>
    {hi_rect}
  </g>
  <rect x="2" y="2" width="{w-4}" height="{h-4}" rx="22" fill="none" stroke="url(#lgBorder)" stroke-width="1.8"/>
  <text x="20" y="31" class="mono" font-size="10.6" font-weight="800" letter-spacing="1.2" fill="{t['txt_magenta']}">✦  LANGUAGE PRISM</text>
  <text x="20" y="53" class="sans" font-size="12.2" font-weight="600" fill="{t['text_muted']}">Original non-archived public repos</text>
  <path d="{star_path(w - 26, 27, 5.8)}" fill="{t['gold']}" opacity="0.95"/>

  <g filter="url(#langGlow)" opacity="{0.52 if is_dark else 0.26}">
    <rect x="{lang_x}" y="{lang_y}" width="{lang_w}" height="{lang_h}" rx="11" fill="url(#lgBorder)"/>
  </g>
  <rect x="{lang_x}" y="{lang_y}" width="{lang_w}" height="{lang_h}" rx="11" fill="{t['track_bg']}"/>
  <g clip-path="url(#langBarClip)">
    {"".join(segs_svg)}
    {"".join(seams_svg)}
    <!-- Vertically faded gloss highlight (zero hard lower edge!) -->
    <rect x="{lang_x}" y="{lang_y}" width="{lang_w}" height="{lang_h*0.62:.1f}" fill="url(#barSheenVert)"/>
  </g>
  <rect x="{lang_x}" y="{lang_y}" width="{lang_w}" height="{lang_h}" rx="11" fill="none" stroke="url(#lgBorder)" stroke-width="1.2" opacity="0.72"/>
  {"".join(legend_svg)}
"""
    return svg_wrap(w, h, body, "Language Prism for original non-archived public repositories")


def build_email_btn(theme_name: str) -> str:
    is_dark = theme_name == "dark"
    w, h = 264, 66
    px, py, pw, ph = 14, 12, 236, 42
    label = "25521516@gm.uit.edu.vn"
    hi_grad, hi_rect = faded_top_highlight("emHi", px + 22, px + pw - 22, py + 2, "0.62")
    body = f"""  {base_style()}
  <defs>
    <clipPath id="emClip"><rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="21"/></clipPath>
    <linearGradient id="emGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#f472b6"/>
      <stop offset="50%" stop-color="#fb923c"/>
      <stop offset="100%" stop-color="#facc15"/>
    </linearGradient>
    <filter id="emGlow" filterUnits="userSpaceOnUse" x="0" y="0" width="{w}" height="{h}">
      <feGaussianBlur stdDeviation="5.5" result="b"/>
      <feMerge><feMergeNode in="b"/></feMerge>
    </filter>
    {hi_grad}
  </defs>
  <!-- Soft pink-to-gold halo glow inside 12px padding -->
  <rect x="{px}" y="{py+2}" width="{pw}" height="{ph}" rx="21" fill="url(#emGrad)" filter="url(#emGlow)" opacity="{0.62 if is_dark else 0.42}"/>
  <rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="21" fill="url(#emGrad)"/>
  <g clip-path="url(#emClip)">
    {hi_rect}
  </g>
  <rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="21" fill="none" stroke="#ffffff" stroke-opacity="0.48" stroke-width="1.2"/>
  <rect x="{px+17}" y="{py+13.5}" width="17" height="14.5" rx="2.8" fill="none" stroke="#0f172a" stroke-width="1.9"/>
  <polyline points="{px+18},{py+15} {px+25.5},{py+21.5} {px+33},{py+15}" fill="none" stroke="#0f172a" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="{px+43}" y="{py+25.5}" class="mono" font-size="11.8" font-weight="800" fill="#0f172a">{esc(label)}</text>
"""
    return svg_wrap(w, h, body, f"Email: {label}")


def build_footer(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 900, 112
    is_dark = theme_name == "dark"
    wave1_d = "M -40 58 C 120 20, 290 86, 470 46 C 650 10, 800 78, 960 36"
    wave2_d = "M -40 74 C 160 38, 340 94, 530 56 C 710 22, 830 84, 960 52"
    wave3_d = "M -20 88 C 190 58, 390 102, 590 70 C 750 48, 845 92, 940 72"

    sparkles = [
        (78, 28, 6.2, t["cyan"]),
        (214, 18, 4.6, t["magenta"]),
        (356, 32, 5.4, t["violet"]),
        (554, 24, 5.8, t["mint"]),
        (706, 20, 4.8, t["gold"]),
        (824, 34, 6.2, t["coral"]),
    ]
    sp_svg = "".join(
        f'<path d="{star_path(cx, cy, r)}" fill="{col}" opacity="0.9"/>'
        for cx, cy, r, col in sparkles
    )
    pill_bg = "#090d1c" if is_dark else "#ffffff"
    pill_op = "0.56" if is_dark else "0.80"
    body = f"""  {base_style()}
  <defs>
    <clipPath id="ftClip"><rect x="2" y="0" width="{w-4}" height="{h-2}" rx="22"/></clipPath>
    <linearGradient id="wave1" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="900" y2="0">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="35%" stop-color="{t['blue']}"/>
      <stop offset="68%" stop-color="{t['violet']}"/>
      <stop offset="100%" stop-color="{t['magenta']}"/>
    </linearGradient>
    <linearGradient id="wave2" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="900" y2="0">
      <stop offset="0%" stop-color="{t['mint']}"/>
      <stop offset="48%" stop-color="{t['cyan']}"/>
      <stop offset="100%" stop-color="{t['violet']}"/>
    </linearGradient>
    <linearGradient id="wave3" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="900" y2="0">
      <stop offset="0%" stop-color="{t['blue']}"/>
      <stop offset="50%" stop-color="{t['magenta']}"/>
      <stop offset="100%" stop-color="{t['coral']}"/>
    </linearGradient>
  </defs>
  <g clip-path="url(#ftClip)">
    <g class="wave-anim">
      <path d="{wave1_d} L 960 124 L -40 124 Z" fill="url(#wave1)" opacity="{t['wave_op_1']}"/>
      <path d="{wave1_d}" fill="none" stroke="#ffffff" stroke-width="1.6" opacity="{0.45 if is_dark else 0.72}"/>
    </g>
    <g class="wave-anim" style="animation-delay:-3s">
      <path d="{wave2_d} L 960 124 L -40 124 Z" fill="url(#wave2)" opacity="{t['wave_op_2']}"/>
      <path d="{wave2_d}" fill="none" stroke="{t['cyan']}" stroke-width="1.4" opacity="{0.58 if is_dark else 0.7}"/>
    </g>
    <path d="{wave3_d} L 940 124 L -20 124 Z" fill="url(#wave3)" opacity="{t['wave_op_3']}"/>
    <path d="{wave3_d}" fill="none" stroke="#ffffff" stroke-width="1.4" opacity="{0.36 if is_dark else 0.68}"/>
    {sp_svg}
    <rect x="364" y="59" width="172" height="29" rx="14.5" fill="{pill_bg}" fill-opacity="{pill_op}" stroke="#ffffff" stroke-opacity="{0.28 if is_dark else 0.75}" stroke-width="1.1"/>
    <text x="{w/2:.0f}" y="78" text-anchor="middle" class="mono" font-size="11.8" font-weight="800" letter-spacing="2.4" fill="{t['footer_text']}">✦  DAY BY DAY  ✦</text>
  </g>
"""
    return svg_wrap(w, h, body, "Aurora wave footer — day by day")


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
            files.update(
                {
                    f"pulse-activity-{theme}.svg": build_pulse_activity(theme, stats),
                    f"pulse-langs-{theme}.svg": build_pulse_langs(theme, stats),
                }
            )
        if not pulse_only:
            files.update(
                {
                    f"hero-{theme}.svg": build_hero(theme),
                    f"divider-{theme}.svg": build_divider(theme),
                    f"bento-vlsp-{theme}.svg": build_bento_card(
                        theme,
                        kicker="VLSP 2026 · GECC",
                        title="2nd & 3rd Place",
                        sub="Constrained · Unconstrained",
                        pill="0.5806 combined score",
                        icon_kind="trophy",
                        c1_key="cyan",
                        c2_key="blue",
                        txt_key="txt_cyan",
                        tile_c1="#0284c7",
                        tile_c2="#1d4ed8",
                    ),
                    f"bento-voi-{theme}.svg": build_bento_card(
                        theme,
                        kicker="NATIONAL OLYMPIAD",
                        title="2× VOI Third Prize",
                        sub="Vietnam Olympiad in Informatics",
                        pill="2024 & 2025 · Algorithms",
                        icon_kind="medal",
                        c1_key="violet",
                        c2_key="magenta",
                        txt_key="txt_magenta",
                        tile_c1="#7c3aed",
                        tile_c2="#db2777",
                    ),
                    f"bento-uit-{theme}.svg": build_bento_card(
                        theme,
                        kicker="EDUCATION",
                        title="UIT — VNUHCM",
                        sub="Undergraduate · CS Honors",
                        pill="2025–2028 · LTT Gifted",
                        icon_kind="cap",
                        c1_key="mint",
                        c2_key="gold",
                        txt_key="txt_mint",
                        tile_c1="#059669",
                        tile_c2="#0d9488",
                    ),
                    f"stack-core-{theme}.svg": build_stack_panel(
                        theme,
                        heading="LANGUAGES & OS",
                        items=[
                            ("Python", "#0284c7", "#2563eb", "cyan", "blue"),
                            ("C++", "#4f46e5", "#7c3aed", "blue", "violet"),
                            ("Java", "#ea580c", "#d97706", "coral", "gold"),
                            ("Linux", "#059669", "#0891b2", "mint", "cyan"),
                        ],
                        border_c1="cyan",
                        border_c2="violet",
                        heading_txt="txt_cyan",
                        spark_col="cyan",
                    ),
                    f"stack-ai-{theme}.svg": build_stack_panel(
                        theme,
                        heading="AI & TOOLING",
                        items=[
                            ("PyTorch", "#db2777", "#ea580c", "magenta", "coral"),
                            ("Hugging Face", "#d97706", "#db2777", "gold", "magenta"),
                            ("Jupyter", "#ea580c", "#7c3aed", "coral", "violet"),
                            ("Git", "#7c3aed", "#0284c7", "violet", "cyan"),
                        ],
                        border_c1="magenta",
                        border_c2="gold",
                        heading_txt="txt_magenta",
                        spark_col="gold",
                    ),
                    f"project-vlsp-{theme}.svg": build_project_card(
                        theme,
                        tag="NLP · LORA ENSEMBLE",
                        tag_w=160,
                        title="GECC_VLSP_26",
                        line1="3 hierarchical 7B LoRA classifiers + corrector",
                        line2="Qwen2.5 · Sailor · Mistral (1:1:2 soft voting)",
                        lang="Python",
                        lang_color="#3572A5",
                        badge="Vietnamese GEC",
                        accent_a_key="cyan",
                        accent_b_key="violet",
                        accent_c_key="gold",
                        txt_tag_key="txt_cyan",
                        arrow_txt_key="txt_violet",
                    ),
                    f"project-td-{theme}.svg": build_project_card(
                        theme,
                        tag="TOWER DEFENSE",
                        tag_w=126,
                        title="tower-defense-2d-pygame",
                        line1="2D tactical pixel-art game built in Python",
                        line2="Spatial hashing, BFS pathing & particle VFX",
                        lang="Python · Pygame",
                        lang_color="#2ef2a5" if theme == "dark" else "#059669",
                        badge="60 FPS · 1080p",
                        accent_a_key="magenta",
                        accent_b_key="coral",
                        accent_c_key="mint",
                        txt_tag_key="txt_magenta",
                        arrow_txt_key="txt_coral",
                    ),
                    f"btn-email-{theme}.svg": build_email_btn(theme),
                    f"footer-{theme}.svg": build_footer(theme),
                }
            )
        for fname, content in files.items():
            dest = out_dir / fname
            dest.write_text(content, encoding="utf-8")
            written.append(dest)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate GitHub profile SVGs for rquq.")
    parser.add_argument("--login", default="rquq", help="GitHub username")
    parser.add_argument("--fetch-github", action="store_true", help="Fetch live stats from GitHub GraphQL API")
    parser.add_argument("--stats-file", type=Path, help="Read stats JSON from file (fails if missing)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pulse-only", action="store_true", help="Only regenerate dynamic pulse-*.svg files")
    mode.add_argument("--static-only", action="store_true", help="Only regenerate static asset SVGs")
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
