# instagram_stories.py

import os
import requests
from config import APIFY_STORY_API_URL


def _build_story_dataset_url() -> str:
    direct_url = (os.environ.get("APIFY_STORY_API_URL") or APIFY_STORY_API_URL or "").strip()
    if direct_url:
        return direct_url

    dataset_id = os.environ.get("APIFY_STORY_DATASET_ID", "").strip()
    if not dataset_id:
        raise ValueError("APIFY_STORY_API_URL or APIFY_STORY_DATASET_ID not set.")

    token = (
        os.environ.get("APIFY_TOKEN")
        or os.environ.get("APIFY_API_TOKEN")
        or ""
    ).strip()
    url = f"https://api.apify.com/v2/datasets/{dataset_id}/items?format=json&clean=true"
    if token:
        url += f"&token={token}"
    return url


def get_user_id(username: str) -> str:
    # Apify story actor resolves usernames internally; kept for compatibility.
    return username


def fetch_stories(uid_or_username: str) -> list:
    url = _build_story_dataset_url()
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    rows = resp.json()

    target = (uid_or_username or "").strip().lower()
    items = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("recordType") == "runSummary":
            continue
        row_user = (row.get("username") or "").strip().lower()
        if target and row_user and row_user != target:
            continue
        if row.get("status") not in (None, "ok"):
            continue

        stories = row.get("stories") or []
        for s in stories:
            if not isinstance(s, dict):
                continue
            item = dict(s)
            item.setdefault("username", row.get("username") or uid_or_username)
            items.append(item)

    items.sort(key=lambda x: x.get("takenAt") or x.get("taken_at") or 0)
    return items


def parse_stories(items: list) -> list:
    stories = []
    for s in items:
        story_id = str(s.get("id") or "").strip()
        if not story_id:
            continue

        media_type = (s.get("mediaType") or "").lower()
        video_url = s.get("videoUrl")
        image_url = s.get("imageUrl")

        if media_type == "video" and video_url:
            url = video_url
            kind = "video"
        elif image_url:
            url = image_url
            kind = "image"
        elif video_url:
            url = video_url
            kind = "video"
        else:
            # Fallback if legacy IG payload ever arrives
            ig_media = s.get("media_type")
            if ig_media == 2 and s.get("video_versions"):
                url = s["video_versions"][0]["url"]
                kind = "video"
            elif ig_media == 1:
                candidates = s.get("image_versions2", {}).get("candidates", [])
                if candidates and "url" in candidates[0]:
                    url = candidates[0]["url"]
                    kind = "image"
            else:
                url = None
                kind = None

        if url:
            stories.append({
                "id": story_id,
                "timestamp": s.get("takenAt") or s.get("taken_at") or 0,
                "type": kind,
                "url": url,
                "caption": s.get("accessibilityCaption") or "",
                "username": s.get("username") or "",
            })
    return stories