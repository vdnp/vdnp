#!/usr/bin/env python3
"""Generate a single 'bento grid' profile card (bento-dark.svg /
bento-light.svg): intro, a feature tile, working-on, languages, Spotify,
activity and core skills as differently sized tiles inside one SVG — one
background, one border shimmer sweeping across every tile, staggered tile
entrance.

The theme follows the time of day in Türkiye: THEME_DAY between
DAY_HOURS, THEME_NIGHT otherwise (both in their dark variant), written to a
single bento.svg. Switchable (defaults below, or CLI flags):
  themes       aurora | midnight | nord | sunset | terminal | pastel
  FEATURE      pixel (animated pixel-art desk) | heatmap (contribution grid)
               | terminal (typed shell session) | gif (assets/bento.gif)
  LANGS_STYLE  donut | bars | waffle | stacked

Data comes from the other card scripts' fetch functions, so there's a single
source of truth for each API call and its fallbacks.

Run manually:  python scripts/generate_bento_card.py [--time night --feature heatmap --langs donut]
Run by CI:     see .github/workflows/dynamic-readme.yml
"""
import argparse
import base64
import json
import math
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from generate_languages_card import fetch_language_totals, top_languages, LANG_COLORS
from generate_projects_card import fetch_repos
from generate_activity_card import fetch_events, KIND_STYLE
from generate_hero_card import fetch_spotify

OUT_DIR = Path(__file__).resolve().parent.parent
GITHUB_USERNAME = "vdnp"

THEME_DAY = "pastel"
THEME_NIGHT = "midnight"
MODE = "dark"            # which variant of the theme to use
DAY_HOURS = (8, 20)      # Türkiye local time; the schedule runs 09–21, so
                         # 09/12/15/18 → day, 21 → night (until 09 next day)
LOCAL_TZ = timezone(timedelta(hours=3))  # Europe/Istanbul, no DST
FEATURE = "pixel"
LANGS_STYLE = "bars"
GIF_PATH = OUT_DIR / "assets" / "bento.gif"
MAX_GIF_BYTES = 1_500_000  # base64 adds ~33%; keep the SVG comfortably small

W, PAD, GAP = 1180, 20, 14

ROLES = [
    "Full-Stack Developer",
    "Fleet Management Builder",
    "B2B2C Product Enthusiast",
    "Open Source Contributor",
]
# (name, what it's for) — the short "core" list shown in the skills tile
CORE_SKILLS = [
    ("React", "Web"),
    ("Expo", "Mobil"),
    ("Python", "Dil"),
    ("Django", "Backend"),
    ("PostgreSQL", "Veritabanı"),
    ("ASP.NET", "Backend"),
]

SANS = "'Segoe UI','Helvetica Neue',Arial,sans-serif"
MONO = "'JetBrains Mono','SFMono-Regular','Courier New',monospace"

# ----------------------------------------------------------------- themes --
# Each preset has a dark and a light variant. c1..c3 drive glows, shimmer and
# gradient text; `tiles` are the six content colors (tags, dots, skills…).
# lang_colors: "real" = GitHub linguist colors, "theme" = recolor with tiles.

THEMES = {
    "aurora": {
        "dark": dict(bg="#030712", tile="#0F172A", tile_op="0.72", text="#F8FAFC", muted="#94A3B8",
                     stroke="#FFFFFF", stroke_op="0.08", track="#FFFFFF", track_op="0.07", glow_op="0.30",
                     c1="#8B5CF6", c2="#22D3EE", c3="#F472B6",
                     tiles=["#A78BFA", "#FBBF24", "#38BDF8", "#34D399", "#FB7185", "#FB923C"]),
        "light": dict(bg="#FFFFFF", tile="#F8FAFC", tile_op="0.85", text="#0F172A", muted="#475569",
                      stroke="#0F172A", stroke_op="0.08", track="#0F172A", track_op="0.06", glow_op="0.16",
                      c1="#7C3AED", c2="#0891B2", c3="#DB2777",
                      tiles=["#7C3AED", "#D97706", "#0284C7", "#059669", "#E11D48", "#EA580C"]),
    },
    # near-black, one lime accent, almost no glow — quiet and minimal
    "midnight": {
        "dark": dict(bg="#000000", tile="#0B0B0C", tile_op="1", text="#EDEDED", muted="#8A8A8E",
                     stroke="#FFFFFF", stroke_op="0.10", track="#FFFFFF", track_op="0.08", glow_op="0.10",
                     c1="#A3E635", c2="#EDEDED", c3="#A3E635",
                     tiles=["#A3E635", "#EDEDED", "#BEF264", "#D9F99D", "#A1A1AA", "#71717A"],
                     lang_colors="theme"),
        "light": dict(bg="#FAFAFA", tile="#FFFFFF", tile_op="1", text="#111111", muted="#6B6B70",
                      stroke="#000000", stroke_op="0.09", track="#000000", track_op="0.06", glow_op="0.06",
                      c1="#65A30D", c2="#111111", c3="#65A30D",
                      tiles=["#4D7C0F", "#111111", "#65A30D", "#84CC16", "#71717A", "#A1A1AA"],
                      lang_colors="theme"),
    },
    # Nord: cool slate with frosty blues and muted aurora tones
    "nord": {
        "dark": dict(bg="#242933", tile="#2E3440", tile_op="0.92", text="#ECEFF4", muted="#A3ABB9",
                     stroke="#ECEFF4", stroke_op="0.08", track="#ECEFF4", track_op="0.08", glow_op="0.18",
                     c1="#88C0D0", c2="#81A1C1", c3="#B48EAD",
                     tiles=["#B48EAD", "#EBCB8B", "#88C0D0", "#A3BE8C", "#BF616A", "#D08770"]),
        "light": dict(bg="#ECEFF4", tile="#FFFFFF", tile_op="0.9", text="#2E3440", muted="#4C566A",
                      stroke="#2E3440", stroke_op="0.08", track="#2E3440", track_op="0.07", glow_op="0.14",
                      c1="#5E81AC", c2="#88C0D0", c3="#B48EAD",
                      tiles=["#8F6A89", "#B7892E", "#3F7FA0", "#6E8F57", "#A5444E", "#B5643D"]),
    },
    # warm plum background, orange → pink → amber
    "sunset": {
        "dark": dict(bg="#120A14", tile="#1E1222", tile_op="0.78", text="#FFF1F2", muted="#C4A7B5",
                     stroke="#FFFFFF", stroke_op="0.08", track="#FFFFFF", track_op="0.07", glow_op="0.32",
                     c1="#F97316", c2="#EC4899", c3="#FBBF24",
                     tiles=["#F472B6", "#FBBF24", "#FB923C", "#FDE68A", "#F43F5E", "#C084FC"]),
        "light": dict(bg="#FFF7ED", tile="#FFFFFF", tile_op="0.85", text="#3B0A1E", muted="#7C4A5E",
                      stroke="#3B0A1E", stroke_op="0.08", track="#3B0A1E", track_op="0.06", glow_op="0.18",
                      c1="#EA580C", c2="#DB2777", c3="#D97706",
                      tiles=["#DB2777", "#D97706", "#EA580C", "#B45309", "#E11D48", "#9333EA"]),
    },
    # green phosphor CRT, monospace everywhere
    "terminal": {
        "dark": dict(bg="#030803", tile="#071207", tile_op="0.95", text="#C6F6C0", muted="#5E8F58",
                     stroke="#39FF14", stroke_op="0.14", track="#39FF14", track_op="0.10", glow_op="0.14",
                     c1="#39FF14", c2="#22C55E", c3="#A3E635",
                     tiles=["#39FF14", "#FDE047", "#4ADE80", "#A3E635", "#F87171", "#86EFAC"],
                     lang_colors="theme", font=MONO),
        "light": dict(bg="#F3F8F1", tile="#FFFFFF", tile_op="0.95", text="#0F2A12", muted="#4F7A4B",
                      stroke="#15803D", stroke_op="0.16", track="#15803D", track_op="0.09", glow_op="0.08",
                      c1="#15803D", c2="#16A34A", c3="#65A30D",
                      tiles=["#15803D", "#A16207", "#16A34A", "#4D7C0F", "#B91C1C", "#166534"],
                      lang_colors="theme", font=MONO),
    },
    # soft candy pastels
    "pastel": {
        "dark": dict(bg="#16131F", tile="#221D2E", tile_op="0.82", text="#F5F3FF", muted="#B4AECB",
                     stroke="#FFFFFF", stroke_op="0.08", track="#FFFFFF", track_op="0.08", glow_op="0.26",
                     c1="#C4B5FD", c2="#A5F3FC", c3="#FBCFE8",
                     tiles=["#C4B5FD", "#FDE68A", "#A5F3FC", "#BBF7D0", "#FBCFE8", "#FED7AA"]),
        "light": dict(bg="#FDF7FF", tile="#FFFFFF", tile_op="0.9", text="#2E1065", muted="#6B5B95",
                      stroke="#2E1065", stroke_op="0.07", track="#2E1065", track_op="0.06", glow_op="0.22",
                      c1="#9F7AEA", c2="#0EA5C6", c3="#E879A9",
                      tiles=["#8B5CF6", "#D97706", "#0891B2", "#16A34A", "#DB2777", "#EA580C"]),
    },
}
SPOTIFY_GREEN = {"dark": "#1DB954", "light": "#1AA34A"}


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def fade(begin, inner, dur=0.4):
    return (f'<g opacity="0"><animate attributeName="opacity" values="0;1" dur="{dur}s" '
            f'begin="{begin:.2f}s" fill="freeze"/>{inner}</g>')


