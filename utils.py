import re
import os
import requests
import logging
from logger import configure_logging
configure_logging()
from datetime import datetime
from urllib.parse import urlparse

# === Extract hashtags from caption ===
def extract_hashtags(caption):
    hashtags = re.findall(r"#\w+", caption)
    return " ".join(hashtags)

# === Format tweet text from post ===
def format_post_text(post):
    timestamp = (
        post.get("timestamp") or
        post.get("taken_at_timestamp") or
        ""
    )

    try:
        date_str = datetime.fromisoformat(timestamp).strftime("[%y%m%d]")
    except Exception as e:
        logging.warning(f"Could not format timestamp: {e}")
        date_str = "[UnknownDate]"

    caption = post.get("caption") or post.get("text") or ""
    hashtags = extract_hashtags(caption)
    clean_caption = re.sub(r"#\w+", "", caption).strip()

    return f"{date_str} #KYUJIN Instagram Post\n{clean_caption}\n{hashtags}"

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