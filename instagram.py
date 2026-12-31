import requests
import re
import html
import json
import logging
from datetime import datetime, timedelta, timezone
from bs4 import BeautifulSoup
from config import APIFY_API_URL, LAST_POST_FILE
from playwright.sync_api import sync_playwright
from requests.utils import requote_uri

# === Utility: Read last post ID ===
def get_last_posted_id():
    if not LAST_POST_FILE or not LAST_POST_FILE.strip():
        return ""
    try:
        return open(LAST_POST_FILE, "r", encoding="utf-8").read().strip()
    except Exception as e:
        logging.warning(f"Failed to read last post ID: {e}")
        return ""

# === Utility: Write last post ID ===
def set_last_posted_id(post_id):
    try:
        with open(LAST_POST_FILE, "w", encoding="utf-8") as f:
            f.write(str(post_id))
        logging.info(f"Updated last post ID to: {post_id}")
    except Exception as e:
        logging.error(f"Error writing last post ID: {e}")

def _parse_timestamp(ts):
    if not ts:
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None

def _post_sort_key(post):
    dt = _parse_timestamp(post.get("timestamp"))
    ts_val = dt.timestamp() if dt else 0.0
    try:
        id_val = int(post.get("id") or 0)
    except (ValueError, TypeError):
        id_val = 0
    return (ts_val, id_val)

# === Validate freshness / relevance ===
def is_valid_post(post, days_threshold=3):
    is_pinned = post.get("isPinned", False)
    post_time = _parse_timestamp(post.get("timestamp"))
    if not post_time:
        return False

    now = datetime.now(timezone.utc)
    if is_pinned and (now - post_time > timedelta(days=days_threshold)):
        return False

    return True

# === Fetch latest Instagram post via Apify ===
def fetch_latest_instagram_post():
    try:
        res = requests.get(APIFY_API_URL, timeout=10)
        res.raise_for_status()
        posts = res.json()
        posts = sorted(posts, key=_post_sort_key, reverse=True)

        last_id = get_last_posted_id()
        try:
            last_id_int = int(last_id)
        except (ValueError, TypeError):
            last_id_int = None

        for post in posts:
            post_id = post.get("id")
            if not post.get("url") or not is_valid_post(post):
                continue
            if last_id_int is not None:
                try:
                    if int(post_id) <= last_id_int:
                        continue
                except (ValueError, TypeError):
                    if str(post_id) == last_id:
                        continue
            elif last_id and str(post_id) == last_id:
                continue
            return post

        logging.info("No new valid post found.")
        return None

    except Exception as e:
        logging.error(f"Error fetching Apify data: {e}")
        return None

# === Utility: Extract Instagram shortcode from URL ===
def extract_shortcode(url: str) -> str:
    match = re.search(r"instagram\.com\/p\/([^\/\?]+)", url)
    if not match:
        raise ValueError(f"Invalid Instagram post URL: {url}")
    return match.group(1)

