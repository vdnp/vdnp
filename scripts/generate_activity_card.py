#!/usr/bin/env python3
"""Generate a 'live GitHub activity' SVG card (dark + light) in the same
visual language as the profile hero banner, using only SMIL animations.

Pulls the last few PUBLIC events for GITHUB_USERNAME from the GitHub REST
API (no auth needed for public data — the Actions runner's default
GITHUB_TOKEN is used automatically if present, just to raise the rate
limit). Falls back to a small static list if the API is unreachable so the
workflow never breaks.

Run manually:  python scripts/generate_activity_card.py
Run by CI:     see .github/workflows/dynamic-readme.yml
"""
import html
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from theme import ACCENTS

GITHUB_USERNAME = "vdnp"
OUT_DIR = Path(__file__).resolve().parent.parent
MAX_EVENTS = 5


FALLBACK_EVENTS = [
    ("push", "React Native + Django ile filo yönetim platformu üzerinde çalışıyor", ""),
    ("focus", "Şu anki odak: Fleet Management & B2B2C", ""),
    ("build", "vdnp/vdnp profilini güncel tutuyor", ""),
]


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def relative_time(iso_str):
    try:
        dt = datetime.strptime(iso_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except Exception:
        return ""
    delta = datetime.now(timezone.utc) - dt
    seconds = int(delta.total_seconds())
    if seconds < 3600:
        return f"{max(seconds // 60, 1)}dk önce"
    if seconds < 86400:
        return f"{seconds // 3600}sa önce"
    if seconds < 86400 * 30:
        return f"{seconds // 86400}g önce"
    return dt.strftime("%d.%m.%Y")


PRIVATE_LABEL = "gizli repo"


def describe(event, private_repos):
    kind = event.get("type", "")
    repo = event.get("repo", {}).get("name", "")
    is_priv = repo in private_repos
    display_repo = PRIVATE_LABEL if is_priv else repo
    payload = event.get("payload", {})
    ts = relative_time(event.get("created_at", ""))

    if kind == "PushEvent":
        # GitHub's events API no longer ships the commit list / size, so the
        # count is only shown when present; otherwise just name the branch.
        n = payload.get("size") or len(payload.get("commits", []) or [])
        branch = (payload.get("ref") or "").removeprefix("refs/heads/")
        what = f"{n} commit push edildi" if n else "push edildi"
        where = display_repo if (is_priv or not branch) else f"{repo} ({branch})"
        return "push", f"{what} → {where}", ts
    if kind == "PullRequestEvent":
        action = payload.get("action", "opened")
        pr = payload.get("pull_request", {})
        if action == "closed" and pr.get("merged"):
            action = "merged"
        verb = {
            "opened": "PR açıldı", "closed": "PR kapatıldı", "reopened": "PR yeniden açıldı",
            "merged": "PR merge edildi",
        }.get(action, f"PR {action}")
        if is_priv:
            return "pr", f"{verb} → {display_repo}", ts
        title = (pr.get("title") or "")[:42]
        number = payload.get("number") or pr.get("number")
        label = f"{verb}: {title}" if title else (f"{verb} #{number}" if number else verb)
        return "pr", f"{label} → {repo}", ts
    if kind == "WatchEvent":
        return "star", f"yıldızlandı → {display_repo}", ts
    if kind == "CreateEvent":
        ref_type = payload.get("ref_type", "repo")
        return "create", f"yeni {ref_type} oluşturuldu → {display_repo}", ts
    if kind == "IssuesEvent":
        action = payload.get("action", "opened")
        if is_priv:
            return "issue", f"issue {action} → {display_repo}", ts
        title = (payload.get("issue", {}).get("title") or "")[:42]
        label = f"issue {action}: {title}" if title else f"issue {action}"
        return "issue", f"{label} → {repo}", ts
    if kind == "ForkEvent":
        return "fork", f"fork edildi → {display_repo}", ts
    if kind == "ReleaseEvent":
        tag = payload.get("release", {}).get("tag_name", "") if not is_priv else ""
        label = f"{tag} yayınlandı" if tag else "yeni sürüm yayınlandı"
        return "release", f"{label} → {display_repo}", ts
    return None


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


def fetch_private_repo_names(pat):
    """Names of the user's own private repos, used only to mask them in the
    feed (never to reveal what was pushed — just that *a* private push
    happened)."""
    try:
        repos = get_json(
            "https://api.github.com/user/repos?affiliation=owner&per_page=100&visibility=all",
            token=pat,
        )
        return {r["full_name"] for r in repos if r.get("private")}
    except Exception:
        return set()


def _fetch_events(pat):
    if pat:
        # Authenticated as the user themselves: /events (no /public
        # suffix) includes their private-repo activity too.
        events = get_json(f"https://api.github.com/users/{GITHUB_USERNAME}/events?per_page=30", token=pat)
        private_repos = fetch_private_repo_names(pat)
    else:
        events = get_json(f"https://api.github.com/users/{GITHUB_USERNAME}/events/public?per_page=30")
        private_repos = set()

    out = []
    for e in events:
        desc = describe(e, private_repos)
        if desc:
            out.append(desc)
        if len(out) >= MAX_EVENTS:
            break
    return out


def fetch_events():
    # An expired/revoked PAT falls back to public events instead of the
    # static placeholder list, and leaves a warning on the Actions run.
    pat = os.environ.get("GH_PAT")
    if pat:
        try:
            out = _fetch_events(pat)
            if out:
                return out
        except Exception as e:
            print(f"::warning::GH_PAT ile aktivite alınamadı ({e}) — token süresi dolmuş olabilir, public event'lere dönülüyor")
    try:
        out = _fetch_events(None)
        if out:
            return out
    except Exception as e:
        print(f"::warning::Aktivite alınamadı ({e})")
    return FALLBACK_EVENTS


# Each event type has its own color + short tag (GitHub-ish: pushes green,
# PRs purple, stars yellow …) so the feed isn't one flat hue.
KIND_STYLE = {
    # kind: (tag, dark color, light color)
    "push":    ("PUSH",    "#34D399", "#059669"),
    "pr":      ("PR",      "#A78BFA", "#7C3AED"),
    "star":    ("STAR",    "#FBBF24", "#D97706"),
    "create":  ("NEW",     "#38BDF8", "#0284C7"),
    "issue":   ("ISSUE",   "#FB7185", "#E11D48"),
    "fork":    ("FORK",    "#FB923C", "#EA580C"),
    "release": ("RELEASE", "#F472B6", "#DB2777"),
    "focus":   ("FOCUS",   "#38BDF8", "#0284C7"),
    "build":   ("BUILD",   "#34D399", "#059669"),
}

THEMES = {
    "dark": dict(
        bg="#030712", panel="#0F172A", panel_op="0.55", text="#F8FAFC", muted="#94A3B8",
        c1="#7C3AED", c2="#22D3EE", c3="#10B981",
        outer_stroke="#FFFFFF", outer_op="0.06",
        panel_stroke="#FFFFFF", panel_stroke_op="0.08",
    ),
    "light": dict(
        bg="#FFFFFF", panel="#F8FAFC", panel_op="0.8", text="#0F172A", muted="#475569",
        c1="#2563EB", c2="#06B6D4", c3="#10B981",
        outer_stroke="#0F172A", outer_op="0.06",
        panel_stroke="#0F172A", panel_stroke_op="0.08",
    ),
}


def build_svg(theme_name, events):
    t = dict(THEMES[theme_name])
    t.update(ACCENTS[theme_name])
    w = 1180
    row_h = 32
    h = 96 + len(events) * row_h + 20

    rows = []
    for i, (kind, text, ts) in enumerate(events):
        y = 88 + i * row_h
        begin = 0.25 + i * 0.22
        tag, dark_c, light_c = KIND_STYLE.get(kind, ("•", t["c2"], t["c2"]))
        color = dark_c if theme_name == "dark" else light_c
        rows.append(
            f'  <g opacity="0"><animate attributeName="opacity" values="0;1" dur="0.4s" begin="{begin:.2f}s" fill="freeze"/>\n'
            f'    <rect x="40" y="{y - 15}" width="66" height="20" rx="10" fill="{color}" fill-opacity="0.14"/>\n'
            f'    <text x="73" y="{y - 1}" text-anchor="middle" font-size="10" font-weight="700" letter-spacing="1" fill="{color}">{tag}</text>\n'
            f'    <text x="122" y="{y}" font-size="14" fill="{t["text"]}">{esc(text)}</text>\n'
            + (f'    <text x="{w - 44}" y="{y}" text-anchor="end" font-size="12" fill="{t["muted"]}">{esc(ts)}</text>\n' if ts else '')
            + '  </g>'
        )

    return f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="'Segoe UI','Helvetica Neue',Arial,sans-serif">
<defs>
  <clipPath id="cardClip"><rect x="0" y="0" width="{w}" height="{h}" rx="24"/></clipPath>
  <linearGradient id="accentGrad" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="{t['c1']}"><animate attributeName="stop-color" values="{t['c1']};{t['c2']};{t['c3']};{t['c1']}" dur="8s" repeatCount="indefinite"/></stop>
    <stop offset="50%" stop-color="{t['c2']}"><animate attributeName="stop-color" values="{t['c2']};{t['c3']};{t['c1']};{t['c2']}" dur="8s" repeatCount="indefinite"/></stop>
    <stop offset="100%" stop-color="{t['c3']}"><animate attributeName="stop-color" values="{t['c3']};{t['c1']};{t['c2']};{t['c3']}" dur="8s" repeatCount="indefinite"/></stop>
  </linearGradient>
  <radialGradient id="glow1" cx="50%" cy="50%" r="50%">
    <stop offset="0%" stop-color="{t['c1']}" stop-opacity="0.3"/><stop offset="100%" stop-color="{t['c1']}" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="glow2" cx="50%" cy="50%" r="50%">
    <stop offset="0%" stop-color="{t['c2']}" stop-opacity="0.28"/><stop offset="100%" stop-color="{t['c2']}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="borderShimmer" gradientUnits="userSpaceOnUse" x1="-300" y1="0" x2="100" y2="0">
    <stop offset="0%" stop-color="{t['c1']}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{t['c2']}" stop-opacity="0.9"/>
    <stop offset="100%" stop-color="{t['c3']}" stop-opacity="0"/>
    <animateTransform attributeName="gradientTransform" type="translate" values="0 0;1480 0;0 0" dur="7s" repeatCount="indefinite"/>
  </linearGradient>
</defs>
<rect width="{w}" height="{h}" rx="24" fill="{t['bg']}"/>
<g clip-path="url(#cardClip)">
  <circle cx="110" cy="20" r="140" fill="url(#glow1)">
    <animateTransform attributeName="transform" type="translate" values="0,0; 20,10; -8,15; 0,0" dur="14s" repeatCount="indefinite"/>
  </circle>
  <circle cx="{w - 120}" cy="{h - 20}" r="160" fill="url(#glow2)">
    <animateTransform attributeName="transform" type="translate" values="0,0; -15,-10; 10,8; 0,0" dur="16s" repeatCount="indefinite"/>
  </circle>
  <rect x="12" y="12" width="{w - 24}" height="{h - 24}" rx="18" fill="{t['panel']}" fill-opacity="{t['panel_op']}" stroke="{t['panel_stroke']}" stroke-opacity="{t['panel_stroke_op']}" stroke-width="1"/>
  <rect x="12" y="12" width="{w - 24}" height="{h - 24}" rx="18" fill="none" stroke="url(#borderShimmer)" stroke-width="1.4"/>
  <circle cx="44" cy="38" r="5" fill="{t['c3']}">
    <animate attributeName="opacity" values="1;0.3;1" dur="1.6s" repeatCount="indefinite"/>
  </circle>
  <text x="60" y="43" font-size="11" letter-spacing="2" fill="{t['muted']}">LIVE ACTIVITY · github.com/{GITHUB_USERNAME}</text>
{chr(10).join(rows)}
</g>
<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="23" fill="none" stroke="{t['outer_stroke']}" stroke-opacity="{t['outer_op']}"/>
</svg>
'''


def main():
    events = fetch_events()
    for theme in ("dark", "light"):
        svg = build_svg(theme, events)
        out_path = OUT_DIR / f"activity-{theme}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"wrote {out_path} ({len(events)} events)")


if __name__ == "__main__":
    main()