# ------------------------------------------------------------------- data --

def fetch_contributions(weeks=26):
    """Last `weeks` weeks of the public contribution calendar (GraphQL needs
    a token — the Actions GITHUB_TOKEN is enough)."""
    tok = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN")
    if not tok:
        return None
    q = ('query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{'
         'totalContributions weeks{contributionDays{contributionCount}}}}}}')
    try:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": q, "variables": {"u": GITHUB_USERNAME}}).encode(),
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json",
                     "User-Agent": "vdnp-readme-bot"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            cal = json.loads(r.read())["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        wk = [[d["contributionCount"] for d in w["contributionDays"]] for w in cal["weeks"]][-weeks:]
        return dict(weeks=wk, total=sum(sum(w) for w in wk))
    except Exception as e:
        print(f"::warning::Katkı takvimi alınamadı ({e})")
        return None


def load_gif():
    try:
        raw = GIF_PATH.read_bytes()
    except OSError:
        return None
    if len(raw) > MAX_GIF_BYTES:
        print(f"::warning::{GIF_PATH.name} çok büyük ({len(raw) // 1024} KB) — atlanıyor")
        return None
    return base64.b64encode(raw).decode()


def collect_data(feature):
    return dict(
        langs=top_languages(fetch_language_totals()[0]),
        repos=fetch_repos(),
        events=fetch_events(),
        spotify=fetch_spotify(),
        contrib=fetch_contributions() if feature == "heatmap" else None,
        gif=load_gif() if feature == "gif" else None,
    )


# ------------------------------------------------------------------ tiles --

class Tile:
    """A rounded panel at (x, y, w, h) with a small header label. Content is
    drawn in tile-local coordinates; the wrapper <g> carries the entrance."""

    def __init__(self, t, idx, x, y, w, h, label, accent, right_label=""):
        self.t, self.idx = t, idx
        self.x, self.y, self.w, self.h = x, y, w, h
        self.label, self.accent, self.right_label = label, accent, right_label
        self.body = []

    def add(self, s):
        self.body.append(s)

    @property
    def begin(self):
        return 0.15 + self.idx * 0.12

    def render(self):
        t, b = self.t, self.begin
        head = ""
        if self.label:
            head = (f'<circle cx="24" cy="27" r="4" fill="{self.accent}"/>'
                    f'<text x="36" y="31" font-size="11" letter-spacing="2" fill="{t["muted"]}">{self.label}</text>')
        if self.right_label:
            head += f'<text x="{self.w - 22}" y="31" text-anchor="end" font-size="11" fill="{t["muted"]}">{self.right_label}</text>'
        return (
            f'<g transform="translate({self.x} {self.y})">\n'
            f'<g opacity="0">'
            f'<animate attributeName="opacity" values="0;1" dur="0.5s" begin="{b:.2f}s" fill="freeze"/>'
            f'<animateTransform attributeName="transform" type="translate" values="0 14;0 0" dur="0.55s" begin="{b:.2f}s" fill="freeze"/>\n'
            f'  <rect width="{self.w}" height="{self.h}" rx="20" fill="{t["tile"]}" fill-opacity="{t["tile_op"]}" '
            f'stroke="{t["stroke"]}" stroke-opacity="{t["stroke_op"]}"/>\n'
            f'  <circle cx="{self.w - 30}" cy="20" r="{min(self.w, self.h) * 0.55:.0f}" fill="{self.accent}" '
            f'fill-opacity="{t["glow_op"]}" clip-path="url(#tc{self.idx})" filter="url(#soft)"/>\n'
            f'  {head}\n'
            + "\n".join("  " + s for s in self.body)
            + "\n</g>\n</g>"
        )

    def defs(self):
        return f'<clipPath id="tc{self.idx}"><rect width="{self.w}" height="{self.h}" rx="20"/></clipPath>'

    def shimmer(self):
        return (f'<rect x="{self.x}" y="{self.y}" width="{self.w}" height="{self.h}" rx="20" fill="none" '
                f'stroke="url(#shimmer)" stroke-width="1.3" opacity="0">'
                f'<animate attributeName="opacity" values="0;1" dur="0.5s" begin="{self.begin + 0.3:.2f}s" fill="freeze"/></rect>')


def typing_clips(tile, lines, x, y, size, dur_each, prefix_id, fill, cursor):
    """Reveal each line in turn with a growing clip rect, looping forever."""
    n = len(lines)
    dur = dur_each * n
    cw = size * 0.6
    for i, line in enumerate(lines):
        rw = len(line) * cw + 4
        a, b, c = i / n, (i + 0.2) / n, (i + 1) / n - 0.001
        if i == 0:
            kt, vals = f"0;{0.2 / n:.4f};{c:.4f};{1 / n:.4f};1", f"0;{rw:.0f};{rw:.0f};0;0"
        elif i < n - 1:
            kt, vals = f"0;{a:.4f};{b:.4f};{c:.4f};{(i + 1) / n:.4f};1", f"0;0;{rw:.0f};{rw:.0f};0;0"
        else:
            kt, vals = f"0;{a:.4f};{b:.4f};{c:.4f};1", f"0;0;{rw:.0f};{rw:.0f};0"
        tile.add(f'<clipPath id="{prefix_id}{i}"><rect x="{x - 2}" y="{y - size}" width="0" height="{size + 8}">'
                 f'<animate attributeName="width" keyTimes="{kt}" values="{vals}" dur="{dur:.0f}s" repeatCount="indefinite"/></rect></clipPath>')
        tile.add(f'<g clip-path="url(#{prefix_id}{i})"><text x="{x}" y="{y}" font-family="{MONO}" font-size="{size}" '
                 f'font-weight="700" fill="{fill}">{esc(line)}</text>'
                 f'<rect x="{x + rw - 2:.0f}" y="{y - size + 3}" width="{size * 0.5:.0f}" height="{size + 1}" fill="{cursor}">'
                 f'<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;0.5;0.5;1" dur="0.9s" repeatCount="indefinite"/></rect></g>')


def intro_tile(tile):
    t = tile.t
    cy = tile.h / 2
    tile.add(f'<text x="28" y="{cy - 34:.0f}" font-size="19" font-weight="600" fill="{t["text"]}">Hi 👋</text>')
    tile.add(f'<text x="28" y="{cy + 6:.0f}" font-size="34" font-weight="800" fill="{t["text"]}">I\'m Yiğit Enes Kaya</text>')
    tile.add(f'<text x="28" y="{cy + 48:.0f}" font-family="{MONO}" font-size="18" fill="{t["muted"]}">&gt;</text>')
    typing_clips(tile, ROLES, 50, cy + 48, 18, 4.0, "role", "url(#accentGrad)", t["c2"])


# --- feature tile options ---------------------------------------------------

def sprite(rows, palette, x0, y0, p):
    """Pixel-art helper: rows of chars → merged horizontal <rect> runs."""
    out = []
    for ry, row in enumerate(rows):
        rx = 0
        while rx < len(row):
            ch = row[rx]
            if ch == ".":
                rx += 1
                continue
            run = 1
            while rx + run < len(row) and row[rx + run] == ch:
                run += 1
            out.append(f'<rect x="{x0 + rx * p}" y="{y0 + ry * p}" width="{run * p}" height="{p}" fill="{palette[ch]}"/>')
            rx += run
    return "".join(out)


def feature_pixel(tile, theme_name, is_day=False):
    """An original pixel-art desk scene: a window (sun + drifting clouds by
    day, moon + stars at night), monitor with scrolling code, typing
    keyboard, steaming mug, plant and a head-bobbing parrot."""
    t = tile.t
    p = 7
    sw, sh = 64, 26                      # scene size in pixel units
    x0 = (tile.w - sw * p) / 2
    y0 = (tile.h - sh * p) / 2
    X = lambda u: x0 + u * p
    Y = lambda u: y0 + u * p
    tl = t["tiles"]
    frame, wood = t["muted"], t["muted"]
    sky = t["bg"]
    parts = []

    # window: sun + drifting clouds by day, moon + twinkling stars at night
    wx, wy, ww, wh = X(3), Y(2), 14 * p, 10 * p
    parts.append(f'<rect x="{X(2)}" y="{Y(1)}" width="{16 * p}" height="{12 * p}" fill="{frame}" fill-opacity="0.55"/>')
    parts.append(f'<rect x="{wx}" y="{wy}" width="{ww}" height="{wh}" fill="{sky}"/>')
    parts.append(f'<clipPath id="window"><rect x="{wx}" y="{wy}" width="{ww}" height="{wh}"/></clipPath>')
    if is_day:
        parts.append(f'<rect x="{wx}" y="{wy}" width="{ww}" height="{wh}" fill="{t["c2"]}" fill-opacity="0.35"/>')
        parts.append(sprite([".ss.", "ssss", "ssss", ".ss."], {"s": tl[1]}, X(12), Y(3), p))
        for i, (rx_, ry_) in enumerate([(11, 2.4), (16.2, 2.4), (11, 7.2), (16.2, 7.2)]):
            parts.append(f'<rect x="{X(rx_)}" y="{Y(ry_)}" width="{p * 0.6:.1f}" height="{p * 0.6:.1f}" fill="{tl[1]}">'
                         f'<animate attributeName="opacity" values="1;0.2;1" dur="2.2s" begin="{i * 0.55:.2f}s" repeatCount="indefinite"/></rect>')
        cloud = [".ww..", "wwwww"]
        clouds = []
        for i, (cy_, dur, beg) in enumerate([(6.5, 16, 0), (9.5, 22, -9)]):
            c = sprite(cloud, {"w": t["text"]}, X(-3), Y(cy_), p)
            clouds.append(f'<g opacity="0.85">{c}<animateTransform attributeName="transform" type="translate" '
                          f'values="0 0;{17 * p + 5 * p} 0" dur="{dur}s" begin="{beg}s" repeatCount="indefinite"/></g>')
        parts.append(f'<g clip-path="url(#window)">{"".join(clouds)}</g>')
    else:
        parts.append(f'<rect x="{wx}" y="{wy}" width="{ww}" height="{wh}" fill="{t["c1"]}" fill-opacity="0.18"/>')
        parts.append(sprite([".mm", "mm.", "mm.", ".mm"], {"m": tl[1]}, X(13), Y(3), p))
        for i, (sx, sy) in enumerate([(4, 3), (7, 5), (5, 9), (11, 8), (15, 10), (12, 4.5)]):
            parts.append(f'<rect x="{X(sx)}" y="{Y(sy)}" width="{p * 0.7:.1f}" height="{p * 0.7:.1f}" fill="{t["text"]}">'
                         f'<animate attributeName="opacity" values="0.2;1;0.2" dur="{2 + i * 0.4:.1f}s" begin="{i * 0.3:.1f}s" repeatCount="indefinite"/></rect>')
    parts.append(f'<rect x="{X(9.5)}" y="{Y(2)}" width="{p}" height="{10 * p}" fill="{frame}" fill-opacity="0.55"/>')

    # plant (left of desk)
    parts.append(sprite([".g.g.", "gg.gg", ".ggg.", "..g..", "ooooo", ".ooo.", ".ooo."],
                        {"g": tl[3], "o": tl[5]}, X(4), Y(14), p))

    # monitor + scrolling code
    mx, my, mw, mh = 22, 3, 22, 14
    parts.append(f'<rect x="{X(mx)}" y="{Y(my)}" width="{mw * p}" height="{mh * p}" rx="3" fill="{frame}" fill-opacity="0.8"/>')
    scr_x, scr_y, scr_w, scr_h = X(mx + 1), Y(my + 1), (mw - 2) * p, (mh - 2) * p
    parts.append(f'<rect x="{scr_x}" y="{scr_y}" width="{scr_w}" height="{scr_h}" fill="{t["bg"]}"/>')
    parts.append(f'<clipPath id="screen"><rect x="{scr_x}" y="{scr_y}" width="{scr_w}" height="{scr_h}"/></clipPath>')
    code = [(1, 6, 0), (3, 9, 2), (3, 5, 1), (1, 4, 4), (3, 11, 2), (5, 7, 3), (3, 6, 0), (1, 8, 1)]
    line_h = p * 1.5
    lines = []
    for rep in range(2):
        for i, (indent, ln, ci) in enumerate(code):
            ly = scr_y + p + (rep * len(code) + i) * line_h
            lines.append(f'<rect x="{scr_x + indent * p * 0.8:.1f}" y="{ly:.1f}" width="{ln * p * 0.8:.1f}" height="{p * 0.7:.1f}" rx="1" fill="{tl[ci]}"/>')
    scroll = len(code) * line_h
    parts.append(f'<g clip-path="url(#screen)"><g>{"".join(lines)}'
                 f'<animateTransform attributeName="transform" type="translate" values="0 0;0 {-scroll:.1f}" dur="7s" repeatCount="indefinite"/></g></g>')
    parts.append(f'<rect x="{X(32)}" y="{Y(17)}" width="{2 * p}" height="{2 * p}" fill="{frame}" fill-opacity="0.8"/>')
    parts.append(f'<rect x="{X(29)}" y="{Y(19)}" width="{8 * p}" height="{p * 0.7:.1f}" fill="{frame}" fill-opacity="0.8"/>')

    # keyboard with keys lighting up (typing)
    kx, ky = 22, 20
    parts.append(f'<rect x="{X(kx)}" y="{Y(ky)}" width="{22 * p}" height="{p}" rx="2" fill="{frame}" fill-opacity="0.55"/>')
    for i, kk in enumerate([3, 8, 12, 5, 16, 10, 18, 14]):
        parts.append(f'<rect x="{X(kx + kk)}" y="{Y(ky) + 1}" width="{p}" height="{p - 2}" rx="1" fill="{t["c2"]}" opacity="0">'
                     f'<animate attributeName="opacity" values="0;1;0;0" keyTimes="0;0.05;0.1;1" dur="3.6s" '
                     f'begin="{i * 0.45:.2f}s" repeatCount="indefinite"/></rect>')

    # mug + steam
    parts.append(sprite(["mmmm.", "mmmmh", "mmmmh", "mmmm."], {"m": tl[4], "h": tl[4]}, X(47), Y(17), p))
    for i in range(3):
        sx = X(47.5 + i * 1.1)
        parts.append(f'<rect x="{sx:.1f}" y="{Y(16)}" width="{p * 0.6:.1f}" height="{p * 0.6:.1f}" fill="{t["muted"]}" opacity="0">'
                     f'<animate attributeName="y" values="{Y(16)};{Y(11)}" dur="2.4s" begin="{i * 0.8:.1f}s" repeatCount="indefinite"/>'
                     f'<animate attributeName="opacity" values="0;0.7;0" dur="2.4s" begin="{i * 0.8:.1f}s" repeatCount="indefinite"/></rect>')

    # desk
    parts.append(f'<rect x="{X(0)}" y="{Y(21)}" width="{sw * p}" height="{1.2 * p:.1f}" rx="2" fill="{wood}" fill-opacity="0.7"/>')
    parts.append(f'<rect x="{X(3)}" y="{Y(22)}" width="{p}" height="{4 * p}" fill="{wood}" fill-opacity="0.5"/>')
    parts.append(f'<rect x="{X(58)}" y="{Y(22)}" width="{p}" height="{4 * p}" fill="{wood}" fill-opacity="0.5"/>')

    # parrot (a macaw, facing the monitor) — drawn after the desk so its
    # long tail hangs over the desk's front edge
    px, py = 53, 9
    parrot_pal = {"R": "#EF4444", "Y": "#FACC15", "B": "#3B82F6", "T": "#2563EB",
                  "b": "#F5F5F4", "d": "#44403C", "w": "#FFFFFF", "k": "#111111", "f": "#9CA3AF"}
    head = [
        "....RRR..",
        "...RRRRR.",
        "..bwkRRR.",
        ".bbwwRRR.",
        ".bdRRRRR.",
    ]
    body = [
        "..dRRRRRY",
        "...RRRYYB",
        "...RRYYBB",
        "...RRYBBB",
        "....RBBBB",
        "....RRBBT",
        ".....ffTT",
        ".......TR",
        ".......TR",
        "........R",
    ]
    parts.append(sprite(body, parrot_pal, X(px), Y(py + len(head)), p))
    # head bobs along (to whatever's on Spotify) + blinks now and then
    blink = (f'<rect x="{X(px + 3)}" y="{Y(py + 2)}" width="{2 * p}" height="{p}" fill="#EF4444" opacity="0">'
             f'<animate attributeName="opacity" values="0;0;1;0" keyTimes="0;0.9;0.95;1" dur="3.5s" repeatCount="indefinite"/></rect>')
    parts.append(f'<g>{sprite(head, parrot_pal, X(px), Y(py), p)}{blink}'
                 f'<animateTransform attributeName="transform" type="translate" values="0 0;-2 3;0 0" '
                 f'dur="0.9s" repeatCount="indefinite"/></g>')
    # wing flap every few seconds
    wing = sprite(["..BB", ".BBB", "BBB."], {"B": "#3B82F6"}, X(px + 6), Y(py + 3), p)
    parts.append(f'<g opacity="0">{wing}<animate attributeName="opacity" values="0;0;1;0;1;0" '
                 f'keyTimes="0;0.84;0.88;0.92;0.96;1" calcMode="discrete" dur="5s" repeatCount="indefinite"/></g>')

    tile.add(fade(tile.begin + 0.3, "".join(parts), 0.6))


def feature_heatmap(tile, contrib):
    t = tile.t
    if not contrib:
        tile.add(f'<text x="{tile.w / 2}" y="{tile.h / 2 + 10}" text-anchor="middle" font-size="13" fill="{t["muted"]}">Katkı takvimi alınamadı</text>')
        return
    weeks = contrib["weeks"]
    cell, gap = 13, 3.2
    gw = len(weeks) * (cell + gap) - gap
    x0 = (tile.w - gw) / 2
    y0 = 50
    # GitHub-style levels: quartiles of the non-zero days, so one huge day
    # doesn't flatten everything else into the lowest shade
    nz = sorted(c for w in weeks for c in w if c)
    qs = [nz[int(len(nz) * q)] for q in (0.25, 0.5, 0.75)] if nz else [1, 1, 1]
    for wi, wk in enumerate(weeks):
        for di, c in enumerate(wk):
            x, y = x0 + wi * (cell + gap), y0 + di * (cell + gap)
            if c == 0:
                fill, op = t["track"], float(t["track_op"]) * 1.4
            else:
                level = 1 + sum(c >= q for q in qs)
                fill, op = (t["c1"] if level < 4 else t["c2"]), (0.30, 0.50, 0.75, 1.0)[level - 1]
            b = tile.begin + 0.3 + (wi + di) * 0.025
            tile.add(f'<rect x="{x:.0f}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{fill}" fill-opacity="{op:.2f}" opacity="0">'
                     f'<animate attributeName="opacity" values="0;1" dur="0.3s" begin="{b:.2f}s" fill="freeze"/></rect>')
    tile.add(f'<text x="{x0:.0f}" y="{y0 + 7 * (cell + gap) + 18}" font-size="12.5" fill="{t["muted"]}">'
             f'<tspan fill="{t["text"]}" font-weight="700">{contrib["total"]}</tspan> katkı · son {len(weeks)} hafta</text>')


def feature_terminal(tile):
    t = tile.t
    lines = [
        ("$ whoami", t["c2"]),
        ("yigit — full-stack developer", t["text"]),
        ("$ cat focus.txt", t["c2"]),
        ("filo yönetimi · B2B2C · mobil", t["text"]),
        ("$ git push origin main", t["c2"]),
        ("✔ deployed", t["tiles"][3]),
    ]
    size, lh = 14, 22
    step = 1.1
    cycle = step * len(lines) + 4
    for i, (line, color) in enumerate(lines):
        y = 64 + i * lh
        rw = len(line) * size * 0.6 + 6
        k1, k2 = i * step / cycle, (i * step + 0.7) / cycle
        tile.add(f'<clipPath id="term{i}"><rect x="24" y="{y - size}" width="0" height="{size + 8}">'
                 f'<animate attributeName="width" keyTimes="0;{k1:.4f};{k2:.4f};0.97;1" values="0;0;{rw:.0f};{rw:.0f};0" '
                 f'dur="{cycle:.1f}s" repeatCount="indefinite"/></rect></clipPath>')
        tile.add(f'<text x="26" y="{y}" font-family="{MONO}" font-size="{size}" fill="{color}" clip-path="url(#term{i})">{esc(line)}</text>')


def feature_gif(tile, gif_b64):
    t = tile.t
    if not gif_b64:
        tile.add(f'<text x="{tile.w / 2}" y="{tile.h / 2 + 4}" text-anchor="middle" font-size="13" fill="{t["muted"]}">'
                 f'assets/bento.gif bulunamadı</text>')
        return
    tile.add(f'<clipPath id="gifclip"><rect x="14" y="14" width="{tile.w - 28}" height="{tile.h - 28}" rx="14"/></clipPath>')
    tile.add(f'<image x="14" y="14" width="{tile.w - 28}" height="{tile.h - 28}" clip-path="url(#gifclip)" '
             f'preserveAspectRatio="xMidYMid slice" href="data:image/gif;base64,{gif_b64}"/>')


# --- languages tile options --------------------------------------------------

def lang_color(t, name, i):
    if t.get("lang_colors") == "theme":
        return t["muted"] if name == "Diğer" else t["tiles"][i % len(t["tiles"])]
    return LANG_COLORS.get(name, t["muted"])


def langs_legend(tile, langs, lx, y0, rx, row_h=23, limit=6):
    t = tile.t
    for i, (name, pct) in enumerate(langs[:limit]):
        y = y0 + i * row_h
        color = lang_color(t, name, i)
        tile.add(fade(tile.begin + 0.45 + i * 0.08,
                      f'<circle cx="{lx + 4}" cy="{y - 4}" r="4" fill="{color}"/>'
                      f'<text x="{lx + 15}" y="{y}" font-size="12.5" font-weight="600" fill="{t["text"]}">{esc(clip(name, 12))}</text>'
                      f'<text x="{rx}" y="{y}" text-anchor="end" font-size="12" fill="{t["muted"]}">{pct:.1f}%</text>'))


def langs_donut(tile, langs):
    t = tile.t
    cx, cy, r = 82, 124, 50
    circ = 2 * math.pi * r
    start = 0.0
    tile.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["track"]}" stroke-opacity="{t["track_op"]}" stroke-width="16"/>')
    for i, (name, pct) in enumerate(langs):
        seg = circ * pct / 100
        draw = max(seg - 2, 0.8)
        b = tile.begin + 0.35 + i * 0.1
        tile.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{lang_color(t, name, i)}" stroke-width="16" '
                 f'stroke-dasharray="0 {circ:.1f}" stroke-dashoffset="{-start:.1f}" transform="rotate(-90 {cx} {cy})">'
                 f'<animate attributeName="stroke-dasharray" values="0 {circ:.1f};{draw:.1f} {circ:.1f}" dur="0.6s" begin="{b:.2f}s" fill="freeze"/></circle>')
        start += seg
    top_name, top_pct = langs[0]
    tile.add(f'<text x="{cx}" y="{cy + 2}" text-anchor="middle" font-size="19" font-weight="800" fill="{t["text"]}">{top_pct:.0f}%</text>')
    tile.add(f'<text x="{cx}" y="{cy + 19}" text-anchor="middle" font-size="10.5" fill="{t["muted"]}">{esc(clip(top_name, 12))}</text>')
    langs_legend(tile, langs, 152, 70, tile.w - 22)


