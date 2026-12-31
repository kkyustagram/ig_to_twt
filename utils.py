import re
import os
import requests
import logging
from logger import configure_logging
configure_logging()
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

KST = timezone(timedelta(hours=9))
DEFAULT_TAG_GROUPS = [
    ["#NMIXX", "#엔믹스"],
    ["#KYUJIN", "#규진"],
]

# === Extract hashtags from caption ===
def extract_hashtags(caption):
    return re.findall(r"#\w+", caption)

# === Format tweet text from post ===
def format_post_text(post):
    timestamp = (
        post.get("timestamp") or
        post.get("taken_at_timestamp") or
        ""
    )

    try:
        if isinstance(timestamp, (int, float)):
            dt = datetime.fromtimestamp(timestamp, tz=KST)
        else:
            dt = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(KST)
        date_str = dt.strftime("[%y%m%d]")
    except Exception as e:
        logging.warning(f"Could not format timestamp: {e}")
        date_str = "[UnknownDate]"

    caption = (post.get("caption") or post.get("text") or "").strip()
    found_lower = {tag.lower() for tag in extract_hashtags(caption)}

    # Keep only default tags that aren't already in the Instagram caption
    missing_lines = []
    for group in DEFAULT_TAG_GROUPS:
        missing = [tag for tag in group if tag.lower() not in found_lower]
        if missing:
            missing_lines.append(" ".join(missing))

    username = (post.get("ownerUsername") or post.get("username") or "kyujiing.s2").strip()
    parts = [f"{date_str} {username} Instagram Update"]
    if caption:
        parts.append(caption)
    if missing_lines:
        parts.append("\n".join(missing_lines))

    return "\n\n".join(parts)

# === Get file extension and validate MIME type ===
def get_file_ext_from_url(url):
    ext = os.path.splitext(urlparse(url).path)[1]
    try:
        r = requests.head(url, allow_redirects=True, timeout=5)
        content_type = r.headers.get("Content-Type", "").lower()
        if ext == ".mp4" and "video" not in content_type:
            logging.warning(f"Filtered non-video file masquerading as mp4: {url}")
            return None
    except requests.RequestException as e:
        logging.warning(f"HEAD request failed for {url}: {e}")
        return None
    return ext