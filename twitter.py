import os
import logging
from time import sleep
from datetime import datetime

from logger import configure_logging
configure_logging()

from media_handler import download_media, group_media
from instagram import set_last_posted_id
from utils import format_post_text
from buffer_publisher import create_post, publish_media_post

DEFAULT_BUFFER_MODE = os.getenv("BUFFER_POST_MODE", "addToQueue").strip() or "addToQueue"
MAX_IMAGES_PER_POST = 4


def _split_media_for_buffer(media_paths):
    """Separate videos from images and cap images at 4 per Buffer/X post."""
    video_exts = {".mp4", ".mov", ".m4v", ".webm"}
    existing = [p for p in media_paths if p and os.path.exists(p) and os.path.getsize(p) > 0]
    videos = [p for p in existing if os.path.splitext(p)[1].lower() in video_exts]
    images = [p for p in existing if os.path.splitext(p)[1].lower() not in video_exts]

    batches = []
    for v in videos:
        batches.append((True, [v]))
    for i in range(0, len(images), MAX_IMAGES_PER_POST):
        batches.append((False, images[i : i + MAX_IMAGES_PER_POST]))
    return batches


def _publish_buffer_item(text, media_paths=None, mode=None):
    mode = mode or DEFAULT_BUFFER_MODE
    media_paths = media_paths or []
    batches = _split_media_for_buffer(media_paths)

    if not batches:
        post_id = create_post(text=text, mode=mode)
        logging.info(f"Buffer text post created: {post_id}")
        return post_id

    last_id = None
    for is_video, batch in batches:
        files = batch[:1] if is_video else batch
        post_id = publish_media_post(text=text, file_paths=files, mode=mode)
        logging.info(f"Buffer media post created: {post_id}")
        last_id = post_id
        text = ""  # Avoid repeating full caption on overflow batches
    return last_id


# === Thread / Multi-Part Media Posts via Buffer ===
def post_media_thread(post, grouped_media_paths, mode=None):
    total_parts = len(grouped_media_paths)
    posted_count = 0
    base_text = format_post_text(post).strip()

    for i, media_paths in enumerate(grouped_media_paths):
        media_paths = [p for p in media_paths if os.path.exists(p)]
        if not media_paths:
            logging.warning(f"No media files for group {i + 1}")
            continue

        thread_count = f"{i + 1}/{total_parts}" if total_parts > 1 else ""
        if i == 0:
            post_text = f"{base_text}\n{thread_count}".strip() if thread_count else base_text
        else:
            post_text = f"#KYUJIN #규진\n{thread_count}".strip()

        try:
            buffer_post_id = _publish_buffer_item(text=post_text, media_paths=media_paths, mode=mode)
        except Exception as e:
            logging.error(f"Buffer posting failed on group {i + 1} — aborting: {e}")
            break

        if not buffer_post_id:
            logging.error(f"Buffer posting returned no ID on group {i + 1} — aborting.")
            break

        posted_count += 1
        sleep(2)

    if posted_count > 0 and post.get("id") is not None:
        set_last_posted_id(post["id"])
    else:
        logging.warning("Skipping set_last_posted_id because nothing was published to Buffer.")


def post_story_to_twitter(story_data, media_paths, mode=None):
    """
    Posts an Instagram Story via Buffer with a fixed caption.
    """
    ts = story_data.get("timestamp")
    readable_time = (
        datetime.fromtimestamp(ts).strftime("%b %d, %Y – %I:%M %p")
        if ts else "Unknown time"
    )
    caption = f"📸 Instagram Story\n🕒 {readable_time}\n\nCatch it before it disappears!"

    existing = [p for p in media_paths if os.path.exists(p)]
    if not existing:
        logging.warning("No story media files found.")
        return

    for i, media_path in enumerate(existing):
        text = caption if i == 0 else ""
        try:
            _publish_buffer_item(text=text, media_paths=[media_path], mode=mode)
        except Exception as e:
            logging.error(f"Buffer story posting failed — aborting: {e}")
            break
        sleep(2)

    # Optional: track posted story ID
    # set_last_posted_id(story_data["id"])