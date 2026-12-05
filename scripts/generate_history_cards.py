#!/usr/bin/env python3
"""Generate the extra cards for the "Katkı geçmişi" section, in the same
day/night theme as the bento card:

  skyline.svg   "code city": every week of the last year is a building whose
                height is that week's contributions; buildings rise on load,
                cars drive by, sun + clouds by day, moon + lit windows at night
  insights.svg  two tiles: this year's top repos (private ones masked) and
                achievement badges computed from your own activity

Commits to the profile repo itself are left out everywhere (bot refreshes).
Needs GH_PAT (preferred, includes private activity) or GITHUB_TOKEN.

Run manually:  python scripts/generate_history_cards.py [--time day|night]
Run by CI:     see .github/workflows/dynamic-readme.yml
"""
import argparse
import json
import math
import os
import random
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from generate_bento_card import (THEMES, THEME_DAY, THEME_NIGHT, MODE, SANS, LOCAL_TZ,
                                 esc, clip, fade, sprite, is_daytime)
from generate_contrib_card import fetch_calendar, streaks, gql, EXCLUDE_REPO, GITHUB_USERNAME, MONTHS_TR
from generate_languages_card import fetch_language_totals, top_languages, LANG_COLORS

OUT_DIR = Path(__file__).resolve().parent.parent
W = 1180


