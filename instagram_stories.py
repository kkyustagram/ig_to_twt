# instagram_stories.py

import requests
import os

session = requests.Session()
session.headers.update({
    'User-Agent': 'Instagram 155.0.0.37.107 Android',
    'Accept': '*/*',
    'Cookie': 'sessionid=YOUR_SESSIONID;'  # Replace with actual session ID or use ENV variable
})

def get_user_id(username: str) -> str:
    url = f"https://i.instagram.com/api/v1/users/web_profile_info/?username={username}"
    resp = session.get(url)
    resp.raise_for_status()
    return resp.json()['data']['user']['id']

def fetch_stories(uid):
    sessionid = os.environ.get("INSTAGRAM_SESSIONID")

    headers = {
        "User-Agent": "Instagram 273.0.0.15.84 Android",
        "Cookie": f"sessionid={sessionid};",
        "X-IG-App-ID": "936619743392459",
        "Accept-Language": "en-US",
    }

    url = f"https://i.instagram.com/api/v1/feed/user/{uid}/story/"
    resp = requests.get(url, headers=headers)
    resp.raise_for_status()
    return resp.json().get('reel', {}).get('items', [])

def parse_stories(items: list) -> list:
    stories = []
    for s in items:
        media_type = s.get('media_type')
        url = None
        kind = None

        if media_type == 2 and s.get('video_versions'):
            url = s['video_versions'][0]['url']
            kind = 'video'
        elif media_type == 1:
            candidates = s.get('image_versions2', {}).get('candidates', [])
            if candidates and "url" in candidates[0]:
                url = candidates[0]['url']
                kind = 'image'

        if url:
            stories.append({
                'id': s['id'],
                'timestamp': s['taken_at'],
                'type': kind,
                'url': url
            })
    return stories