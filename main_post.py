import logging
import os

from logger import configure_logging
from instagram import fetch_latest_instagram_post, extract_media, is_valid_post, extract_shortcode
from twitter import post_media_thread
from media_handler import group_media, download_media
from profile_pic import check_and_post_profile_pic

configure_logging()

BUFFER_POST_MODE = os.getenv("BUFFER_POST_MODE", "addToQueue").strip() or "addToQueue"


def run_post_flow():
    logging.info("Checking for profile picture updates…")
    check_and_post_profile_pic(mode=BUFFER_POST_MODE)

    logging.info("🔎 Checking for new Instagram posts…")
    post = fetch_latest_instagram_post()

    if not post or not is_valid_post(post):
        logging.info("No valid post found.")
        return

    logging.debug(f"Fetched post URL: {post.get('url')}")

    # 1. Extract the shortcode from the URL
    shortcode = extract_shortcode(post["url"])
    logging.debug(f"Shortcode: {shortcode}")

    logging.info("✅ New post found. Extracting media…")
    media_items = extract_media(post)
    if not media_items:
        logging.warning("No media items to post.")
        return

    # 2. Download media files
    media_paths = []
    for media_url in media_items:
        local_path = download_media(media_url)
        if not local_path or not os.path.exists(local_path):
            logging.warning(f"Failed to download {media_url}")
            continue
        media_paths.append(local_path)

    if not media_paths:
        logging.warning("All media downloads failed.")
        return

    # 3. Group and publish via Buffer
    grouped_paths = group_media(media_paths)
    logging.info(f"📤 Sending to Buffer ({BUFFER_POST_MODE})…")
    post_media_thread(post, grouped_paths, mode=BUFFER_POST_MODE)


if __name__ == "__main__":
    run_post_flow()
