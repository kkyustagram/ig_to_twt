import hashlib
import logging
import os
from datetime import datetime, timedelta, timezone

import requests
from buffer_publisher import publish_media_post
from config import APIFY_API_URL

KST = timezone(timedelta(hours=9))
AVATAR_HASH_FILE = "last_avatar_hash.txt"
AVATAR_TEMP_PATH = "downloaded/profile_pic.jpg"


def _profile_dataset_url() -> str:
    explicit_url = (os.getenv("APIFY_PROFILE_API_URL") or "").strip()
    if explicit_url:
        return explicit_url

    token = (os.getenv("APIFY_TOKEN") or "").strip()
    task_id = (os.getenv("APIFY_PROFILE_TASK_ID") or "").strip()
    if token and task_id:
        return (
            f"https://api.apify.com/v2/actor-tasks/{task_id}"
            f"/runs/last/dataset/items?status=SUCCEEDED&token={token}"
        )

    return APIFY_API_URL or ""


def _get_saved_hash() -> str:
    try:
        with open(AVATAR_HASH_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def _save_hash(digest: str) -> None:
    with open(AVATAR_HASH_FILE, "w", encoding="utf-8") as f:
        f.write(digest)


def check_and_post_profile_pic(mode: str = "addToQueue") -> bool:
    dataset_url = _profile_dataset_url()
    if not dataset_url:
        return False

    try:
        resp = requests.get(dataset_url, timeout=15)
        resp.raise_for_status()
        rows = resp.json()
    except Exception as e:
        logging.warning(f"Profile pic check failed (Apify fetch): {e}")
        return False

    pic_url = ""
    username = (os.getenv("INSTAGRAM_USERNAME") or "kyujiing.s2").strip() or "kyujiing.s2"

    for row in rows:
        if not isinstance(row, dict):
            continue
        url = (
            row.get("profilePicUrlHD")
            or row.get("profilePicUrl")
            or row.get("ownerProfilePicUrl")
            or ""
        ).strip()
        if url:
            pic_url = url
            username = (
                row.get("username")
                or row.get("ownerUsername")
                or username
            ).strip()
            break

    if not pic_url:
        logging.info("No profilePicUrlHD / profilePicUrl found in dataset.")
        return False

    try:
        img_resp = requests.get(pic_url, timeout=20)
        img_resp.raise_for_status()
        content_type = img_resp.headers.get("Content-Type", "")
        img_bytes = img_resp.content
    except Exception as e:
        logging.warning(f"Failed to download profile pic: {e}")
        return False

    if not content_type.startswith("image/") or len(img_bytes) < 1000:
        logging.warning(
            f"Skipping invalid profile pic response ({content_type}, {len(img_bytes)} bytes)."
        )
        return False

    new_hash = hashlib.sha256(img_bytes).hexdigest()
    old_hash = _get_saved_hash()

    if new_hash == old_hash:
        logging.info("Profile picture unchanged.")
        return False

    os.makedirs(os.path.dirname(AVATAR_TEMP_PATH), exist_ok=True)
    with open(AVATAR_TEMP_PATH, "wb") as f:
        f.write(img_bytes)

    date_str = datetime.now(KST).strftime("%y%m%d")
    text = (
        f"[{date_str}] {username} Instagram Profile Picture Update\n\n"
        "#NMIXX #엔믹스\n"
        "#KYUJIN #규진"
    )

    post_id = publish_media_post(text=text[:280], file_paths=[AVATAR_TEMP_PATH], mode=mode)
    if post_id:
        _save_hash(new_hash)
        logging.info(f"Updated HD profile picture posted (hash: {new_hash[:8]}...).")
        return True

    return False
