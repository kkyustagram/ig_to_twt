import logging
from logger import configure_logging
configure_logging()

import os
from instagram_stories import get_user_id, fetch_stories, parse_stories
from media_handler import download_structured_media
from buffer_publisher import publish_media_post
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))


# === Story ID Tracking ===
def get_posted_story_ids():
    try:
        with open("posted_stories.json", "r", encoding="utf-8") as f:
            return set(line.strip() for line in f if line.strip())
    except FileNotFoundError:
        return set()


def add_posted_story_ids(ids):
    with open("posted_stories.json", "a", encoding="utf-8") as f:
        for story_id in ids:
            f.write(str(story_id).strip() + "\n")


def _format_story_date(ts) -> str:
    try:
        dt = datetime.fromtimestamp(int(ts), tz=KST)
        return dt.strftime("%y%m%d")
    except Exception:
        return datetime.now(KST).strftime("%y%m%d")


def _publish_story_via_buffer(story: dict, local_path: str) -> bool:
    username = (story.get("username") or os.environ.get("INSTAGRAM_USERNAME", "nmixx_official")).strip()
    date_str = _format_story_date(story.get("timestamp"))

    text = f"[{date_str}] {username} Instagram Story Update\n\n#NMIXX #엔믹스\n#KYUJIN #규진"

    mode = os.environ.get("BUFFER_POST_MODE", "addToQueue").strip() or "addToQueue"

    post_id = publish_media_post(text=text[:280], file_paths=[local_path], mode=mode)
    return bool(post_id)


# === Main Story Flow ===
def run_story_flow():
    logging.info("📸 Checking for new Instagram stories...")

    username = os.environ.get("INSTAGRAM_USERNAME") or "nmixx_official"

    try:
        uid = get_user_id(username)
        logging.info(f"🔍 Using story target: {uid}")
    except Exception as e:
        logging.error(f"❌ Failed to get user ID: {e}")
        return

    try:
        raw_items = fetch_stories(uid)
        logging.info(f"📦 Fetched {len(raw_items)} raw story items.")
    except Exception as e:
        logging.error(f"❌ Failed to fetch stories: {e}")
        return

    stories = parse_stories(raw_items)
    logging.info(f"✅ Parsed {len(stories)} usable stories.")

    if not stories:
        logging.info("📭 No new stories to post.")
        return

    posted_ids = get_posted_story_ids()
    new_ids = []

    for story in stories:
        if story["id"] in posted_ids:
            logging.info(f"⏩ Already posted: {story['id']}")
            continue

        local_path = download_structured_media(story["url"], story["type"], is_story=True)
        if not local_path:
            logging.warning(f"⚠️ Failed to download story: {story['id']}")
            continue

        try:
            ok = _publish_story_via_buffer(story, local_path)
        except Exception as e:
            logging.error(f"❌ Buffer publish failed for story {story['id']}: {e}")
            continue

        if ok:
            new_ids.append(story["id"])

    if new_ids:
        add_posted_story_ids(new_ids)
        logging.info(f"✅ Posted {len(new_ids)} new stories.")


if __name__ == "__main__":
    run_story_flow()