import os
import re
import mimetypes
import logging
import requests
import html
from logger import configure_logging
configure_logging()
from pathlib import Path
from uuid import uuid4
from PIL import Image
from datetime import datetime
from config import DOWNLOAD_DIR

def get_full_image_url(shortcode):
    try:
        api = f"https://www.instagram.com/p/{shortcode}/?__a=1&__d=dis"
        resp = requests.get(api, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        data = resp.json()
        resources = data["graphql"]["shortcode_media"]["display_resources"]
        return resources[-1]["src"]
    except Exception as e:
        logging.warning(f"GraphQL fetch failed ({e}); falling back to OG image.")
    page = requests.get(f"https://www.instagram.com/p/{shortcode}/",
                        headers={"User-Agent": "Mozilla/5.0"})
    og = re.search(r'<meta property="og:image" content="([^"]+)"', page.text)
    if not og:
        raise RuntimeError("Could not find og:image on page.")
    return re.sub(r"/s\d+x\d+/", "/", og.group(1))


def download_media(url):
    url = html.unescape(url)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.instagram.com/",
    }
    try:
        r = requests.get(url, headers=headers, stream=True, timeout=15)
        r.raise_for_status()
        ext = mimetypes.guess_extension(r.headers.get("Content-Type", "").lower())
        if ext not in [".jpg", ".jpeg", ".png", ".mp4"]:
            logging.warning(f"Unsupported content type: {ext}")
            return None
        filename = f"{uuid4()}{ext}"
        os.makedirs(DOWNLOAD_DIR, exist_ok=True)
        filepath = os.path.join(DOWNLOAD_DIR, filename)
        with open(filepath, "wb") as f:
            for chunk in r.iter_content(8192):
                if chunk:
                    f.write(chunk)
        if ext in [".jpg", ".jpeg", ".png"]:
            validate_and_fix_image(filepath)
        logging.info(f"Downloaded: {filepath}, Size: {os.path.getsize(filepath)} bytes")
        return filepath
    except Exception as e:
        logging.error(f"Download failed for {url}: {e}")
        return None

def fetch_and_download_instagram_media(shortcode):
    url = get_full_image_url(shortcode)
    return download_media(url)

def validate_and_fix_image(path):
    try:
        img = Image.open(path).convert("RGB")
        img.save(path, format="JPEG")
        logging.info(f"Image validated and saved: {path}")
    except Exception as e:
        logging.error(f"Image validation failed for {path}: {e}")

def download_structured_media(url, media_type: str, is_story: bool) -> str:
    """
    Downloads media into a structured folder:
    - DOWNLOAD_DIR/stories/YYYY-MM-DD/
    - DOWNLOAD_DIR/posts/YYYY-MM-DD/

    Returns local file path or None.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    subfolder = "stories" if is_story else "posts"
    folder_path = os.path.join(DOWNLOAD_DIR, subfolder, today)
    os.makedirs(folder_path, exist_ok=True)

    # Temporarily override DOWNLOAD_DIR for this call
    original_dir = DOWNLOAD_DIR
    try:
        globals()["DOWNLOAD_DIR"] = folder_path
        return download_media(url)
    finally:
        globals()["DOWNLOAD_DIR"] = original_dir

# === Group Media for Threading ===
def group_media(media_urls):
    grouped = []
    current_group = []

    for url in media_urls:
        is_video = ".mp4" in url or "video" in url
        if is_video:
            # Flush any pending images before video
            if current_group:
                grouped.append(current_group)
                current_group = []
            grouped.append([url])
        else:
            current_group.append(url)
            if len(current_group) == 4:
                grouped.append(current_group)
                current_group = []

    # 🎯 Extra filter: Remove stillshots if video already in batch
    filtered_grouped = []
    for group in grouped:
        has_video = any(".mp4" in m or "video" in m for m in group)
        if has_video:
            # Keep only video(s), discard fallback images
            filtered = [m for m in group if ".mp4" in m or "video" in m]
            filtered_grouped.append(filtered)
        else:
            filtered_grouped.append(group)

    if current_group:
        filtered_grouped.append(current_group)

    logging.info(f"Grouped into {len(filtered_grouped)} batches for Twitter thread.")
    return filtered_grouped