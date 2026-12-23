#!/usr/bin/env python3
"""
Syncs latest signed APKs from Puzzaks GitHub Releases into repo/ and generates
a clean Material 3 landing page (index.html) with 1-tap fdroidrepos:// link & QR.
"""
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

OWNER = "Puzzaks"
REPO_URL = "https://puzzaks.github.io/fdroid/repo"
FINGERPRINT = "9B654FB00A5A8291BBB5AB7F87F32EA18306F33806BEE7F9563CD86DAA4669E8"

APPS = [
    {
        "repo": "PAIOS",
        "fdroid_tag_prefix": "paios-",
        "name": "PAIOS",
        "package": "page.puzzak.paios",
        "summary": "Personal AI Operating System — 100% offline on-device Gemini Nano assistant with Remote MCP, Floating Bubbles & Local AI Server.",
        "include_prerelease": True,
        "prefer_patterns": ["_fdroid.apk", "_github.apk", ".apk"],
    },
    {
        "repo": "speech",
        "fdroid_tag_prefix": "speech-",
        "name": "Speech Services (TinyASR & TTS)",
        "package": "page.puzzak.speech",
        "summary": "Offline voice input (Android On-Device + whisper.cpp TinyASR) & headless Read Aloud TTS companion for PAIOS.",
        "include_prerelease": False,
        "prefer_patterns": ["_fdroid.apk", ".apk"],
    },
    {
        "repo": "PTK",
        "fdroid_tag_prefix": "ptk-",
        "name": "PTK (Puzzak's ToolKit)",
        "package": "page.puzzak.ptk",
        "summary": "Server telemetry, Statuspage incident monitoring, and TCP ping diagnostics with M3x Mesh tools.",
        "include_prerelease": False,
        "prefer_patterns": ["_fdroid.apk", "_github.apk", ".apk"],
    },
    {
        "repo": "alerts",
        "fdroid_tag_prefix": "alerts-",
        "name": "Air Raid Alerts",
        "package": "page.puzzak.alerts",
        "summary": "Ukraine air raid alerts map and M3x Mesh companion extension.",
        "include_prerelease": False,
        "prefer_patterns": ["_fdroid.apk", "_github.apk", ".apk"],
    },
]


def gh_get_json(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Puzzak-FDroid-Repo-Sync",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_file(url: str, dest: Path):
    headers = {"User-Agent": "Puzzak-FDroid-Repo-Sync"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=180) as resp, open(dest, "wb") as f:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)


def pick_apk_asset(assets, prefer_patterns):
    apks = [a for a in assets if str(a.get("name", "")).lower().endswith(".apk")]
    if not apks:
        return None
    for pat in prefer_patterns:
        for a in apks:
            if pat in str(a.get("name", "")).lower():
                return a
    return apks[0]


