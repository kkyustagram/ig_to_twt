import logging
from logger import configure_logging
configure_logging()

import os
from instagram_stories import get_user_id, fetch_stories, parse_stories
from media_handler import download_structured_media
from twitter import post_story_to_twitter

# === Story ID Tracking ===
def get_posted_story_ids():
    try:
        with open("posted_stories.json", "r") as f:
            return set(line.strip() for line in f)
    except FileNotFoundError:
        return set()

def add_posted_story_ids(ids):
    with open("posted_stories.json", "a") as f:
        for story_id in ids:
            f.write(story_id + "\n")

# === Main Story Flow ===
def run_story_flow():
    logging.info("📸 Checking for new Instagram stories...")

    username = os.environ.get("INSTAGRAM_USERNAME")
    if not username:
        logging.error("❌ INSTAGRAM_USERNAME not set.")
        return

    try:
        uid = get_user_id(username)
        logging.info(f"🔍 Found user ID: {uid}")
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

        post_story_to_twitter(story, [local_path])
        new_ids.append(story["id"])

    if new_ids:
        add_posted_story_ids(new_ids)
        logging.info(f"✅ Posted {len(new_ids)} new stories.")

if __name__ == "__main__":
    run_story_flow()
