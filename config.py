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
APIFY_DATASET_ID = os.getenv("APIFY_DATASET_ID")
LAST_POST_FILE = 'last_post_id.txt'
APIFY_API_URL = f'https://api.apify.com/v2/datasets/{APIFY_DATASET_ID}/items?format=json&clean=true&limit=10'

# === Media ===
DOWNLOAD_DIR = "downloaded"