def rest(url):
    tok = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN")
    headers = {"User-Agent": "vdnp-readme-bot", "Accept": "application/vnd.github+json"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as r:
        return json.loads(r.read())


# ------------------------------------------------------------------- data --

YEAR_REPOS_Q = """query($u:String!,$from:DateTime!,$to:DateTime!){user(login:$u){
  contributionsCollection(from:$from,to:$to){commitContributionsByRepository(maxRepositories:50){
    repository{nameWithOwner isPrivate owner{login} primaryLanguage{name color}}
    contributions(first:100){nodes{commitCount}}}}}}"""


def fetch_repos_since(start, now=None):
    """Commits per repo between start and now (profile repo left out).
    Each node is one day; 100 nodes per repo is plenty outside the profile repo."""
    now = now or datetime.now(LOCAL_TZ)
    data = gql(YEAR_REPOS_Q, {"u": GITHUB_USERNAME,
                              "from": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                              "to": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    out = []
    for item in data["user"]["contributionsCollection"]["commitContributionsByRepository"]:
        repo = item["repository"]
        if repo["nameWithOwner"].lower() == EXCLUDE_REPO:
            continue
        lang = repo.get("primaryLanguage") or {}
        out.append(dict(name=repo["nameWithOwner"].split("/", 1)[1], full=repo["nameWithOwner"],
                        private=repo["isPrivate"], own=repo["owner"]["login"].lower() == GITHUB_USERNAME,
                        lang=lang.get("name") or "", color=lang.get("color"),
                        count=sum(n["commitCount"] for n in item["contributions"]["nodes"])))
    out.sort(key=lambda r: r["count"], reverse=True)
    return out


def fetch_year_repos():
    now = datetime.now(LOCAL_TZ)
    return fetch_repos_since(datetime(now.year, 1, 1, tzinfo=LOCAL_TZ), now), now.year


def fetch_commit_hours(pages=3):
    """Local hour of your most recent commits (commit search: default
    branches only). Used for the night-owl / early-bird badges."""
    hours = []
    for page in range(1, pages + 1):
        q = urllib.parse.quote(f"author:{GITHUB_USERNAME}")
        res = rest(f"https://api.github.com/search/commits?q={q}&sort=author-date&order=desc&per_page=100&page={page}")
        for it in res.get("items", []):
            if it.get("repository", {}).get("full_name", "").lower() == EXCLUDE_REPO:
                continue
            ts = it["commit"]["author"]["date"]
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(LOCAL_TZ)
            hours.append(dt.hour)
        if len(res.get("items", [])) < 100:
            break
    return hours


def search_count(q):
    return rest(f"https://api.github.com/search/issues?q={urllib.parse.quote(q)}&per_page=1").get("total_count", 0)


def safe(fn, default, label):
    try:
        return fn()
    except Exception as e:
        print(f"::warning::{label} alınamadı ({e})")
        return default


# ---------------------------------------------------------------- skyline --

def build_skyline(preset, days, is_day):
    t = dict(THEMES[preset][MODE])
    tl = t["tiles"]
    H = 300
    rnd = random.Random(42)

    weeks = []
    for d, c in days:
        if not weeks or d.weekday() == 6:
            weeks.append([])
        weeks[-1].append((d, c))
    totals = [sum(c for _, c in w) for w in weeks]
    peak = max(totals) or 1

    ground = H - 64
    margin = 40
    step = (W - 2 * margin) / len(weeks)
    bw = step - 3
    px = 3  # window pixel size

    parts = []
    # sky
    if is_day:
        parts.append(f'<rect width="{W}" height="{ground}" fill="url(#sky)"/>')
        parts.append(sprite([".ss.", "ssss", "ssss", ".ss."], {"s": tl[1]}, 300, 30, 8))
        for i, (cy, dur, beg) in enumerate([(52, 70, 0), (90, 95, -40), (40, 120, -80)]):
            c = sprite([".www..", "wwwwww", ".wwww."], {"w": t["text"]}, -90, cy, 7)
            parts.append(f'<g opacity="0.55">{c}<animateTransform attributeName="transform" type="translate" '
                         f'values="0 0;{W + 120} 0" dur="{dur}s" begin="{beg}s" repeatCount="indefinite"/></g>')
    else:
        parts.append(sprite([".mm", "mm.", "mm.", ".mm"], {"m": tl[1]}, 300, 30, 7))
        for i in range(40):
            sx, sy = rnd.uniform(20, W - 20), rnd.uniform(20, ground - 120)
            parts.append(f'<rect x="{sx:.0f}" y="{sy:.0f}" width="2.4" height="2.4" fill="{t["text"]}" opacity="0.5">'
                         f'<animate attributeName="opacity" values="0.15;0.9;0.15" dur="{rnd.uniform(2, 5):.1f}s" '
                         f'begin="{rnd.uniform(0, 3):.1f}s" repeatCount="indefinite"/></rect>')

    parts.append(f'<text x="28" y="36" font-size="11" letter-spacing="2" fill="{t["muted"]}">KOD ŞEHRİ · her bina bir hafta</text>')

    # buildings (rise out of the ground, clipped at street level)
    peak_i = totals.index(peak)
    blds = []
    for i, total in enumerate(totals):
        x = margin + i * step
        if total == 0:
            h = 8
        else:
            h = 16 + math.sqrt(total / peak) * (ground - 84)
        h = round(h / px) * px
        y = ground - h
        body = tl[rnd.randrange(len(tl))]
        b = 0.2 + i * 0.025
        g = [f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h}" fill="{t["tile"]}"/>',
             f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h}" fill="{body}" fill-opacity="{0.30 if is_day else 0.16}"/>',
             f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{px}" fill="{body}" fill-opacity="0.7"/>']
        # windows: 2 columns, every other row
        for wy in range(int(y) + 2 * px, ground - 2 * px, 2 * px):
            for wx in (x + px, x + bw - 2 * px):
                if wx + px > x + bw:
                    continue
                if is_day:
                    g.append(f'<rect x="{wx:.1f}" y="{wy}" width="{px}" height="{px}" fill="{t["text"]}" fill-opacity="0.18"/>')
                elif rnd.random() < 0.45:
                    flick = ""
                    if rnd.random() < 0.12:
                        flick = (f'<animate attributeName="opacity" values="1;1;0.2;1" keyTimes="0;0.7;0.75;1" '
                                 f'dur="{rnd.uniform(4, 9):.1f}s" begin="{rnd.uniform(0, 5):.1f}s" repeatCount="indefinite"/>')
                    g.append(f'<rect x="{wx:.1f}" y="{wy}" width="{px}" height="{px}" fill="{tl[1]}" fill-opacity="0.9">{flick}</rect>')
        if i == peak_i and total:
            ax = x + bw / 2 - 1
            g.append(f'<rect x="{ax:.1f}" y="{y - 14:.1f}" width="2" height="14" fill="{t["muted"]}"/>')
            g.append(f'<rect x="{ax - 1.5:.1f}" y="{y - 18:.1f}" width="5" height="5" fill="#EF4444">'
                     f'<animate attributeName="opacity" values="1;0.15;1" dur="1.2s" repeatCount="indefinite"/></rect>')
        blds.append(f'<g transform="translate(0 {h + 4})"><animateTransform attributeName="transform" type="translate" '
                    f'values="0 {h + 4};0 0" dur="0.7s" begin="{b:.2f}s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.3 1"/>'
                    f'{"".join(g)}</g>')
    parts.append(f'<g clip-path="url(#aboveGround)">{"".join(blds)}</g>')

    # label for the peak week
    if peak:
        lx = margin + peak_i * step + bw / 2
        ph = 16 + (ground - 84)
        anchor = "end" if lx > W - 200 else "start"
        dx = -10 if anchor == "end" else 10
        parts.append(fade(2.0, f'<text x="{lx + dx:.0f}" y="{ground - ph - 6:.0f}" text-anchor="{anchor}" font-size="12" '
                               f'font-weight="700" fill="{t["text"]}">{peak} katkı · en yoğun hafta</text>'))

    # street
    parts.append(f'<rect x="0" y="{ground}" width="{W}" height="4" fill="{t["muted"]}" fill-opacity="0.6"/>')
    parts.append(f'<rect x="0" y="{ground + 4}" width="{W}" height="26" fill="{t["tile"]}"/>')
    for x in range(10, W, 36):
        parts.append(f'<rect x="{x}" y="{ground + 16}" width="16" height="2" fill="{t["muted"]}" fill-opacity="0.5"/>')
    # cars
    car = [".rrrr..", "rrrrrrr", ".k...k."]
    for i, (color, lane, dur, beg, rev) in enumerate([(tl[4], ground + 7, 16, 0, False), (tl[2], ground + 18, 23, -8, True)]):
        rows = [r[::-1] for r in car] if rev else car
        c = sprite(rows, {"r": color, "k": "#111111"}, 0, 0, 3)
        lamp_x = 0 if rev else 18
        if not is_day:
            c += f'<rect x="{lamp_x}" y="3" width="3" height="3" fill="{tl[1]}"/>'
        a, bnd = (W + 40, -40) if rev else (-40, W + 40)
        parts.append(f'<g>{c}<animateTransform attributeName="transform" type="translate" values="{a} {lane};{bnd} {lane}" '
                     f'dur="{dur}s" begin="{beg}s" repeatCount="indefinite"/></g>')

    # month labels under the street
    last_x = -99
    for i, wk in enumerate(weeks):
        m = wk[0][0].month
        if i and m != weeks[i - 1][0][0].month:
            x = margin + i * step
            if x - last_x > 40:
                parts.append(f'<text x="{x:.0f}" y="{ground + 48}" font-size="11" fill="{t["muted"]}">{MONTHS_TR[m - 1]}</text>')
                last_x = x

    sky_top = t["c2"] if is_day else t["bg"]
    return f'''<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-family="{t.get("font", SANS)}">
<defs>
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="{sky_top}" stop-opacity="0.35"/><stop offset="100%" stop-color="{t['bg']}" stop-opacity="0"/>
  </linearGradient>
  <clipPath id="outer"><rect width="{W}" height="{H}" rx="28"/></clipPath>
  <clipPath id="aboveGround"><rect width="{W}" height="{ground}"/></clipPath>
</defs>
<rect width="{W}" height="{H}" rx="28" fill="{t['bg']}"/>
<g clip-path="url(#outer)">
{chr(10).join(parts)}
</g>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="27.5" fill="none" stroke="{t['stroke']}" stroke-opacity="0.08"/>
</svg>
'''


# --------------------------------------------------------------- insights --

def compute_badges(days, langs, repos_year, hours, merged_prs, own_repo_count):
    total = sum(c for _, c in days)
    active = sum(1 for _, c in days if c)
    _, longest = streaks(days)
    best = max((c for _, c in days), default=0)
    weekend = sum(c for d, c in days if d.weekday() >= 5)
    weekend_pct = round(100 * weekend / total) if total else 0
    night = sum(1 for h in hours if h < 5)
    early = sum(1 for h in hours if 5 <= h < 8)
    n_langs = sum(1 for name, pct in langs if name != "Diğer" and pct >= 1)
    team = sum(1 for r in repos_year if not r["own"])

    # (emoji, name, value, goal, unit)
    return [
        ("🔥", "Seri Ustası", longest, 7, "gün seri"),
        ("🏃", "Maratoncu", longest, 30, "gün seri"),
        ("📅", "İstikrarlı", active, 100, "aktif gün"),
        ("💥", "Rekor Gün", best, 25, "katkı / gün"),
        ("🦉", "Gece Kuşu", night, 15, "commit 00–05"),
        ("🌅", "Erkenci", early, 10, "commit 05–08"),
        ("🏖️", "Hafta Sonu", weekend_pct, 20, "%"),
        ("🌍", "Çok Dilli", n_langs, 5, "dil"),
        ("🚀", "İlk Merge", merged_prs, 1, "merge PR"),
        ("🤝", "Takım Oyuncusu", team, 1, "ortak repo"),
        ("📦", "Koleksiyoncu", own_repo_count, 20, "repo"),
        ("🏆", "Bin Katkı", total, 1000, "katkı / yıl"),
    ]


DAYS_SHORT = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def week_summary(days, week_repos):
    last7, prev7 = days[-7:], days[-14:-7]
    cur, prev = sum(c for _, c in last7), sum(c for _, c in prev7)
    delta = None if prev == 0 else round(100 * (cur - prev) / prev)
    langs = {}
    for r in week_repos:
        if r["lang"]:
            langs[r["lang"]] = langs.get(r["lang"], 0) + r["count"]
    best = max(last7, key=lambda x: x[1]) if last7 else None
    return dict(days=last7, total=cur, prev=prev, delta=delta,
                active=sum(1 for _, c in last7 if c), repos=len(week_repos),
                lang=max(langs, key=langs.get) if langs else "—",
                best=best)


def build_insights(preset, repos_year, year, badges, week, theme_name=MODE):
    t = dict(THEMES[preset][theme_name])
    tl = t["tiles"]
    PAD, GAP = 20, 14
    WEEK_H = 128
    H = 330 + WEEK_H + GAP
    w_left = 470
    w_right = W - 2 * PAD - GAP - w_left
    top_y = PAD + WEEK_H + GAP
    th = H - top_y - PAD

    def tile(x, w, label, accent, right="", y=None, h=None):
        y = top_y if y is None else y
        h = th if h is None else h
        return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="20" fill="{t["tile"]}" fill-opacity="{t["tile_op"]}" '
                f'stroke="{t["stroke"]}" stroke-opacity="{t["stroke_op"]}"/>'
                f'<circle cx="{x + 24}" cy="{y + 27}" r="4" fill="{accent}"/>'
                f'<text x="{x + 36}" y="{y + 31}" font-size="11" letter-spacing="2" fill="{t["muted"]}">{label}</text>'
                + (f'<text x="{x + w - 22}" y="{y + 31}" text-anchor="end" font-size="11" fill="{t["muted"]}">{right}</text>' if right else ""))

    parts = []

    # --- this week strip
    wd = week["days"]
    rng = f"{wd[0][0].day} {MONTHS_TR[wd[0][0].month - 1]} – {wd[-1][0].day} {MONTHS_TR[wd[-1][0].month - 1]}" if wd else ""
    parts.append(tile(PAD, W - 2 * PAD, "BU HAFTA", tl[3], rng, PAD, WEEK_H))
    base = PAD + 98
    up = week["delta"] is None or week["delta"] >= 0
    dcol = tl[3] if up else tl[4]
    dtxt = "yeni" if week["delta"] is None and week["total"] else ("—" if week["delta"] is None else f'{"↑" if up else "↓"} %{abs(week["delta"])}')
    parts.append(fade(0.25,
        f'<text x="{PAD + 24}" y="{base - 8}" font-size="40" font-weight="800" fill="{t["text"]}">{week["total"]}</text>'
        f'<text x="{PAD + 24}" y="{base + 14}" font-size="12" fill="{t["muted"]}">katkı · geçen hafta {week["prev"]}</text>'
        f'<rect x="{PAD + 112}" y="{base - 40}" width="{len(dtxt) * 8 + 18}" height="24" rx="12" fill="{dcol}" fill-opacity="0.16"/>'
        f'<text x="{PAD + 121}" y="{base - 23}" font-size="13" font-weight="800" fill="{dcol}">{dtxt}</text>'))
    # 7-day mini bars
    cx0, bar_w, bar_gap, max_h = PAD + 250, 30, 12, 50
    peak = max((c for _, c in wd), default=0) or 1
    for i, (d, c) in enumerate(wd):
        x = cx0 + i * (bar_w + bar_gap)
        h = max(4, max_h * c / peak) if c else 3
        b = 0.35 + i * 0.07
        col = t["c2"] if c == peak and c else t["c1"]
        parts.append(f'<rect x="{x}" y="{base - 3}" width="{bar_w}" height="0" rx="5" fill="{col}" fill-opacity="{0.9 if c else 0.25}">'
                     f'<animate attributeName="height" values="0;{h:.0f}" dur="0.5s" begin="{b:.2f}s" fill="freeze"/>'
                     f'<animate attributeName="y" values="{base - 3};{base - 3 - h:.0f}" dur="0.5s" begin="{b:.2f}s" fill="freeze"/></rect>')
        parts.append(f'<text x="{x + bar_w / 2}" y="{base + 14}" text-anchor="middle" font-size="11" fill="{t["muted"]}">{DAYS_SHORT[d.weekday()]}</text>')
        if c:
            parts.append(fade(b + 0.4, f'<text x="{x + bar_w / 2}" y="{base - 9 - h:.0f}" text-anchor="middle" font-size="10.5" fill="{t["text"]}">{c}</text>'))
    # side stats
    best = week["best"]
    stats = [
        (f'{week["active"]}/7', "aktif gün", tl[0]),
        (str(week["repos"]), "aktif repo", tl[2]),
        (week["lang"], "en çok dil", tl[5]),
        (f"{DAYS_SHORT[best[0].weekday()]} · {best[1]}" if best and best[1] else "—", "en yoğun gün", tl[1]),
    ]
    sx0 = cx0 + 7 * (bar_w + bar_gap) + 20
    sw = (W - PAD - 24 - sx0) / len(stats)
    for i, (val, label, col) in enumerate(stats):
        x = sx0 + i * sw + sw / 2
        parts.append(f'<line x1="{sx0 + i * sw:.0f}" y1="{PAD + 50}" x2="{sx0 + i * sw:.0f}" y2="{PAD + WEEK_H - 18}" stroke="{t["muted"]}" stroke-opacity="0.14"/>')
        parts.append(fade(0.5 + i * 0.08,
            f'<text x="{x:.0f}" y="{base - 10}" text-anchor="middle" font-size="22" font-weight="800" fill="{col}">{esc(clip(val, 12))}</text>'
            f'<text x="{x:.0f}" y="{base + 12}" text-anchor="middle" font-size="12" fill="{t["muted"]}">{label}</text>'))
    # --- this year's repos
    x0 = PAD
    total = sum(r["count"] for r in repos_year) or 1
    parts.append(tile(x0, w_left, f"BU YILIN REPOLARI · {year}", tl[2], f"{len(repos_year)} repo · {total} commit"))
    top = repos_year[:5]
    peak = top[0]["count"] if top else 1
    for i, r in enumerate(top):
        y = top_y + 72 + i * 46
        name = "🔒 gizli repo" if r["private"] else clip(r["name"], 24)
        lang_c = LANG_COLORS.get(r["lang"]) or r.get("color") or t["muted"]
        if t.get("lang_colors") == "theme":
            lang_c = tl[i % len(tl)]
        bar_w = (w_left - 48 - 70) * r["count"] / peak
        b = 0.3 + i * 0.12
        parts.append(fade(b,
            f'<text x="{x0 + 24}" y="{y}" font-size="12" font-weight="800" fill="{t["muted"]}">{i + 1}</text>'
            f'<text x="{x0 + 42}" y="{y}" font-size="14" font-weight="700" fill="{t["text"]}">{esc(name)}</text>'
            f'<text x="{x0 + w_left - 22}" y="{y}" text-anchor="end" font-size="12" fill="{t["muted"]}">'
            f'<tspan fill="{t["text"]}" font-weight="700">{r["count"]}</tspan> commit · %{round(100 * r["count"] / total)}</text>'
            f'<rect x="{x0 + 42}" y="{y + 9}" width="{w_left - 64 - 70 + 70:.0f}" height="6" rx="3" fill="{t["track"]}" fill-opacity="{t["track_op"]}"/>'
            f'<rect x="{x0 + 42}" y="{y + 9}" width="0" height="6" rx="3" fill="{lang_c}">'
            f'<animate attributeName="width" values="0;{max(bar_w, 4):.0f}" dur="0.7s" begin="{b + 0.1:.2f}s" fill="freeze"/></rect>'))
    if not top:
        parts.append(f'<text x="{x0 + w_left / 2}" y="{H / 2}" text-anchor="middle" font-size="13" fill="{t["muted"]}">Bu yıl henüz commit yok</text>')

    # --- badges
    x1 = PAD + w_left + GAP
    unlocked = sum(1 for _, _, v, g, _ in badges if v >= g)
    parts.append(tile(x1, w_right, "BAŞARIMLAR", tl[1], f"{unlocked}/{len(badges)} açıldı"))
    cols, rows = 4, 3
    cw = (w_right - 32) / cols
    ch = (th - 56) / rows
    for i, (emoji, name, val, goal, unit) in enumerate(badges):
        col, row = i % cols, i // cols
        bx = x1 + 16 + col * cw
        by = top_y + 48 + row * ch
        on = val >= goal
        color = tl[i % len(tl)]
        cx, cy = bx + 30, by + ch / 2
        b = 0.4 + i * 0.06
        g = []
        if on:
            g.append(f'<rect x="{cx - 21}" y="{cy - 21}" width="42" height="42" rx="13" fill="{color}" fill-opacity="0.18" stroke="{color}" stroke-opacity="0.7" stroke-width="1.5"/>')
            g.append(f'<text x="{cx}" y="{cy + 7}" text-anchor="middle" font-size="20">{emoji}</text>')
            # shine sweep across the emblem every few seconds
            g.append(f'<rect x="{cx - 21}" y="{cy - 21}" width="10" height="42" fill="#FFFFFF" fill-opacity="0.35" '
                     f'clip-path="url(#em{i})" transform="skewX(-20)" opacity="0">'
                     f'<animate attributeName="x" values="{cx - 40};{cx + 40}" dur="0.8s" begin="{2 + i * 0.35:.2f}s;s{i}.end+5s" id="s{i}"/>'
                     f'<animate attributeName="opacity" values="0;1;0" dur="0.8s" begin="{2 + i * 0.35:.2f}s;s{i}.end+5s"/></rect>')
            shown = f"%{val} hafta sonu" if unit == "%" else f"{val} {unit}"
            sub = f'<text x="{bx + 58}" y="{cy + 15}" font-size="11" fill="{color}">{esc(shown)}</text>'
        else:
            g.append(f'<rect x="{cx - 21}" y="{cy - 21}" width="42" height="42" rx="13" fill="{t["track"]}" fill-opacity="{t["track_op"]}" '
                     f'stroke="{t["muted"]}" stroke-opacity="0.3" stroke-dasharray="3 3"/>')
            g.append(f'<text x="{cx}" y="{cy + 7}" text-anchor="middle" font-size="20" filter="url(#gray)" opacity="0.35">{emoji}</text>')
            pw = cw - 70
            g.append(f'<rect x="{bx + 58}" y="{cy + 8}" width="{pw:.0f}" height="4" rx="2" fill="{t["track"]}" fill-opacity="{t["track_op"]}"/>')
            g.append(f'<rect x="{bx + 58}" y="{cy + 8}" width="{max(pw * val / goal, 2):.0f}" height="4" rx="2" fill="{t["muted"]}"/>')
            sub = f'<text x="{bx + 58}" y="{cy + 24}" font-size="10.5" fill="{t["muted"]}">{val}/{goal}</text>'
        g.append(f'<text x="{bx + 58}" y="{cy - 2}" font-size="12.5" font-weight="700" fill="{t["text"] if on else t["muted"]}">{esc(name)}</text>')
        g.append(sub)
        parts.append(f'<clipPath id="em{i}"><rect x="{cx - 21}" y="{cy - 21}" width="42" height="42" rx="13"/></clipPath>')
        parts.append(fade(b, "".join(g)))

    return f'''<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-family="{t.get("font", SANS)}">
<defs>
  <filter id="gray"><feColorMatrix type="saturate" values="0"/></filter>
  <radialGradient id="g1"><stop offset="0%" stop-color="{t['c1']}" stop-opacity="{t['glow_op']}"/><stop offset="100%" stop-color="{t['c1']}" stop-opacity="0"/></radialGradient>
  <radialGradient id="g2"><stop offset="0%" stop-color="{t['c3']}" stop-opacity="{t['glow_op']}"/><stop offset="100%" stop-color="{t['c3']}" stop-opacity="0"/></radialGradient>
  <clipPath id="outer"><rect width="{W}" height="{H}" rx="28"/></clipPath>
</defs>
<rect width="{W}" height="{H}" rx="28" fill="{t['bg']}"/>
<g clip-path="url(#outer)">
  <circle cx="160" cy="{H}" r="320" fill="url(#g1)"/>
  <circle cx="{W - 200}" cy="0" r="320" fill="url(#g2)"/>
{chr(10).join(parts)}
</g>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="27.5" fill="none" stroke="{t['stroke']}" stroke-opacity="0.06"/>
</svg>
'''


def own_repo_count():
    pat = os.environ.get("GH_PAT")
    if pat:
        repos = rest("https://api.github.com/user/repos?affiliation=owner&per_page=100&visibility=all")
    else:
        repos = rest(f"https://api.github.com/users/{GITHUB_USERNAME}/repos?type=owner&per_page=100")
    return sum(1 for r in repos if not r.get("fork"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--time", default="auto", choices=["auto", "day", "night"])
    args = ap.parse_args()
    is_day = is_daytime() if args.time == "auto" else args.time == "day"
    preset = THEME_DAY if is_day else THEME_NIGHT

    try:
        days, _ = fetch_calendar()
    except Exception as e:
        print(f"::warning::Katkı takvimi alınamadı ({e}) — skyline/insights korunuyor")
        return
    (OUT_DIR / "skyline.svg").write_text(build_skyline(preset, days, is_day), encoding="utf-8")

    repos_year, year = safe(fetch_year_repos, ([], datetime.now(LOCAL_TZ).year), "Yıllık repo verisi")
    hours = safe(fetch_commit_hours, [], "Commit saatleri")
    merged = safe(lambda: search_count(f"author:{GITHUB_USERNAME} type:pr is:merged"), 0, "PR sayısı")
    n_repos = safe(own_repo_count, 0, "Repo sayısı")
    langs = top_languages(fetch_language_totals()[0])
    badges = compute_badges(days, langs, repos_year, hours, merged, n_repos)
    week_repos = safe(lambda: fetch_repos_since(datetime.now(LOCAL_TZ) - timedelta(days=7)), [], "Haftalık repo verisi")
    week = week_summary(days, week_repos)
    (OUT_DIR / "insights.svg").write_text(build_insights(preset, repos_year, year, badges, week), encoding="utf-8")
    print(f"wrote skyline.svg + insights.svg :: theme={preset}, week={week['total']} (prev {week['prev']}), {len(repos_year)} repos this year, "
          f"{sum(1 for b in badges if b[2] >= b[3])}/{len(badges)} badges, {len(hours)} commit times")


if __name__ == "__main__":
    main()
