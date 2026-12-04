#!/usr/bin/env python3
"""
lysvien.github.io — Zero-dependency GitHub Profile Sync & Anonymous Drift Ocean Processor.

- --mode sync:
    1) Evolves local natural weather smoothly via Markov transitions.
    2) Fetches real pinned/top public repos & 52-week contribution calendar from GitHub GraphQL API.
- --mode issue:
    1) Strictly sanitizes incoming Issue text (strips URLs, Markdown links/images, HTML/SVG, @mentions).
    2) Stores anonymous throw (1-for-1 + optional [lock:Nd] time capsule) or relay into data/ocean.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import urllib.request
from pathlib import Path

USERNAME = "Lysvien"
TZ_CN = dt.timezone(dt.timedelta(hours=8))
ROOT = Path(__file__).resolve().parent.parent
PROFILE_FILE = ROOT / "data" / "profile.json"
OCEAN_FILE = ROOT / "data" / "ocean.json"

WEATHER_TRANSITIONS = {
    "clear":    [("clear", 0.52), ("mist", 0.22), ("overcast", 0.16), ("drizzle", 0.08), ("storm", 0.02)],
    "mist":     [("mist", 0.42), ("clear", 0.30), ("overcast", 0.18), ("drizzle", 0.08), ("storm", 0.02)],
    "overcast": [("overcast", 0.38), ("clear", 0.24), ("mist", 0.16), ("drizzle", 0.16), ("storm", 0.06)],
    "drizzle":  [("drizzle", 0.34), ("overcast", 0.28), ("mist", 0.20), ("clear", 0.12), ("storm", 0.06)],
    "storm":    [("drizzle", 0.42), ("overcast", 0.32), ("mist", 0.14), ("storm", 0.08), ("clear", 0.04)],
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    avatarUrl
    url
    pinnedItems(first: 4, types: REPOSITORY) {
      nodes {
        ... on Repository {
          name
          nameWithOwner
          url
          description
          stargazerCount
          primaryLanguage { name }
        }
      }
    }
    repositories(first: 4, privacy: PUBLIC, orderBy: {field: UPDATED_AT, direction: DESC}) {
      nodes {
        name
        nameWithOwner
        url
        description
        stargazerCount
        primaryLanguage { name }
      }
    }
    contributionsCollection {
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def evolve_weather(current: str, last_iso: str, now: dt.datetime) -> tuple[str, str]:
    try:
        last_dt = dt.datetime.fromisoformat(last_iso)
    except Exception:
        last_dt = now - dt.timedelta(hours=12)
    if (now - last_dt).total_seconds() < 3.5 * 3600 and current in WEATHER_TRANSITIONS:
        return current, last_iso
    choices = WEATHER_TRANSITIONS.get(current, WEATHER_TRANSITIONS["clear"])
    states, weights = zip(*choices)
    return random.choices(states, weights=weights, k=1)[0], now.isoformat(timespec="seconds")


def sanitize_message(raw: str, max_len: int = 120) -> str:
    if not raw:
        return ""
    text = raw.strip()
    text = re.sub(r"\[lock:\s*\d{1,2}d\]", "", text, flags=re.IGNORECASE)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?:https?|ftp)://\S+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bwww\.\S+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"@[A-Za-z0-9_-]+", "", text)
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[:max_len].rstrip() + "…"
    return text


def parse_lock_days(raw: str) -> int:
    m = re.search(r"\[lock:\s*(\d{1,2})d\]", raw or "", flags=re.IGNORECASE)
    if not m:
        return 0
    return max(1, min(30, int(m.group(1))))


def sync_github_profile(now: dt.datetime) -> None:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("No GITHUB_TOKEN present; skipping live GitHub GraphQL sync.")
        return

    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "lysvien-ocean-sync",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    user = (body.get("data") or {}).get("user")
    if not user:
        print("GitHub GraphQL returned no user data:", body.get("errors"))
        return

    pinned = [n for n in (user.get("pinnedItems") or {}).get("nodes", []) if n]
    fallback = [n for n in (user.get("repositories") or {}).get("nodes", []) if n]
    chosen = (pinned if pinned else fallback)[:2]

    repos = []
    for r in chosen:
        repos.append({
            "name": r.get("name", ""),
            "full_name": r.get("nameWithOwner", r.get("name", "")),
            "url": r.get("url", f"https://github.com/{USERNAME}"),
            "description": r.get("description") or "",
            "language": (r.get("primaryLanguage") or {}).get("name") or "",
            "stars": int(r.get("stargazerCount") or 0),
            "visibility": "Public",
        })

    weeks_raw = (
        (user.get("contributionsCollection") or {})
        .get("contributionCalendar", {})
        .get("weeks", [])
    )
    contributions = []
    for w in weeks_raw[-52:]:
        col = []
        for d in w.get("contributionDays", []):
            col.append({
                "date": d.get("date", ""),
                "count": int(d.get("contributionCount") or 0),
                "level": LEVEL_MAP.get(d.get("contributionLevel", "NONE"), 0),
            })
        contributions.append(col)

    profile = {
        "login": user.get("login", USERNAME),
        "avatar_url": user.get("avatarUrl", f"https://github.com/{USERNAME}.png"),
        "profile_url": user.get("url", f"https://github.com/{USERNAME}"),
        "synced_at": now.isoformat(timespec="seconds"),
        "repos": repos,
        "contributions": contributions,
    }
    PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_FILE.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Synced profile: {len(repos)} repos, {len(contributions)} contribution weeks.")


def handle_issue(data: dict, title: str, body: str, now: dt.datetime) -> None:
    clean_text = sanitize_message(body)
    if not clean_text:
        return
    if clean_text.startswith("在这里写下一句匿名的话") or clean_text.startswith("接着上面写一句匿名续写"):
        return

    t = (title or "").strip().lower()
    if t.startswith("bottle:relay:"):
        target_id = t.split(":")[-1].strip()
        target = next((b for b in data["bottles"] if b["id"] == target_id), None)
        if target and dt.datetime.fromisoformat(target["unlock_at"]) <= now:
            if len(target["lines"]) < 8:
                target["lines"].append(clean_text)
                target["relays"] = int(target.get("relays", 1)) + 1
            others = [
                b for b in data["bottles"]
                if b["id"] != target_id and dt.datetime.fromisoformat(b["unlock_at"]) <= now
            ]
            if others:
                data["current_bottle_id"] = random.choice(others)["id"]
            return

    lock_days = parse_lock_days(body)
    new_id = f"{int(data.get('next_id', len(data['bottles']) + 1)):03d}"
    data["next_id"] = int(new_id) + 1
    unlock_dt = now + dt.timedelta(days=lock_days)

    data["bottles"].append({
        "id": new_id,
        "created_at": now.isoformat(timespec="seconds"),
        "unlock_at": unlock_dt.isoformat(timespec="seconds"),
        "relays": 1,
        "lines": [clean_text],
    })
    if len(data["bottles"]) > 200:
        data["bottles"] = data["bottles"][-200:]

    candidates = [
        b for b in data["bottles"]
        if b["id"] != new_id and dt.datetime.fromisoformat(b["unlock_at"]) <= now
    ]
    if candidates:
        data["current_bottle_id"] = random.choice(candidates)["id"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["sync", "issue"], default="sync")
    parser.add_argument("--weather", choices=list(WEATHER_TRANSITIONS.keys()), default=None)
    args = parser.parse_args()

    now = dt.datetime.now(TZ_CN)
    ocean = json.loads(OCEAN_FILE.read_text(encoding="utf-8"))

    if args.mode == "issue":
        handle_issue(
            ocean,
            os.environ.get("ISSUE_TITLE", ""),
            os.environ.get("ISSUE_BODY", ""),
            now,
        )
    else:
        sync_github_profile(now)

    if args.weather:
        ocean["weather"] = args.weather
        ocean["weather_updated_at"] = now.isoformat(timespec="seconds")
    else:
        w, ts = evolve_weather(ocean.get("weather", "clear"), ocean.get("weather_updated_at", ""), now)
        ocean["weather"] = w
        ocean["weather_updated_at"] = ts

    OCEAN_FILE.write_text(json.dumps(ocean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Ocean updated: weather={ocean['weather']}, current_bottle=#{ocean.get('current_bottle_id')}")


if __name__ == "__main__":
    main()