def langs_bars(tile, langs):
    t = tile.t
    name_x, bar_x, pct_x = 24, 118, tile.w - 22
    bar_w = pct_x - 46 - bar_x
    top = langs[:5]
    peak = top[0][1] or 1
    for i, (name, pct) in enumerate(top):
        y = 74 + i * 26
        color = lang_color(t, name, i)
        w = max(bar_w * pct / peak, 3)
        b = tile.begin + 0.35 + i * 0.1
        tile.add(f'<text x="{name_x}" y="{y + 4}" font-size="12.5" font-weight="600" fill="{t["text"]}">{esc(clip(name, 12))}</text>')
        tile.add(f'<rect x="{bar_x}" y="{y - 5}" width="{bar_w}" height="10" rx="5" fill="{t["track"]}" fill-opacity="{t["track_op"]}"/>')
        tile.add(f'<rect x="{bar_x}" y="{y - 5}" width="0" height="10" rx="5" fill="{color}">'
                 f'<animate attributeName="width" values="0;{w:.1f}" dur="0.7s" begin="{b:.2f}s" fill="freeze"/></rect>')
        tile.add(f'<text x="{pct_x}" y="{y + 4}" text-anchor="end" font-size="12" fill="{t["muted"]}">{pct:.1f}%</text>')


