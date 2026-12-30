import os
import requests
from dotenv import load_dotenv

load_dotenv()

URL = "https://api.buffer.com"
HEADERS = {
    "Authorization": f"Bearer {os.environ['BUFFER_API_KEY']}",
    "Content-Type": "application/json",
}


def gql(query, variables=None):
    resp = requests.post(
        URL,
        headers=HEADERS,
        json={"query": query, "variables": variables or {}},
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]


orgs = gql("query GetOrganizations { account { organizations { id name } } }")["account"]["organizations"]
print("Organizations:", orgs)

for org in orgs:
    channels = gql(
        """
        query GetChannels($orgId: OrganizationId!) {
          channels(input: { organizationId: $orgId }) {
            id
            name
            displayName
            service
          }
        }
        """,
        {"orgId": org["id"]},
    )["channels"]
    print(f"Channels for {org['id']}:", channels)