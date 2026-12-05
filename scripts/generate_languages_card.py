#!/usr/bin/env python3
"""Generate a 'language breakdown' SVG card (dark + light): a stacked bar +
legend showing the real byte-weighted language mix across all of the user's
public, non-fork repos (GitHub's own /languages endpoint per repo, summed).

Run manually:  python scripts/generate_languages_card.py
Run by CI:     see .github/workflows/dynamic-readme.yml
"""
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from theme import ACCENTS

GITHUB_USERNAME = "vdnp"
OUT_DIR = Path(__file__).resolve().parent.parent
MAX_LANGS = 7
# Half-width card, shown side by side with the "working on" card in
# README.md — both use the same size so the two line up.
CARD_W, CARD_H = 580, 248


# GitHub linguist-style colors for common languages; unknown languages fall
# back to a neutral grey so the bar never breaks.
LANG_COLORS = {
    "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "Python": "#3572A5",
    "C#": "#178600", "HTML": "#e34c26", "CSS": "#563d7c", "SCSS": "#c6538c",
    "Java": "#b07219", "Go": "#00ADD8", "Rust": "#dea584", "PHP": "#4F5D95",
    "Ruby": "#701516", "Swift": "#F05138", "Kotlin": "#A97BFF", "C++": "#f34b7d",
    "C": "#555555", "Shell": "#89e051", "Dockerfile": "#384d54", "Vue": "#41b883",
    "Dart": "#00B4AB", "EJS": "#a91e50",
}


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def api_headers(token=None):
    h = {"User-Agent": "vdnp-readme-bot", "Accept": "application/vnd.github+json"}
    tok = token or os.environ.get("GITHUB_TOKEN")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def get_json(url, token=None):
    req = urllib.request.Request(url, headers=api_headers(token))
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))


def _fetch_language_totals(pat):
    if pat:
        repos = get_json(
            "https://api.github.com/user/repos?affiliation=owner&per_page=100&visibility=all",
            token=pat,
        )
    else:
        repos = get_json(
            f"https://api.github.com/users/{GITHUB_USERNAME}/repos?type=owner&per_page=100"
        )
    totals = {}
    for repo in repos:
        if repo.get("fork") or repo.get("archived") or repo.get("size", 0) == 0:
            continue
        try:
            langs = get_json(repo["languages_url"], token=pat)
        except Exception:
            continue
        for lang, byte_count in langs.items():
            totals[lang] = totals.get(lang, 0) + byte_count
    return totals


def fetch_language_totals():
    # Optional personal token (repo scope, own account only) — if set, we
    # also sum languages across private repos. Never used for the activity
    # feed, so no private push timing ever leaks.
    # An expired/revoked PAT falls back to public repos instead of an empty card.
    pat = os.environ.get("GH_PAT")
    if pat:
        try:
            totals = _fetch_language_totals(pat)
            if totals:
                return totals, True
        except Exception as e:
            print(f"::warning::GH_PAT ile dil verisi alınamadı ({e}) — token süresi dolmuş olabilir, public repolara dönülüyor")
    try:
        return _fetch_language_totals(None), False
    except Exception as e:
        print(f"::warning::Dil verisi alınamadı ({e})")
        return {}, False


def top_languages(totals):
    if not totals:
        return []
    total_bytes = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    top = ranked[:MAX_LANGS]
    other_bytes = sum(v for _, v in ranked[MAX_LANGS:])
    result = [(name, bytes_ / total_bytes * 100) for name, bytes_ in top]
    other_pct = other_bytes / total_bytes * 100
    if other_pct >= 0.1:  # don't show a "0.0%" row
        result.append(("Diğer", other_pct))
    return result


THEMES = {
    "dark": dict(bg="#030712", panel="#0F172A", panel_op="0.55", text="#F8FAFC", muted="#94A3B8",
                 c1="#7C3AED", c2="#22D3EE", c3="#10B981",
                 outer_stroke="#FFFFFF", outer_op="0.06", panel_stroke="#FFFFFF", panel_stroke_op="0.08",
                 track="#FFFFFF", track_op="0.06", other_color="#475569"),
    "light": dict(bg="#FFFFFF", panel="#F8FAFC", panel_op="0.8", text="#0F172A", muted="#475569",
                  c1="#2563EB", c2="#06B6D4", c3="#10B981",
                  outer_stroke="#0F172A", outer_op="0.06", panel_stroke="#0F172A", panel_stroke_op="0.08",
                  track="#0F172A", track_op="0.05", other_color="#94A3B8"),
}


