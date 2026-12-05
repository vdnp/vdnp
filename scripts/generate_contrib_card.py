#!/usr/bin/env python3
"""Generate contrib.svg: a self-made contribution calendar (last year) with
total / current streak / longest streak / busiest day, styled like the bento
card and following the same day/night theme.

Commits to the profile repo itself (vdnp/vdnp) are subtracted: the README
bot commits there every few hours and would otherwise fake a daily streak.

Needs a token for GraphQL: GH_PAT (preferred — sees private contributions)
or the Actions GITHUB_TOKEN.

Run manually:  python scripts/generate_contrib_card.py [--time day|night]
Run by CI:     see .github/workflows/dynamic-readme.yml
"""
import argparse
import json
import os
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from generate_bento_card import THEMES, THEME_DAY, THEME_NIGHT, MODE, SANS, esc, fade, is_daytime, sprite

OUT_DIR = Path(__file__).resolve().parent.parent
GITHUB_USERNAME = "vdnp"
EXCLUDE_REPO = f"{GITHUB_USERNAME}/{GITHUB_USERNAME}"

MONTHS_TR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
WEEKDAYS_TR = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"]


def gql(query, variables):
    tok = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN")
    if not tok:
        raise RuntimeError("token yok")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json",
                 "User-Agent": "vdnp-readme-bot"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        body = json.loads(r.read())
    if body.get("errors"):
        raise RuntimeError(body["errors"][0].get("message"))
    return body["data"]


