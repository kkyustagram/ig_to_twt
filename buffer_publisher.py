import base64
import mimetypes
import os
import time
from typing import Iterable, List, Optional
import requests

GQL_URL = "https://api.buffer.com"
UPLOAD_URL = "https://uploads.buffer.com/uploads"


def _api_key() -> str:
    key = os.environ.get("BUFFER_API_KEY", "").strip()
    if not key:
        raise RuntimeError("BUFFER_API_KEY is missing from environment")
    return key


def _gql_headers() -> dict:
    return {
        "Authorization": f"Bearer {_api_key()}",
        "Content-Type": "application/json",
    }


def _graphql(query: str, variables: Optional[dict] = None) -> dict:
    resp = requests.post(
        GQL_URL,
        headers=_gql_headers(),
        json={"query": query, "variables": variables or {}},
        timeout=60,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("errors"):
        raise RuntimeError(f"Buffer GraphQL errors: {payload['errors']}")
    return payload["data"]


def upload_asset(file_path: str, org_id: Optional[str] = None) -> str:
    """Upload a local image/video via tus and return Buffer's asset ID."""
    org_id = org_id or os.environ.get("BUFFER_ORG_ID", "").strip()
    if not org_id:
        raise RuntimeError("BUFFER_ORG_ID is missing from environment")

    file_size = os.path.getsize(file_path)
    filename = os.path.basename(file_path)
    mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

    meta_parts = [
        f"filename {base64.b64encode(filename.encode('utf-8')).decode('ascii')}",
        f"organizationId {base64.b64encode(org_id.encode('utf-8')).decode('ascii')}",
        f"filetype {base64.b64encode(mime_type.encode('utf-8')).decode('ascii')}",
    ]

    headers = {
        "Authorization": f"Bearer {_api_key()}",
        "Tus-Resumable": "1.0.0",
        "Content-Type": "application/offset+octet-stream",
        "Upload-Length": str(file_size),
        "Upload-Metadata": ",".join(meta_parts),
    }

    with open(file_path, "rb") as f:
        resp = requests.post(UPLOAD_URL, headers=headers, data=f, timeout=180)
    resp.raise_for_status()

    # tus often returns 201 with Location header containing the asset/upload ID,
    # or JSON depending on gateway config.
    asset_id = None
    if resp.content:
        try:
            body = resp.json()
            asset_id = body.get("id") or body.get("data", {}).get("id")
        except ValueError:
            pass

    if not asset_id:
        location = resp.headers.get("Location") or resp.headers.get("location")
        if location:
            asset_id = location.rstrip("/").split("/")[-1]

    if not asset_id:
        raise RuntimeError(f"Could not determine asset ID from upload ({resp.status_code})")

    return asset_id


def wait_for_asset_ready(asset_id: str, timeout_s: int = 90, poll_s: float = 3.0) -> None:
    """Poll asset status if assets:read scope is enabled; skip cleanly if restricted."""
    query = """
    query AssetStatus($id: ID!) {
      asset(id: $id) {
        id
        status
      }
    }
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            data = _graphql(query, {"id": asset_id})
        except RuntimeError:
            # If the key lacks assets:read or schema differs, don't block posting.
            return
        asset = data.get("asset") or {}
        status = (asset.get("status") or "").upper()
        if status in ("READY", "PROCESSED", "COMPLETED", ""):
            return
        if status in ("FAILED", "ERROR"):
            raise RuntimeError(f"Buffer asset {asset_id} failed processing: {asset}")
        time.sleep(poll_s)


def create_post(
    text: str,
    channel_id: Optional[str] = None,
    image_asset_ids: Optional[Iterable[str]] = None,
    video_asset_ids: Optional[Iterable[str]] = None,
    mode: str = "addToQueue",
) -> str:
    """Create a post on Buffer and return the created post ID."""
    channel_id = channel_id or os.environ.get("BUFFER_X_CHANNEL_ID", "").strip()
    if not channel_id:
        raise RuntimeError("BUFFER_X_CHANNEL_ID is missing from environment")

    assets_input = []
    for aid in (image_asset_ids or []):
        assets_input.append({"image": {"id": aid}})
    for aid in (video_asset_ids or []):
        assets_input.append({"video": {"id": aid}})

    mutation = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post {
            id
            text
          }
        }
        ... on MutationError {
          message
        }
      }
    }
    """

    post_input = {
        "text": text,
        "channelId": channel_id,
        "schedulingType": "automatic",
        "mode": mode,
    }
    if assets_input:
        post_input["assets"] = assets_input

    data = _graphql(mutation, {"input": post_input})
    result = data["createPost"]
    if "message" in result:
        raise RuntimeError(f"Buffer createPost error: {result['message']}")
    return result["post"]["id"]


def publish_media_post(
    text: str,
    file_paths: List[str],
    mode: str = "addToQueue",
    channel_id: Optional[str] = None,
    org_id: Optional[str] = None,
) -> str:
    """Upload local files (images or a single video) and create a Buffer post."""
    video_exts = {".mp4", ".mov", ".m4v", ".webm"}
    image_ids: List[str] = []
    video_ids: List[str] = []

    for path in file_paths:
        ext = os.path.splitext(path)[1].lower()
        asset_id = upload_asset(path, org_id=org_id)
        wait_for_asset_ready(asset_id)
        if ext in video_exts:
            video_ids.append(asset_id)
        else:
            image_ids.append(asset_id)

    # X/Buffer posts generally mix either video or up to 4 images, not both.
    if video_ids and image_ids:
        image_ids = []

    return create_post(
        text=text,
        channel_id=channel_id,
        image_asset_ids=image_ids[:4] if image_ids else None,
        video_asset_ids=video_ids[:1] if video_ids else None,
        mode=mode,
    )