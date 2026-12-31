import os
from dotenv import load_dotenv

load_dotenv()  # Load values from .env

# === Twitter Auth ===
BEARER_TOKEN = os.getenv("BEARER_TOKEN")
CONSUMER_KEY = os.getenv("CONSUMER_KEY")
CONSUMER_SECRET = os.getenv("CONSUMER_SECRET")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
ACCESS_TOKEN_SECRET = os.getenv("ACCESS_TOKEN_SECRET")

# === Apify ===
APIFY_TOKEN = os.getenv("APIFY_TOKEN")
APIFY_POST_TASK_ID = os.getenv("APIFY_POST_TASK_ID")
APIFY_STORY_TASK_ID = os.getenv("APIFY_STORY_TASK_ID")
APIFY_DATASET_ID = os.getenv("APIFY_DATASET_ID")
APIFY_STORY_DATASET_ID = os.getenv("APIFY_STORY_DATASET_ID")
LAST_POST_FILE = 'last_post_id.txt'

if APIFY_POST_TASK_ID:
    _post_token_q = f"&token={APIFY_TOKEN}" if APIFY_TOKEN else ""
    APIFY_API_URL = (
        f"https://api.apify.com/v2/actor-tasks/{APIFY_POST_TASK_ID}/runs/last/dataset/items"
        f"?status=SUCCEEDED&format=json&clean=true&limit=10{_post_token_q}"
    )
else:
    APIFY_API_URL = (
        f"https://api.apify.com/v2/datasets/{APIFY_DATASET_ID}/items"
        f"?format=json&clean=true&limit=10"
    )

if APIFY_STORY_TASK_ID:
    _story_token_q = f"&token={APIFY_TOKEN}" if APIFY_TOKEN else ""
    APIFY_STORY_API_URL = (
        f"https://api.apify.com/v2/actor-tasks/{APIFY_STORY_TASK_ID}/runs/last/dataset/items"
        f"?status=SUCCEEDED&format=json&clean=true{_story_token_q}"
    )
elif APIFY_STORY_DATASET_ID:
    APIFY_STORY_API_URL = (
        f"https://api.apify.com/v2/datasets/{APIFY_STORY_DATASET_ID}/items"
        f"?format=json&clean=true"
    )
else:
    APIFY_STORY_API_URL = ""

# === Media ===
DOWNLOAD_DIR = "downloaded"