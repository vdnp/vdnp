"""Shared data fetchers for the profile cards (bento, contrib, history).

Everything here falls back gracefully: an expired/revoked GH_PAT drops to
public data (with an Actions warning), and network failures return small
placeholder values instead of crashing the workflow.

Private repos: their names are never shown — activity rows and repo lists
mask them as "gizli repo".
"""
import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

GITHUB_USERNAME = "vdnp"
USER_AGENT = "vdnp-readme-bot"
PRIVATE_LABEL = "gizli repo"

MAX_LANGS = 7
MAX_REPOS = 3
MAX_EVENTS = 5

# GitHub linguist-style colors; unknown languages fall back to a neutral tone
LANG_COLORS = {
    "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "Python": "#3572A5",
    "C#": "#178600", "HTML": "#e34c26", "CSS": "#563d7c", "SCSS": "#c6538c",
    "Java": "#b07219", "Go": "#00ADD8", "Rust": "#dea584", "PHP": "#4F5D95",
    "Ruby": "#701516", "Swift": "#F05138", "Kotlin": "#A97BFF", "C++": "#f34b7d",
    "C": "#555555", "Shell": "#89e051", "Dockerfile": "#384d54", "Vue": "#41b883",
    "Dart": "#00B4AB", "EJS": "#a91e50",
}