def langs_waffle(tile, langs):
    """10×10 grid, one square per percent."""
    t = tile.t
    counts = [round(p) for _, p in langs]
    counts[0] += 100 - sum(counts)
    colors = []
    for i, ((name, _), n) in enumerate(zip(langs, counts)):
        colors += [lang_color(t, name, i)] * max(n, 0)
    colors = colors[:100]
    cell, gap = 11, 2.6
    x0, y0 = 24, 58
    for k, color in enumerate(colors):
        col, row = k % 10, k // 10
        b = tile.begin + 0.3 + (col + row) * 0.03
        tile.add(f'<rect x="{x0 + col * (cell + gap):.1f}" y="{y0 + row * (cell + gap):.1f}" width="{cell}" height="{cell}" rx="2.5" '
                 f'fill="{color}" opacity="0"><animate attributeName="opacity" values="0;1" dur="0.25s" begin="{b:.2f}s" fill="freeze"/></rect>')
    langs_legend(tile, langs, 172, 70, tile.w - 22)


def langs_stacked(tile, langs):
    t = tile.t
    bx, by, bw, bh = 24, 58, tile.w - 48, 24
    tile.add(f'<clipPath id="stack"><rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="12"/></clipPath>')
    tile.add(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="12" fill="{t["track"]}" fill-opacity="{t["track_op"]}"/>')
    segs, x = [], bx
    for i, (name, pct) in enumerate(langs):
        w = bw * pct / 100
        b = tile.begin + 0.3 + i * 0.1
        segs.append(f'<rect x="{x:.1f}" y="{by}" width="0" height="{bh}" fill="{lang_color(t, name, i)}">'
                    f'<animate attributeName="width" values="0;{w + 0.5:.1f}" dur="0.5s" begin="{b:.2f}s" fill="freeze"/></rect>')
        x += w
    tile.add(f'<g clip-path="url(#stack)">{"".join(segs)}</g>')
    half = (tile.w - 48) / 2
    for i, (name, pct) in enumerate(langs[:6]):
        col, row = i // 3, i % 3
        lx = 24 + col * half
        y = 122 + row * 28
        color = lang_color(t, name, i)
        tile.add(fade(tile.begin + 0.45 + i * 0.08,
                      f'<circle cx="{lx + 4}" cy="{y - 4}" r="4" fill="{color}"/>'
                      f'<text x="{lx + 15}" y="{y}" font-size="12.5" font-weight="600" fill="{t["text"]}">{esc(clip(name, 11))}</text>'
                      f'<text x="{lx + half - 14}" y="{y}" text-anchor="end" font-size="12" fill="{t["muted"]}">{pct:.0f}%</text>'))


LANG_STYLES = {"donut": langs_donut, "bars": langs_bars, "waffle": langs_waffle, "stacked": langs_stacked}


# --- other tiles -------------------------------------------------------------

def repos_tile(tile, repos, theme_name):
    t = tile.t
    for i, r in enumerate(repos[:3]):
        y = 74 + i * 48
        lang = r["lang"] if r["lang"] != "—" else ""
        color = lang_color(t, lang, i) if lang else t["muted"]
        line2 = ""
        if lang:
            fill = color if theme_name == "dark" else t["text"]
            line2 += f'<tspan fill="{fill}" font-weight="600">{esc(lang)}</tspan>'
        if r.get("desc"):
            line2 += ("  ·  " if lang else "") + esc(clip(r["desc"], 44 - len(lang)))
        tile.add(fade(tile.begin + 0.3 + i * 0.12,
                      f'<circle cx="28" cy="{y - 5}" r="5" fill="{color}"/>'
                      f'<text x="42" y="{y}" font-size="14.5" font-weight="700" fill="{t["text"]}">{esc(clip(r["name"], 30))}</text>'
                      + (f'<text x="{tile.w - 22}" y="{y}" text-anchor="end" font-size="12" fill="{t["muted"]}">{esc(r["ts"])}</text>' if r.get("ts") else "")
                      + (f'<text x="42" y="{y + 19}" font-size="12.5" fill="{t["muted"]}">{line2}</text>' if line2 else "")))


def spotify_tile(tile, spotify, green):
    t = tile.t
    cs, cx, cy = 96, 22, 58
    if spotify and spotify.get("cover_b64"):
        tile.add(f'<clipPath id="cover"><rect x="{cx}" y="{cy}" width="{cs}" height="{cs}" rx="14"/></clipPath>')
        tile.add(f'<image x="{cx}" y="{cy}" width="{cs}" height="{cs}" clip-path="url(#cover)" preserveAspectRatio="xMidYMid slice" '
                 f'href="data:{spotify["cover_mime"]};base64,{spotify["cover_b64"]}"/>')
    else:
        tile.add(f'<rect x="{cx}" y="{cy}" width="{cs}" height="{cs}" rx="14" fill="{green}" fill-opacity="0.14"/>')
        tile.add(f'<text x="{cx + cs / 2}" y="{cy + cs / 2 + 12}" text-anchor="middle" font-size="34" fill="{green}">♪</text>')
    tx = cx + cs + 18
    if spotify:
        tile.add(f'<text x="{tx}" y="{cy + 30}" font-size="15" font-weight="700" fill="{t["text"]}">{esc(clip(spotify["track"], 20))}</text>')
        tile.add(f'<text x="{tx}" y="{cy + 50}" font-size="12.5" fill="{t["muted"]}">{esc(clip(spotify["artist"], 24))}</text>')
    else:
        tile.add(f'<text x="{tx}" y="{cy + 34}" font-size="13" fill="{t["muted"]}">Spotify bağlı değil</text>')
    playing = bool(spotify and spotify.get("playing"))
    base_y = cy + 84
    for i, dur in enumerate(["0.7s", "0.55s", "0.85s", "0.6s", "0.75s"]):
        x = tx + i * 7
        if playing:
            tile.add(f'<rect x="{x}" y="{base_y - 4}" width="4" height="4" rx="1" fill="{green}">'
                     f'<animate attributeName="height" values="4;18;4" dur="{dur}" repeatCount="indefinite"/>'
                     f'<animate attributeName="y" values="{base_y - 4};{base_y - 18};{base_y - 4}" dur="{dur}" repeatCount="indefinite"/></rect>')
        else:
            tile.add(f'<rect x="{x}" y="{base_y - 4}" width="4" height="4" rx="1" fill="{t["muted"]}" fill-opacity="0.5"/>')


def activity_tile(tile, events, theme_name):
    t = tile.t
    tile.add(f'<circle cx="{tile.w - 26}" cy="27" r="4" fill="{t["tiles"][3]}">'
             f'<animate attributeName="opacity" values="1;0.25;1" dur="1.6s" repeatCount="indefinite"/></circle>')
    themed = t.get("lang_colors") == "theme"
    kinds = list(KIND_STYLE)
    for i, (kind, text, ts) in enumerate(events[:4]):
        y = 76 + i * 30
        tag, dark_c, light_c = KIND_STYLE.get(kind, ("•", t["c2"], t["c2"]))
        color = (t["tiles"][kinds.index(kind) % 6] if kind in kinds else t["c2"]) if themed else (dark_c if theme_name == "dark" else light_c)
        tile.add(fade(tile.begin + 0.3 + i * 0.1,
                      f'<rect x="22" y="{y - 15}" width="64" height="20" rx="10" fill="{color}" fill-opacity="0.15"/>'
                      f'<text x="54" y="{y - 1}" text-anchor="middle" font-size="10" font-weight="700" letter-spacing="1" fill="{color}">{tag}</text>'
                      f'<text x="100" y="{y}" font-size="13.5" fill="{t["text"]}">{esc(clip(text, 66))}</text>'
                      + (f'<text x="{tile.w - 22}" y="{y}" text-anchor="end" font-size="12" fill="{t["muted"]}">{esc(ts)}</text>' if ts else "")))


def skills_tile(tile):
    """Core skills as a 2×3 grid: monogram badge + name + what it's for."""
    t = tile.t
    cols = 2
    cw = (tile.w - 44) / cols
    for i, (name, area) in enumerate(CORE_SKILLS):
        col, row = i % cols, i // cols
        x, y = 22 + col * cw, 52 + row * 44
        color = t["tiles"][i % len(t["tiles"])]
        tile.add(fade(tile.begin + 0.3 + i * 0.06,
                      f'<rect x="{x:.0f}" y="{y}" width="34" height="34" rx="10" fill="{color}" fill-opacity="0.16" stroke="{color}" stroke-opacity="0.5"/>'
                      f'<text x="{x + 17:.0f}" y="{y + 22}" text-anchor="middle" font-family="{MONO}" font-size="14" font-weight="800" fill="{color}">{name[:2]}</text>'
                      f'<text x="{x + 44:.0f}" y="{y + 15}" font-size="13.5" font-weight="700" fill="{t["text"]}">{esc(name)}</text>'
                      f'<text x="{x + 44:.0f}" y="{y + 30}" font-size="11.5" fill="{t["muted"]}">{esc(area)}</text>'))


# ------------------------------------------------------------------ build --

def is_daytime(now=None):
    hour = (now or datetime.now(LOCAL_TZ)).hour
    return DAY_HOURS[0] <= hour < DAY_HOURS[1]


def build_svg(preset, theme_name, data, feature=FEATURE, langs_style=LANGS_STYLE, is_day=False):
    t = dict(THEMES[preset][theme_name])
    font = t.get("font", SANS)
    inner = W - 2 * PAD

    r1y, r1h = PAD, 206
    w_feat = 486
    w_intro = inner - w_feat - GAP
    r2y, r2h = r1y + r1h + GAP, 204
    w_spot, w_lang = 362, 330
    w_repo = inner - w_spot - w_lang - 2 * GAP
    r3y, r3h = r2y + r2h + GAP, 186
    w_skill = w_spot
    w_act = inner - w_skill - GAP
    H = r3y + r3h + PAD

    sp = data["spotify"]
    green = SPOTIFY_GREEN[theme_name] if t.get("lang_colors") != "theme" else t["tiles"][3]
    feat_label = {"pixel": "", "heatmap": "KATKI TAKVİMİ", "terminal": "~/yigit", "gif": ""}[feature]

    tiles = [
        Tile(t, 0, PAD, r1y, w_intro, r1h, "", t["c1"]),
        Tile(t, 1, PAD + w_intro + GAP, r1y, w_feat, r1h, feat_label, t["c2"]),
        Tile(t, 2, PAD, r2y, w_repo, r2h, "ÜZERİNDE ÇALIŞTIKLARIM", t["tiles"][2]),
        Tile(t, 3, PAD + w_repo + GAP, r2y, w_lang, r2h, "DİLLER", t["tiles"][0]),
        Tile(t, 4, PAD + w_repo + w_lang + 2 * GAP, r2y, w_spot, r2h,
             "ŞU AN ÇALIYOR" if (sp and sp.get("playing")) else "SON DİNLENEN", green),
        Tile(t, 5, PAD, r3y, w_act, r3h, "SON AKTİVİTE", t["tiles"][3]),
        Tile(t, 6, PAD + w_act + GAP, r3y, w_skill, r3h, "TEMEL YETENEKLER", t["c3"]),
    ]
    intro_tile(tiles[0])
    if feature == "pixel":
        feature_pixel(tiles[1], theme_name, is_day)
    elif feature == "heatmap":
        feature_heatmap(tiles[1], data.get("contrib"))
    elif feature == "terminal":
        feature_terminal(tiles[1])
    else:
        feature_gif(tiles[1], data.get("gif"))
    repos_tile(tiles[2], data["repos"], theme_name)
    if data["langs"]:
        LANG_STYLES[langs_style](tiles[3], data["langs"])
    else:
        tiles[3].add(f'<text x="{w_lang / 2}" y="{r2h / 2 + 10}" text-anchor="middle" font-size="13" fill="{t["muted"]}">Dil verisi güncelleniyor…</text>')
    spotify_tile(tiles[4], sp, green)
    activity_tile(tiles[5], data["events"], theme_name)
    skills_tile(tiles[6])

    return f'''<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-family="{font}">
<defs>
  <linearGradient id="accentGrad" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="{t['c1']}"><animate attributeName="stop-color" values="{t['c1']};{t['c2']};{t['c3']};{t['c1']}" dur="8s" repeatCount="indefinite"/></stop>
    <stop offset="50%" stop-color="{t['c2']}"><animate attributeName="stop-color" values="{t['c2']};{t['c3']};{t['c1']};{t['c2']}" dur="8s" repeatCount="indefinite"/></stop>
    <stop offset="100%" stop-color="{t['c3']}"><animate attributeName="stop-color" values="{t['c3']};{t['c1']};{t['c2']};{t['c3']}" dur="8s" repeatCount="indefinite"/></stop>
  </linearGradient>
  <linearGradient id="shimmer" gradientUnits="userSpaceOnUse" x1="-400" y1="0" x2="0" y2="{H}">
    <stop offset="0%" stop-color="{t['c1']}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{t['c2']}" stop-opacity="0.9"/>
    <stop offset="100%" stop-color="{t['c3']}" stop-opacity="0"/>
    <animateTransform attributeName="gradientTransform" type="translate" values="0 0;{W + 400} 0;0 0" dur="9s" repeatCount="indefinite"/>
  </linearGradient>
  <radialGradient id="bgGlow1"><stop offset="0%" stop-color="{t['c1']}" stop-opacity="{t['glow_op']}"/><stop offset="100%" stop-color="{t['c1']}" stop-opacity="0"/></radialGradient>
  <radialGradient id="bgGlow2"><stop offset="0%" stop-color="{t['c2']}" stop-opacity="{t['glow_op']}"/><stop offset="100%" stop-color="{t['c2']}" stop-opacity="0"/></radialGradient>
  <radialGradient id="bgGlow3"><stop offset="0%" stop-color="{t['c3']}" stop-opacity="{t['glow_op']}"/><stop offset="100%" stop-color="{t['c3']}" stop-opacity="0"/></radialGradient>
  <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="38"/></filter>
  <clipPath id="outer"><rect width="{W}" height="{H}" rx="28"/></clipPath>
  {"".join(tile.defs() for tile in tiles)}
</defs>
<rect width="{W}" height="{H}" rx="28" fill="{t['bg']}"/>
<g clip-path="url(#outer)">
  <circle cx="160" cy="120" r="300" fill="url(#bgGlow1)"><animateTransform attributeName="transform" type="translate" values="0,0; 40,25; -15,35; 0,0" dur="16s" repeatCount="indefinite"/></circle>
  <circle cx="{W - 160}" cy="{H / 2:.0f}" r="320" fill="url(#bgGlow2)"><animateTransform attributeName="transform" type="translate" values="0,0; -30,-25; 20,15; 0,0" dur="18s" repeatCount="indefinite"/></circle>
  <circle cx="{W / 2:.0f}" cy="{H - 60}" r="280" fill="url(#bgGlow3)"><animateTransform attributeName="transform" type="translate" values="0,0; 25,-20; -20,10; 0,0" dur="14s" repeatCount="indefinite"/></circle>
{chr(10).join(tile.render() for tile in tiles)}
{chr(10).join(tile.shimmer() for tile in tiles)}
</g>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="27.5" fill="none" stroke="{t['stroke']}" stroke-opacity="0.06"/>
</svg>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--time", default="auto", choices=["auto", "day", "night"])
    ap.add_argument("--feature", default=FEATURE, choices=["pixel", "heatmap", "terminal", "gif"])
    ap.add_argument("--langs", default=LANGS_STYLE, choices=list(LANG_STYLES))
    args = ap.parse_args()
    is_day = is_daytime() if args.time == "auto" else args.time == "day"
    preset = THEME_DAY if is_day else THEME_NIGHT
    data = collect_data(args.feature)
    out_path = OUT_DIR / "bento.svg"
    out_path.write_text(build_svg(preset, MODE, data, args.feature, args.langs, is_day), encoding="utf-8")
    print(f"wrote {out_path} :: {'day' if is_day else 'night'} → theme={preset} feature={args.feature} "
          f"langs={args.langs} spotify={'connected' if data['spotify'] else 'not configured'}")


if __name__ == "__main__":
    main()
