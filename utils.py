import re
import os
import requests
import logging
from logger import configure_logging
configure_logging()
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

KST = timezone(timedelta(hours=9))
DEFAULT_TAGS = ["#NMIXX", "#엔믹스", "#KYUJIN", "#규진"]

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

    caption = post.get("caption") or post.get("text") or ""
    found_tags = extract_hashtags(caption)
    clean_caption = re.sub(r"#\w+", "", caption).strip()

    # Keep any extra hashtags from the post that aren't already in DEFAULT_TAGS
    default_lower = {t.lower() for t in DEFAULT_TAGS}
    extra_tags = []
    seen = set(default_lower)
    for tag in found_tags:
        low = tag.lower()
        if low not in seen:
            seen.add(low)
            extra_tags.append(tag)

    username = (post.get("ownerUsername") or post.get("username") or "kyujiing.s2").strip()
    parts = [f"{date_str} {username} Instagram Update"]
    if clean_caption:
        parts.append(clean_caption)
    parts.append("#NMIXX #엔믹스\n#KYUJIN #규진")
    if extra_tags:
        parts.append(" ".join(extra_tags))

    return "\n\n".join(parts)