CAL_Q = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
  weeks{contributionDays{date contributionCount}}}}}}"""

# per-repo commit days; queried in ≤ 92-day windows so 100 nodes always fit
REPO_Q = """query($u:String!,$from:DateTime!,$to:DateTime!){user(login:$u){
  contributionsCollection(from:$from,to:$to){commitContributionsByRepository(maxRepositories:100){
    repository{nameWithOwner} contributions(first:100){nodes{occurredAt commitCount}}}}}}"""


def fetch_calendar():
    weeks = gql(CAL_Q, {"u": GITHUB_USERNAME})["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [(date.fromisoformat(d["date"]), d["contributionCount"]) for w in weeks for d in w["contributionDays"]]
    start, end = days[0][0], days[-1][0]

    excluded = {}
    win_start = start
    while win_start <= end:
        win_end = min(win_start + timedelta(days=91), end)
        data = gql(REPO_Q, {"u": GITHUB_USERNAME,
                            "from": f"{win_start.isoformat()}T00:00:00Z",
                            "to": f"{win_end.isoformat()}T23:59:59Z"})
        for repo in data["user"]["contributionsCollection"]["commitContributionsByRepository"]:
            if repo["repository"]["nameWithOwner"].lower() != EXCLUDE_REPO:
                continue
            for n in repo["contributions"]["nodes"]:
                d = date.fromisoformat(n["occurredAt"][:10])
                excluded[d] = excluded.get(d, 0) + n["commitCount"]
        win_start = win_end + timedelta(days=1)

    adjusted = [(d, max(c - excluded.get(d, 0), 0)) for d, c in days]
    return adjusted, sum(excluded.values())


def streaks(days):
    counts = [c for _, c in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    # current streak: today may still be empty, so count back from yesterday then
    i = len(counts) - 1
    if counts and counts[i] == 0:
        i -= 1
    current = 0
    while i >= 0 and counts[i]:
        current += 1
        i -= 1
    return current, longest


# small flying macaw (facing right) — the bento card's parrot, mid-flight
PARROT_PAL = {"R": "#EF4444", "Y": "#FACC15", "B": "#3B82F6", "T": "#2563EB",
              "b": "#F5F5F4", "d": "#44403C", "w": "#FFFFFF", "k": "#111111"}
PARROT_UP = [
    ".BB.......",
    ".BBB..RRR.",
    "..BBRRRwkb",
    "TTRRRRRRbb",
    "TT.YYRRR.d",
    "T..YY.....",
    "..........",
]
PARROT_DOWN = [
    "..........",
    "......RRR.",
    "...RRRRwkb",
    "TTRRRRRRbb",
    "TT.BBRRR.d",
    "T..BBB....",
    ".....BB...",
]
FLY_CYCLE = 12.0      # seconds per loop
FLY_SHARE = 0.7       # part of the loop spent crossing; the rest it's off-card
FLY_START = 1.6       # wait for the calendar's fade-in first


def flying_parrot(gx, grid_w, y, step, n_weeks, t):
    """Parrot crossing the card + a column highlight that trails it."""
    p = 4
    x0, x1 = gx - 60, gx + grid_w + 30
    out = []
    # column glow, timed to the moment the parrot passes each week
    for wi in range(n_weeks):
        cx = gx + wi * step + step / 2
        k = FLY_SHARE * (cx - x0 - 15) / (x1 - x0)
        k0, k1, k2 = max(k - 0.01, 0.0001), k + 0.005, min(k + 0.05, 0.9999)
        out.append(f'<rect x="{gx + wi * step - 2:.0f}" y="{y + 51}" width="{step:.0f}" height="{7 * step + 2}" rx="5" '
                   f'fill="{t["c2"]}" opacity="0"><animate attributeName="opacity" '
                   f'keyTimes="0;{k0:.4f};{k1:.4f};{k2:.4f};1" values="0;0;0.22;0;0" '
                   f'dur="{FLY_CYCLE}s" begin="{FLY_START}s" repeatCount="indefinite"/></rect>')
    up = sprite(PARROT_UP, PARROT_PAL, 0, 0, p)
    down = sprite(PARROT_DOWN, PARROT_PAL, 0, 0, p)
    bob = ";".join(f"{x0 + (x1 - x0) * i / 8:.0f} {y + (3 if i % 2 else 0)}" for i in range(9))
    kt = ";".join(f"{FLY_SHARE * i / 8:.4f}" for i in range(9))
    out.append(
        f'<g transform="translate({x0} {y})">'
        f'<animateTransform attributeName="transform" type="translate" values="{bob};{x1} {y}" '
        f'keyTimes="{kt};1" dur="{FLY_CYCLE}s" begin="{FLY_START}s" repeatCount="indefinite"/>'
        f'<g>{up}<animate attributeName="opacity" values="1;0" calcMode="discrete" dur="0.36s" repeatCount="indefinite"/></g>'
        f'<g opacity="0">{down}<animate attributeName="opacity" values="0;1" calcMode="discrete" dur="0.36s" repeatCount="indefinite"/></g>'
        f'</g>'
    )
    return out


def fmt_date(d):
    return f"{d.day} {MONTHS_TR[d.month - 1]}"


def build_svg(preset, days, removed):
    t = dict(THEMES[preset][MODE])
    W, PAD = 1180, 20
    cell, gap = 15, 4
    step = cell + gap

    weeks = []
    for d, c in days:
        if not weeks or d.weekday() == 6:      # GitHub weeks start on Sunday
            weeks.append([])
        weeks[-1].append((d, c))

    total = sum(c for _, c in days)
    current, longest = streaks(days)
    best_d, best_c = max(days, key=lambda x: x[1]) if days else (None, 0)
    by_wd = [0] * 7
    for d, c in days:
        by_wd[(d.weekday() + 1) % 7] += c
    top_wd = WEEKDAYS_TR[by_wd.index(max(by_wd))] if total else "—"

    nz = sorted(c for _, c in days if c)
    qs = [nz[int(len(nz) * q)] for q in (0.25, 0.5, 0.75)] if nz else [1, 1, 1]

    def level(c):
        return 0 if c == 0 else 1 + sum(c >= q for q in qs)

    def cell_style(lv):
        if lv == 0:
            return t["track"], float(t["track_op"]) * 1.5
        return (t["c1"] if lv < 4 else t["c2"]), (0.30, 0.52, 0.76, 1.0)[lv - 1]

    stats = [
        (f"{total:,}".replace(",", "."), "katkı · son 1 yıl", t["tiles"][0]),
        (f"{current} gün", "şu anki seri", t["tiles"][3]),
        (f"{longest} gün", "en uzun seri", t["tiles"][1]),
        (f"{best_c}", f"en yoğun gün · {fmt_date(best_d)}" if best_d else "en yoğun gün", t["tiles"][4]),
        (top_wd, "en aktif gün", t["tiles"][2]),
    ]

    grid_w = len(weeks) * step - gap
    gx = (W - grid_w) / 2 + 14
    sy = 62                              # stats row baseline area
    gy = 176                             # grid top
    H = gy + 7 * step + 58

    parts = []
    col_w = (W - 2 * PAD - 40) / len(stats)
    for i, (val, label, color) in enumerate(stats):
        cx = PAD + 20 + col_w * i + col_w / 2
        parts.append(fade(0.25 + i * 0.08,
                          f'<text x="{cx:.0f}" y="{sy + 34}" text-anchor="middle" font-size="26" font-weight="800" fill="{color}">{esc(val)}</text>'
                          f'<text x="{cx:.0f}" y="{sy + 56}" text-anchor="middle" font-size="12.5" fill="{t["muted"]}">{esc(label)}</text>'))
        if i:
            lx = PAD + 20 + col_w * i
            parts.append(f'<line x1="{lx:.0f}" y1="{sy + 8}" x2="{lx:.0f}" y2="{sy + 62}" stroke="{t["muted"]}" stroke-opacity="0.14"/>')

    # month labels when the month changes (skip if too close to the last one)
    last_x = -99
    for wi, wk in enumerate(weeks):
        d0 = wk[0][0]
        if wi == 0 or d0.month != weeks[wi - 1][0][0].month:
            # a partial first month gives way to the next month's label
            if wi == 0 and any(w[0][0].month != d0.month for w in weeks[1:3]):
                continue
            x = gx + wi * step
            if x - last_x > 34 and wi < len(weeks) - 1:
                parts.append(f'<text x="{x:.0f}" y="{gy - 10}" font-size="11.5" fill="{t["muted"]}">{MONTHS_TR[d0.month - 1]}</text>')
                last_x = x
    for row, name in ((1, "Pzt"), (3, "Çar"), (5, "Cum")):
        parts.append(f'<text x="{gx - 10:.0f}" y="{gy + row * step + 12}" text-anchor="end" font-size="11" fill="{t["muted"]}">{name}</text>')

    for wi, wk in enumerate(weeks):
        for d, c in wk:
            row = (d.weekday() + 1) % 7
            fill, op = cell_style(level(c))
            b = 0.4 + (wi + row) * 0.012
            parts.append(f'<rect x="{gx + wi * step:.0f}" y="{gy + row * step}" width="{cell}" height="{cell}" rx="3.5" '
                         f'fill="{fill}" fill-opacity="{op:.2f}" opacity="0"><title>{fmt_date(d)} {d.year}: {c}</title>'
                         f'<animate attributeName="opacity" values="0;1" dur="0.3s" begin="{b:.2f}s" fill="freeze"/></rect>')

    # pulsing ring on the busiest day
    if best_d and best_c:
        for wi, wk in enumerate(weeks):
            if any(d == best_d for d, _ in wk):
                bx = gx + wi * step
                by = gy + ((best_d.weekday() + 1) % 7) * step
                parts.append(f'<rect x="{bx - 3}" y="{by - 3}" width="{cell + 6}" height="{cell + 6}" rx="6" fill="none" '
                             f'stroke="{t["tiles"][4]}" stroke-width="2" opacity="0">'
                             f'<animate attributeName="opacity" values="0;1;0" dur="1.8s" begin="1.6s" repeatCount="indefinite"/>'
                             f'<animate attributeName="stroke-width" values="1;3;1" dur="1.8s" begin="1.6s" repeatCount="indefinite"/></rect>')
                break

    # the parrot flies just above the month labels
    parts += flying_parrot(gx, grid_w, gy - 54, step, len(weeks), t)

    ly = gy + 7 * step + 24
    lx = gx + grid_w - 5 * (cell + 3) - 30
    parts.append(f'<text x="{lx - 8:.0f}" y="{ly + 11}" text-anchor="end" font-size="11.5" fill="{t["muted"]}">Az</text>')
    for lv in range(5):
        fill, op = cell_style(lv)
        parts.append(f'<rect x="{lx + lv * (cell + 3):.0f}" y="{ly}" width="{cell}" height="{cell}" rx="3.5" fill="{fill}" fill-opacity="{op:.2f}"/>')
    parts.append(f'<text x="{lx + 5 * (cell + 3) + 6:.0f}" y="{ly + 11}" font-size="11.5" fill="{t["muted"]}">Çok</text>')
    note = f"profil reposu ({EXCLUDE_REPO}) commit'leri hariç · {removed} commit" if removed else ""
    parts.append(f'<text x="{gx:.0f}" y="{ly + 11}" font-size="11.5" fill="{t["muted"]}">{esc(note)}</text>')

    return f'''<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-family="{t.get("font", SANS)}">
<defs>
  <radialGradient id="g1"><stop offset="0%" stop-color="{t['c1']}" stop-opacity="{t['glow_op']}"/><stop offset="100%" stop-color="{t['c1']}" stop-opacity="0"/></radialGradient>
  <radialGradient id="g2"><stop offset="0%" stop-color="{t['c2']}" stop-opacity="{t['glow_op']}"/><stop offset="100%" stop-color="{t['c2']}" stop-opacity="0"/></radialGradient>
  <linearGradient id="shimmer" gradientUnits="userSpaceOnUse" x1="-400" y1="0" x2="0" y2="{H}">
    <stop offset="0%" stop-color="{t['c1']}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{t['c2']}" stop-opacity="0.9"/>
    <stop offset="100%" stop-color="{t['c3']}" stop-opacity="0"/>
    <animateTransform attributeName="gradientTransform" type="translate" values="0 0;{W + 400} 0;0 0" dur="9s" repeatCount="indefinite"/>
  </linearGradient>
  <clipPath id="outer"><rect width="{W}" height="{H}" rx="28"/></clipPath>
</defs>
<rect width="{W}" height="{H}" rx="28" fill="{t['bg']}"/>
<g clip-path="url(#outer)">
  <circle cx="180" cy="40" r="320" fill="url(#g1)"/>
  <circle cx="{W - 180}" cy="{H}" r="340" fill="url(#g2)"/>
  <rect x="{PAD}" y="{PAD}" width="{W - 2 * PAD}" height="{H - 2 * PAD}" rx="20" fill="{t['tile']}" fill-opacity="{t['tile_op']}" stroke="{t['stroke']}" stroke-opacity="{t['stroke_op']}"/>
  <rect x="{PAD}" y="{PAD}" width="{W - 2 * PAD}" height="{H - 2 * PAD}" rx="20" fill="none" stroke="url(#shimmer)" stroke-width="1.3"/>
  <circle cx="{PAD + 24}" cy="{PAD + 27}" r="4" fill="{t['c2']}"/>
  <text x="{PAD + 36}" y="{PAD + 31}" font-size="11" letter-spacing="2" fill="{t['muted']}">KATKI TAKVİMİ</text>
{chr(10).join("  " + s for s in parts)}
</g>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="27.5" fill="none" stroke="{t['stroke']}" stroke-opacity="0.06"/>
</svg>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--time", default="auto", choices=["auto", "day", "night"])
    args = ap.parse_args()
    is_day = is_daytime() if args.time == "auto" else args.time == "day"
    preset = THEME_DAY if is_day else THEME_NIGHT
    out_path = OUT_DIR / "contrib.svg"
    try:
        days, removed = fetch_calendar()
    except Exception as e:
        # keep the last good card rather than overwriting it with an empty one
        print(f"::warning::Katkı takvimi alınamadı ({e}) — mevcut contrib.svg korunuyor")
        return
    out_path.write_text(build_svg(preset, days, removed), encoding="utf-8")
    cur, lng = streaks(days)
    print(f"wrote {out_path} :: {sum(c for _, c in days)} contributions, streak {cur}/{lng}, "
          f"{removed} profile-repo commits excluded, theme={preset}")


if __name__ == "__main__":
    main()