def build_svg(theme_name, langs, include_private=False):
    t = dict(THEMES[theme_name])
    t.update(ACCENTS[theme_name])
    w, h = CARD_W, CARD_H
    bar_x, bar_y, bar_w, bar_h = 42, 64, w - 84, 14

    if not langs:
        body = (
            f'  <text x="{w/2}" y="{h/2 + 4}" text-anchor="middle" font-size="13" '
            f'fill="{t["muted"]}">Dil istatistikleri güncelleniyor…</text>'
        )
    else:
        segments = []
        legend = []
        x = bar_x
        cols = 2
        col_w = bar_w / cols
        for i, (name, pct) in enumerate(langs):
            seg_w = bar_w * (pct / 100)
            color = LANG_COLORS.get(name, t["other_color"])
            begin = 0.2 + i * 0.12
            segments.append(
                f'    <rect x="{x:.1f}" y="{bar_y}" width="0" height="{bar_h}" fill="{color}">'
                f'<animate attributeName="width" values="0;{seg_w:.1f}" dur="0.6s" begin="{begin:.2f}s" fill="freeze"/></rect>'
            )
            x += seg_w

            col = i // 4          # fill the left column first, then the right
            row = i % 4
            lx = bar_x + col * col_w
            ly = bar_y + bar_h + 40 + row * 32
            rx = lx + col_w - 24  # right edge of this column's mini bar
            mini_w = (col_w - 24 - 18) * (pct / 100)
            legend.append(
                f'  <g opacity="0"><animate attributeName="opacity" values="0;1" dur="0.4s" begin="{begin + 0.15:.2f}s" fill="freeze"/>\n'
                f'    <circle cx="{lx + 5:.1f}" cy="{ly - 5}" r="5" fill="{color}"/>\n'
                f'    <text x="{lx + 18:.1f}" y="{ly}" font-size="13" font-weight="600" fill="{t["text"]}">{esc(name)}</text>\n'
                f'    <text x="{rx:.1f}" y="{ly}" text-anchor="end" font-size="12.5" fill="{t["muted"]}">{pct:.1f}%</text>\n'
                f'    <rect x="{lx + 18:.1f}" y="{ly + 7}" width="{col_w - 42:.1f}" height="3" rx="1.5" fill="{t["track"]}" fill-opacity="{t["track_op"]}"/>\n'
                f'    <rect x="{lx + 18:.1f}" y="{ly + 7}" width="0" height="3" rx="1.5" fill="{color}">'
                f'<animate attributeName="width" values="0;{max(mini_w, 2):.1f}" dur="0.7s" begin="{begin + 0.2:.2f}s" fill="freeze"/></rect>\n'
                '  </g>'
            )
        body = (
            f'  <clipPath id="barClip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="7"/></clipPath>\n'
            f'  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="7" fill="{t["track"]}" fill-opacity="{t["track_op"]}"/>\n'
            f'  <g clip-path="url(#barClip)">\n' + "\n".join(segments) + "\n  </g>\n"
            + "\n".join(legend)
        )

    return f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="'Segoe UI','Helvetica Neue',Arial,sans-serif">
<defs>
  <clipPath id="cardClip"><rect x="0" y="0" width="{w}" height="{h}" rx="24"/></clipPath>
  <linearGradient id="accentGrad" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="{t['c1']}"><animate attributeName="stop-color" values="{t['c1']};{t['c2']};{t['c3']};{t['c1']}" dur="8s" repeatCount="indefinite"/></stop>
    <stop offset="50%" stop-color="{t['c2']}"><animate attributeName="stop-color" values="{t['c2']};{t['c3']};{t['c1']};{t['c2']}" dur="8s" repeatCount="indefinite"/></stop>
    <stop offset="100%" stop-color="{t['c3']}"><animate attributeName="stop-color" values="{t['c3']};{t['c1']};{t['c2']};{t['c3']}" dur="8s" repeatCount="indefinite"/></stop>
  </linearGradient>
  <linearGradient id="borderShimmer" gradientUnits="userSpaceOnUse" x1="-300" y1="0" x2="100" y2="0">
    <stop offset="0%" stop-color="{t['c1']}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{t['c2']}" stop-opacity="0.9"/>
    <stop offset="100%" stop-color="{t['c3']}" stop-opacity="0"/>
    <animateTransform attributeName="gradientTransform" type="translate" values="0 0;{w + 300} 0;0 0" dur="7s" repeatCount="indefinite"/>
  </linearGradient>
</defs>
<rect width="{w}" height="{h}" rx="24" fill="{t['bg']}"/>
<g clip-path="url(#cardClip)">
  <rect x="12" y="12" width="{w - 24}" height="{h - 24}" rx="18" fill="{t['panel']}" fill-opacity="{t['panel_op']}" stroke="{t['panel_stroke']}" stroke-opacity="{t['panel_stroke_op']}" stroke-width="1"/>
  <rect x="12" y="12" width="{w - 24}" height="{h - 24}" rx="18" fill="none" stroke="url(#borderShimmer)" stroke-width="1.4"/>
  <text x="42" y="40" font-size="11" letter-spacing="2" fill="{t['muted']}">DİL DAĞILIMI</text>
  <text x="{w - 42}" y="40" text-anchor="end" font-size="11" fill="{t['muted']}">{"public + private" if include_private else "public repolar"}</text>
{body}
</g>
<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="23" fill="none" stroke="{t['outer_stroke']}" stroke-opacity="{t['outer_op']}"/>
</svg>
'''


def main():
    totals, include_private = fetch_language_totals()
    langs = top_languages(totals)
    for theme in ("dark", "light"):
        svg = build_svg(theme, langs, include_private)
        out_path = OUT_DIR / f"langs-{theme}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"wrote {out_path} ({len(langs)} languages, private={include_private})")


if __name__ == "__main__":
    main()
