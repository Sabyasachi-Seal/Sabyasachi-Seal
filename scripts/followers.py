#!/usr/bin/env python3
"""Render a self-contained SVG wall of the account's most recent followers."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import html
import io
import json
import os
from pathlib import Path
import random
import time
import urllib.error
import urllib.request

from PIL import Image, ImageOps


API_ROOT = "https://api.github.com"
USER_AGENT = "Sabyasachi-Seal profile follower card"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "followers.svg"


def request(url: str, token: str, accept: str) -> tuple[bytes, dict[str, str]]:
    headers = {"Accept": accept, "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-GitHub-Api-Version"] = "2022-11-28"

    for attempt in range(4):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=30
            ) as response:
                return response.read(), dict(response.headers.items())
        except urllib.error.HTTPError as error:
            retryable = error.code == 429 or error.code >= 500
            if not retryable or attempt == 3:
                raise
            retry_after = error.headers.get("Retry-After")
            time.sleep(float(retry_after) if retry_after else 2**attempt)
        except (TimeoutError, urllib.error.URLError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)

    raise RuntimeError(f"Unable to fetch {url}")


def avatar(follower: dict[str, object], token: str) -> str:
    username = html.escape(str(follower["login"]))
    try:
        data, headers = request(str(follower["avatar_url"]), token, "image/*")
        content_type = headers.get("Content-Type", "image/jpeg").split(";")[0]
        if not content_type.startswith("image/"):
            raise ValueError(f"Unexpected avatar type: {content_type}")
        with Image.open(io.BytesIO(data)) as image:
            thumbnail = ImageOps.fit(image.convert("RGB"), (64, 64))
            buffer = io.BytesIO()
            thumbnail.save(buffer, format="JPEG", quality=80, optimize=True)
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        source = f"data:image/jpeg;base64,{encoded}"
    except (OSError, ValueError, urllib.error.URLError) as error:
        print(f"Using fallback avatar for {username}: {error}")
        source = str(follower["avatar_url"]) + "&s=64"

    return (
        f'<a xlink:href="https://github.com/{username}" target="_blank">'
        f'<title>@{username}</title>'
        f'<g transform="translate({follower["x"]} {follower["y"]})">'
        f'<image width="48" height="48" preserveAspectRatio="xMidYMid slice" '
        f'href="{source}" xlink:href="{source}" clip-path="url(#avatar-clip)"/></g></a>'
    )


def render(user: str, followers: list[dict[str, object]], total: int, day: str) -> str:
    columns = 12
    cell = 66
    left = 42
    top = 108
    rows = (len(followers) + columns - 1) // columns
    width = left * 2 + columns * cell
    height = top + rows * cell + 64

    positioned_followers = []
    for index, follower in enumerate(followers):
        positioned = dict(follower)
        positioned["x"] = left + (index % columns) * cell
        positioned["y"] = top + (index // columns) * cell
        positioned_followers.append(positioned)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">
  <title id="title">{total:,} people following Sabyasachi Seal</title>
  <desc id="description">A showcase of the {len(followers)} newest followers, updated {day}. Select an avatar to visit their GitHub profile.</desc>
  <defs>
    <linearGradient id="background" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#0d1117"/>
      <stop offset="0.55" stop-color="#161b62"/>
      <stop offset="1" stop-color="#4b214c"/>
    </linearGradient>
    <clipPath id="avatar-clip"><circle cx="24" cy="24" r="22"/></clipPath>
  </defs>
  <rect width="{width}" height="{height}" rx="16" fill="url(#background)"/>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="15" fill="none" stroke="#58a6ff" stroke-opacity="0.22"/>
  <text x="{left}" y="47" fill="#ffffff" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="24" font-weight="700">Thanks for being part of the journey</text>
  <text x="{left}" y="77" fill="#a5d6ff" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="15">{total:,} followers and growing · Newest community members</text>
  {''.join(avatar(follower, os.environ.get('GITHUB_TOKEN', '')) for follower in positioned_followers)}
  <text x="{left}" y="{height - 25}" fill="#d2a8ff" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="12">Updated {day} (UTC) · Follow @Sabyasachi-Seal for cloud, DevOps, AI, and automation projects.</text>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default="Sabyasachi-Seal")
    parser.add_argument("--limit", type=int, default=48)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--date", help="UTC refresh date in YYYY-MM-DD format; defaults to today")
    parser.add_argument("--shuffle", action="store_true", help="Deterministically rotate the follower showcase each day")
    args = parser.parse_args()
    if not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    day = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    datetime.strptime(day, "%Y-%m-%d")

    token = os.environ.get("GITHUB_TOKEN", "")
    user_data, _ = request(f"{API_ROOT}/users/{args.user}", token, "application/vnd.github+json")
    total = json.loads(user_data)["followers"]
    data, _ = request(
        f"{API_ROOT}/users/{args.user}/followers?per_page={args.limit}",
        token,
        "application/vnd.github+json",
    )
    followers = json.loads(data)
    if not followers:
        raise ValueError("No followers returned; keeping the existing card")
    if args.shuffle:
        random.Random(f"{args.user}:{day}:follower-showcase").shuffle(followers)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render(args.user, followers, total, day), encoding="utf-8")
    print(f"Rendered {len(followers)} of {total:,} followers to {args.output}")


if __name__ == "__main__":
    main()