def main():
    repo_dir = Path("repo")
    repo_dir.mkdir(parents=True, exist_ok=True)
    synced = []

    # Query dedicated F-Droid releases hosted in Puzzaks/fdroid first
    fdroid_releases = []
    try:
        fdroid_releases = gh_get_json(
            f"https://api.github.com/repos/{OWNER}/fdroid/releases?per_page=30"
        )
    except Exception as e:
        print(f"Warning: failed to query {OWNER}/fdroid releases: {e}")

    for app in APPS:
        gh_repo = app["repo"]
        prefix = app["fdroid_tag_prefix"].lower()
        print(f"==> Checking {OWNER}/fdroid ({prefix}*) then {OWNER}/{gh_repo}...")

        chosen_release = None
        chosen_asset = None

        # 1. Prefer dedicated F-Droid releases in Puzzaks/fdroid (e.g. paios-v1.10.2-beta.1)
        for rel in fdroid_releases:
            if rel.get("draft"):
                continue
            tag = str(rel.get("tag_name", "")).lower()
            if not tag.startswith(prefix):
                continue
            if rel.get("prerelease") and not app["include_prerelease"]:
                continue
            asset = pick_apk_asset(rel.get("assets", []), app["prefer_patterns"])
            if asset:
                chosen_release = rel
                chosen_asset = asset
                print(f"    Matched dedicated F-Droid release {rel['tag_name']} in {OWNER}/fdroid")
                break

        # 2. Fallback to the app's own GitHub repo if no dedicated F-Droid release exists yet
        if not chosen_asset:
            try:
                releases = gh_get_json(
                    f"https://api.github.com/repos/{OWNER}/{gh_repo}/releases?per_page=10"
                )
            except Exception as e:
                print(f"    Warning: failed to query releases for {gh_repo}: {e}")
                continue

            for rel in releases:
                if rel.get("draft"):
                    continue
                if rel.get("prerelease") and not app["include_prerelease"]:
                    continue
                asset = pick_apk_asset(rel.get("assets", []), app["prefer_patterns"])
                if asset:
                    chosen_release = rel
                    chosen_asset = asset
                    break

        if not chosen_asset or not chosen_release:
            print(f"    No APK release found for {OWNER}/{gh_repo}, skipping.")
            continue

        apk_name = chosen_asset["name"]
        dl_url = chosen_asset["browser_download_url"]
        dest = repo_dir / apk_name
        print(f"    Downloading {apk_name} ({chosen_release['tag_name']})...")
        download_file(dl_url, dest)
        synced.append(
            {
                "name": app["name"],
                "package": app["package"],
                "summary": app["summary"],
                "repo": f"https://github.com/{OWNER}/{gh_repo}",
                "tag": chosen_release["tag_name"],
                "apk": apk_name,
                "release_url": chosen_release["html_url"],
            }
        )

    if not synced:
        print("ERROR: No APKs were downloaded!", file=sys.stderr)
        sys.exit(1)

    with open("synced_apps.json", "w", encoding="utf-8") as f:
        json.dump(synced, f, indent=2)

    # Generate landing page index.html
    fdroid_link = f"fdroidrepos://puzzaks.github.io/fdroid/repo?fingerprint={FINGERPRINT}"
    pretty_fp = " ".join(FINGERPRINT[i : i + 4] for i in range(0, len(FINGERPRINT), 4))

    cards_html = []
    for item in synced:
        cards_html.append(
            f"""
            <article class="card">
              <div class="card-head">
                <h3>{html.escape(item['name'])}</h3>
                <span class="pill">{html.escape(item['tag'])}</span>
              </div>
              <p class="pkg">{html.escape(item['package'])}</p>
              <p class="desc">{html.escape(item['summary'])}</p>
              <div class="actions">
                <a class="btn-tonal" href="repo/{html.escape(item['apk'])}">Direct APK</a>
                <a class="btn-outline" href="{html.escape(item['repo'])}" target="_blank" rel="noopener">GitHub</a>
              </div>
            </article>
            """
        )

    landing = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Puzzak Apps — F-Droid Repository</title>
  <style>
    :root {{
      --bg: #0b1412;
      --surface: #12201d;
      --surface-2: #192b27;
      --primary: #4fd8c4;
      --on-primary: #003730;
      --text: #e3ece9;
      --muted: #9eb3ad;
      --border: #253d37;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.5;
    }}
    .wrap {{ max-width: 860px; margin: 0 auto; padding: 36px 20px 64px; }}
    header {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 24px; padding: 28px; margin-bottom: 24px;
    }}
    h1 {{ margin: 0 0 8px; font-size: 1.9rem; }}
    .lead {{ margin: 0 0 20px; color: var(--muted); }}
    .cta-row {{ display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-bottom: 20px; }}
    .btn-primary {{
      background: var(--primary); color: var(--on-primary); font-weight: 700;
      padding: 12px 20px; border-radius: 999px; text-decoration: none; display: inline-block;
    }}
    .btn-tonal {{
      background: var(--surface-2); color: var(--primary); font-weight: 600;
      padding: 8px 14px; border-radius: 999px; text-decoration: none; font-size: 0.9rem;
    }}
    .btn-outline {{
      border: 1px solid var(--border); color: var(--text); font-weight: 500;
      padding: 8px 14px; border-radius: 999px; text-decoration: none; font-size: 0.9rem;
    }}
    .repo-box {{
      background: var(--surface-2); border-radius: 14px; padding: 14px 16px;
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 0.85rem;
      overflow-x: auto; border: 1px solid var(--border);
    }}
    .repo-box div {{ margin: 4px 0; }}
    .label {{ color: var(--muted); user-select: none; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; }}
    .card {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 20px; padding: 20px; display: flex; flex-direction: column;
    }}
    .card-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
    .card h3 {{ margin: 0; font-size: 1.15rem; }}
    .pill {{
      background: var(--surface-2); color: var(--primary); font-size: 0.78rem;
      padding: 3px 10px; border-radius: 999px; border: 1px solid var(--border);
    }}
    .pkg {{ margin: 4px 0 10px; font-family: monospace; font-size: 0.82rem; color: var(--muted); }}
    .desc {{ margin: 0 0 16px; color: var(--text); font-size: 0.93rem; flex: 1; }}
    .actions {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    footer {{ margin-top: 32px; text-align: center; color: var(--muted); font-size: 0.85rem; }}
    footer a {{ color: var(--primary); }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>Puzzak Apps — F-Droid Repository</h1>
      <p class="lead">
        Official self-hosted F-Droid repository for <strong>PAIOS</strong> and its M3x companion apps.
        Tap below to add this repository in <strong>F-Droid</strong>, <strong>Droid-ify</strong>, or <strong>Neo Store</strong>.
      </p>
      <div class="cta-row">
        <a class="btn-primary" href="{html.escape(fdroid_link)}">Add to F-Droid</a>
        <a class="btn-outline" href="https://apps.obtainium.imranr.dev/redirect?r=obtainium://add/https://github.com/Puzzaks/PAIOS">Add PAIOS to Obtainium</a>
      </div>
      <div class="repo-box">
        <div><span class="label">Repo URL: </span>{html.escape(REPO_URL)}</div>
        <div><span class="label">SHA-256:  </span>{html.escape(pretty_fp)}</div>
      </div>
    </header>

    <section class="grid">
      {''.join(cards_html)}
    </section>

    <footer>
      Auto-synced from signed GitHub Releases in <a href="https://github.com/Puzzaks">github.com/Puzzaks</a>.
    </footer>
  </div>
</body>
</html>
"""
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(landing)

    print(f"Synced {len(synced)} app(s) and wrote index.html.")


if __name__ == "__main__":
    main()