# activity event kind → (tag, dark color, light color)
KIND_STYLE = {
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

FALLBACK_EVENTS = [
    ("push", "React Native + Django ile filo yönetim platformu üzerinde çalışıyor", ""),
    ("focus", "Şu anki odak: Fleet Management & B2B2C", ""),
    ("build", "vdnp/vdnp profilini güncel tutuyor", ""),
]
FALLBACK_REPOS = [
    dict(name="FiloYonetimSistemiGelistirme", desc="React Native & Django ile B2B2C mobil filo yönetim çözümü", lang="TypeScript", ts=""),
    dict(name="tablekit", desc="Akademik projeler için sağlam web sistemleri", lang="TypeScript", ts=""),
    dict(name="image-turbo", desc="İlişkisel veritabanı yapıları ve sorgu performansı üzerine çalışma", lang="TypeScript", ts=""),
]


# ------------------------------------------------------------------- http --

def api_headers(token=None):
    h = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    tok = token or os.environ.get("GITHUB_TOKEN")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def get_json(url, token=None, timeout=10):
    req = urllib.request.Request(url, headers=api_headers(token))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def relative_time(iso_str):
    try:
        dt = datetime.strptime(iso_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except Exception:
        return ""
    seconds = int((datetime.now(timezone.utc) - dt).total_seconds())
    if seconds < 3600:
        return f"{max(seconds // 60, 1)}dk önce"
    if seconds < 86400:
        return f"{seconds // 3600}sa önce"
    if seconds < 86400 * 30:
        return f"{seconds // 86400}g önce"
    return dt.strftime("%d.%m.%Y")


def own_repos(pat=None):
    """Your own repos: public ones, or every one (private too) with a PAT."""
    if pat:
        return get_json("https://api.github.com/user/repos?affiliation=owner&per_page=100&visibility=all", token=pat)
    return get_json(f"https://api.github.com/users/{GITHUB_USERNAME}/repos?type=owner&per_page=100")


# -------------------------------------------------------------- languages --

def _fetch_language_totals(pat):
    totals = {}
    for repo in own_repos(pat):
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
    """Byte counts per language across your repos → (totals, includes_private)."""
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
    """[(name, percent)] for the top MAX_LANGS plus an "Diğer" bucket."""
    if not totals:
        return []
    total_bytes = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    result = [(name, b / total_bytes * 100) for name, b in ranked[:MAX_LANGS]]
    other_pct = sum(v for _, v in ranked[MAX_LANGS:]) / total_bytes * 100
    if other_pct >= 0.1:  # don't show a "0.0%" row
        result.append(("Diğer", other_pct))
    return result


# ------------------------------------------------------------------ repos --

def fetch_repos():
    """Your most recently pushed public repos (forks, archived and the
    profile repo itself — pushed by the bot — left out)."""
    try:
        repos = get_json(f"https://api.github.com/users/{GITHUB_USERNAME}/repos"
                         f"?type=owner&sort=pushed&direction=desc&per_page=30")
        out = []
        for repo in repos:
            if repo.get("fork") or repo.get("archived") or repo["name"].lower() == GITHUB_USERNAME.lower():
                continue
            out.append(dict(
                name=repo["name"],
                desc=(repo.get("description") or "").strip(),
                lang=repo.get("language") or "—",
                ts=relative_time(repo.get("pushed_at", "")),
                stars=repo.get("stargazers_count", 0),
            ))
            if len(out) >= MAX_REPOS:
                break
        if out:
            return out
    except Exception as e:
        print(f"::warning::Repo listesi alınamadı ({e})")
    return FALLBACK_REPOS


# --------------------------------------------------------------- activity --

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


def _fetch_events(pat):
    if pat:
        # authenticated as yourself, /events (no /public) includes private
        # activity — names are masked via private_repos below
        events = get_json(f"https://api.github.com/users/{GITHUB_USERNAME}/events?per_page=30", token=pat)
        try:
            private_repos = {r["full_name"] for r in own_repos(pat) if r.get("private")}
        except Exception:
            private_repos = set()
    else:
        events = get_json(f"https://api.github.com/users/{GITHUB_USERNAME}/events/public?per_page=30")
        private_repos = set()
    out = []
    for e in events:
        if e.get("repo", {}).get("name", "").lower() == f"{GITHUB_USERNAME}/{GITHUB_USERNAME}":
            continue  # profile repo: bot refreshes
        desc = describe(e, private_repos)
        if desc:
            out.append(desc)
        if len(out) >= MAX_EVENTS:
            break
    return out


def fetch_events():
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


# ---------------------------------------------------------------- Spotify --

MAX_COVER_BYTES = 300_000  # guard against an unexpectedly huge image bloating the SVG


def fetch_cover(item):
    """Smallest album cover, base64-encoded so the SVG stays self-contained."""
    try:
        images = (item.get("album") or {}).get("images") or []
        if not images:
            return None, None
        img_url = images[-1]["url"]  # last = smallest (usually ~64x64)
        if not img_url.startswith("https://"):
            return None, None
        req = urllib.request.Request(img_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=8) as r:
            mime = r.headers.get_content_type() or "image/jpeg"
            raw = r.read(MAX_COVER_BYTES + 1)
            if len(raw) > MAX_COVER_BYTES:
                return None, None
            return base64.b64encode(raw).decode(), mime
    except Exception:
        return None, None


def fetch_spotify():
    """Currently playing track, else the last played one, via your own
    Spotify app (SPOTIFY_CLIENT_ID / _SECRET / _REFRESH_TOKEN). None if not
    configured or unreachable."""
    cid = os.environ.get("SPOTIFY_CLIENT_ID")
    secret = os.environ.get("SPOTIFY_CLIENT_SECRET")
    refresh = os.environ.get("SPOTIFY_REFRESH_TOKEN")
    if not (cid and secret and refresh):
        return None
    try:
        basic = base64.b64encode(f"{cid}:{secret}".encode()).decode()
        token_req = urllib.request.Request(
            "https://accounts.spotify.com/api/token",
            data=urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": refresh}).encode(),
            headers={"Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(token_req, timeout=8) as r:
            access_token = json.loads(r.read().decode())["access_token"]
        auth = {"Authorization": f"Bearer {access_token}"}

        try:
            req = urllib.request.Request("https://api.spotify.com/v1/me/player/currently-playing", headers=auth)
            with urllib.request.urlopen(req, timeout=8) as r:
                body = r.read().decode().strip()
                if body:
                    data = json.loads(body)
                    if data and data.get("is_playing") and data.get("item"):
                        item = data["item"]
                        cover_b64, cover_mime = fetch_cover(item)
                        return dict(playing=True, track=item["name"],
                                    artist=", ".join(a["name"] for a in item["artists"]),
                                    cover_b64=cover_b64, cover_mime=cover_mime)
        except urllib.error.HTTPError:
            pass

        req = urllib.request.Request("https://api.spotify.com/v1/me/player/recently-played?limit=1", headers=auth)
        with urllib.request.urlopen(req, timeout=8) as r:
            items = json.loads(r.read().decode()).get("items", [])
            if items:
                item = items[0]["track"]
                cover_b64, cover_mime = fetch_cover(item)
                return dict(playing=False, track=item["name"],
                            artist=", ".join(a["name"] for a in item["artists"]),
                            cover_b64=cover_b64, cover_mime=cover_mime)
    except Exception as e:
        print(f"::warning::Spotify verisi alınamadı ({e})")
    return None