# === Primary fallback: Instagram GraphQL API for full‐res media ===
def fetch_graphql_media(shortcode: str):
    api_url = f"https://www.instagram.com/p/{shortcode}/?__a=1&__d=dis"
    resp = requests.get(api_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    resp.raise_for_status()
    data = resp.json()["graphql"]["shortcode_media"]

    urls = []
    # Single video?
    if data.get("is_video") and data.get("video_url"):
        urls.append(data["video_url"])
    # Single image
    elif not data.get("is_video"):
        dr = data.get("display_resources", [])
        if dr:
            urls.append(dr[-1]["src"])

    # Carousel items
    for edge in data.get("edge_sidecar_to_children", {}).get("edges", []):
        node = edge.get("node", {})
        if node.get("is_video") and node.get("video_url"):
            urls.append(node["video_url"])
        else:
            dr = node.get("display_resources", [])
            if dr:
                urls.append(dr[-1]["src"])

    return urls

def _best_display_url(post):
    dr = post.get("displayResources") or post.get("display_resources") or []
    if dr:
        best = sorted(dr, key=lambda r: r.get("configWidth", 0))[-1].get("src")
        if best:
            return best
    return post.get("displayUrl") or ""

# === Fallback: Apify‐provided JSON fields ===
def from_apify(post):
    media = []
    typename     = post.get("__typename")
    product_type = post.get("productType", "")
    post_type    = post.get("type", "")

    # Video or Reels
    if post_type == "Video" or product_type == "clips" or typename == "GraphVideo":
        if post.get("videoUrl"):
            return [post["videoUrl"]]
        return []

    # Single image
    if typename == "GraphImage" or post_type == "Image":
        best = _best_display_url(post)
        return [best] if best else []

    # Carousel
    if typename == "GraphSidecar" or post_type == "Sidecar":
        edges = post.get("edge_sidecar_to_children", {}).get("edges", [])
        for edge in edges:
            node = edge.get("node", {})
            if node.get("is_video") and node.get("videoUrl"):
                media.append(node["videoUrl"])
            else:
                best = _best_display_url(node)
                if best:
                    media.append(best)
        if media:
            return media
        return from_child_posts(post)

    return media

# === Fallback: child‐posts logic (if you repost from multiple accounts) ===
def from_child_posts(post):
    media = []
    for child in post.get("childPosts", []):
        if child.get("isVideo") and child.get("videoUrl"):
            media.append(child["videoUrl"])
        else:
            best = _best_display_url(child)
            if best:
                media.append(best)
    return media

def filter_by_resolution_and_pattern(
    urls: list[str],
    min_px: int = 600
) -> list[str]:
    """
    - Allow CDN domains: cdninstagram.com or fbcdn.net
    - Require a size token s<width>x<height> where width >= min_px
    - Require the post-media path segment (/t51.<…>/)
    """
    filtered: list[str] = []
    for url in urls:
        # 1) Domain sanity check
        if not any(d in url for d in ("cdninstagram.com", "fbcdn.net")):
            continue

        # 2) Resolution check: match s<width>x<height> anywhere
        m = re.search(r"s(\d+)x(\d+)", url)
        if not m or int(m.group(1)) < min_px:
            continue

        # 3) Path pattern for main post media (carousels/videos all include t51.)
        if not re.search(r"/t51\.\d+-\d+/", url):
            continue

        filtered.append(url)

    return filtered

# === Last‐ditch Playwright scrape with OG‐meta & JSON fallbacks ===
def from_playwright(page_url: str) -> list[str]:
    """
    1) window._sharedData JSON
    2) __NEXT_DATA__ JSON
    3) <img srcset> parsing + <video> src
    4) OG meta tags (last resort)
    """
    media_urls: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(page_url, timeout=60000)
        page.wait_for_load_state("networkidle")

        # ── 1) window._sharedData ────────────────────────────────────────
        try:
            shared = page.evaluate("window._sharedData || null")
            m = shared["entry_data"]["PostPage"][0]["graphql"]["shortcode_media"]
            u = m.get("display_url") or m.get("video_url")
            if u:
                media_urls.append(u)
            for edge in m.get("edge_sidecar_to_children", {}).get("edges", []):
                node = edge["node"]
                u = node.get("display_url") or node.get("video_url")
                if u:
                    media_urls.append(u)
        except Exception as e:
            logging.debug(f"_sharedData JSON failed: {e}")
        if media_urls:
            browser.close()
            return media_urls

        # ── 2) __NEXT_DATA__ ──────────────────────────────────────────────
        try:
            script = page.query_selector("script#__NEXT_DATA__")
            if script:
                data = json.loads(script.text_content() or "{}")
                m = data["props"]["pageProps"]["graphql"]["shortcode_media"]
                u = m.get("display_url") or m.get("video_url")
                if u:
                    media_urls.append(u)
                for edge in m.get("edge_sidecar_to_children", {}).get("edges", []):
                    node = edge["node"]
                    u = node.get("display_url") or node.get("video_url")
                    if u:
                        media_urls.append(u)
        except Exception as e:
            logging.debug(f"__NEXT_DATA__ JSON failed: {e}")
        if media_urls:
            browser.close()
            return media_urls

        # ── 3) srcset + video ─────────────────────────────────────────────
        try:
            page.wait_for_selector("img[srcset], video[src]", timeout=8000)
        except Exception:
            logging.debug("No srcset/video tags found in time.")

        for img in page.query_selector_all("img[srcset]"):
            srcset = img.get_attribute("srcset") or ""
            choices: list[tuple[int, str]] = []
            for entry in srcset.split(","):
                parts = entry.strip().split(" ")
                if len(parts) != 2:
                    continue
                url_part, size_part = parts
                try:
                    w = int(size_part.rstrip("w"))
                except ValueError:
                    continue
                choices.append((w, url_part))
            if choices:
                media_urls.append(max(choices, key=lambda x: x[0])[1])
                continue
            if src := img.get_attribute("src"):
                media_urls.append(src)

        for vid in page.query_selector_all("video[src]"):
            if src := vid.get_attribute("src"):
                media_urls.append(src)

        if media_urls:
            browser.close()
            return media_urls

        # ── 4) OG meta tags (last resort) ─────────────────────────────────
        metas = page.query_selector_all(
            "meta[property='og:image'], meta[property='og:video']"
        )
        for m in metas:
            if url := m.get_attribute("content"):
                media_urls.append(url)

        browser.close()
        return media_urls

def clean_url_for_requests(url: str) -> str:
    """
    1) Unescape HTML entities: &amp; → &
    2) Percent-encode non-ASCII / punctuation
    """
    unescaped = html.unescape(url)
    return requote_uri(unescaped)

def download_via_og(shortcode: str) -> list[str]:
    post_url = f"https://www.instagram.com/p/{shortcode}/"
    try:
        resp = requests.get(post_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        meta = soup.select_one('meta[property="og:video"]') or soup.select_one('meta[property="og:image"]')
        if not meta or not meta.get("content"):
            return []
        og_clean = clean_url_for_requests(meta["content"])
        r = requests.head(og_clean, timeout=10)
        r.raise_for_status()
        return [og_clean]
    except Exception as e:
        logging.error(f"OG lookup failed for {shortcode}: {e}")
        return []

# === Orchestrator: try each in turn ===
def extract_media(post, min_px=600):
    shortcode = extract_shortcode(post["url"])

    # 0) GraphQL
    try:
        gql = fetch_graphql_media(shortcode)
        logging.debug(f"GraphQL URLs: {gql}")
        if gql:
            return gql
    except Exception as e:
        logging.warning(f"GraphQL fetch failed: {e}")

    # 1) Apify JSON
    apify = from_apify(post)
    logging.debug(f"Apify URLs: {apify}")
    if apify:
        try:
            h = requests.head(apify[0], timeout=5)
            if h.status_code == 403:
                raise RuntimeError("Expired Apify URL")
        except Exception:
            logging.warning("Apify URL expired—falling back to Playwright")
        else:
            return apify

    # 2) Child posts
    child = from_child_posts(post)
    logging.debug(f"Child URLs: {child}")
    if child:
        return child

    # 3) Playwright fallback with resolution & path filter
    raw_urls = from_playwright(post["url"]) or []
    logging.debug(f"Playwright raw URLs: {raw_urls}")

    filtered = filter_by_resolution_and_pattern(raw_urls, min_px)
    logging.debug(f"Playwright filtered URLs: {filtered}")
    if filtered:
        return filtered

    # 4) OG fallback
    og_urls = download_via_og(shortcode)
    if og_urls:
        return og_urls

    # 5) All methods failed
    logging.warning(f"All media downloads failed for {shortcode}")
    return []