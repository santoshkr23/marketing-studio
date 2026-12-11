"""Create secrets/facebook.json and secrets/instagram.json for Marketing Studio.

Run on your own computer:  python tools/connect_meta.py
You need your Meta app's App ID and App secret, and a short-lived User access token from
the Graph API Explorer with these permissions: pages_show_list, pages_read_engagement,
pages_manage_posts, publish_video, business_management, instagram_basic,
instagram_content_publish. The script swaps it for a Page token that does not expire.
Nothing is sent anywhere except Meta.
"""
import getpass
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def graph(version, path, **params):
    url = f"https://graph.facebook.com/{version}/{path}?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        sys.exit("Meta returned: " + exc.read().decode(errors="replace"))


def save(name, data):
    out = Path("secrets") / name
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data, indent=2))
    if os.name != "nt":
        out.chmod(0o600)
    print("Saved", out.resolve())


def main():
    version = input("Graph API version [v23.0]: ").strip() or "v23.0"
    app_id = input("Meta App ID: ").strip()
    app_secret = getpass.getpass("Meta App secret (hidden): ").strip()
    short = getpass.getpass("User access token from Graph API Explorer (hidden): ").strip()

    long_lived = graph(version, "oauth/access_token", grant_type="fb_exchange_token", client_id=app_id,
                       client_secret=app_secret, fb_exchange_token=short)["access_token"]
    pages = graph(version, "me/accounts", access_token=long_lived,
                  fields="id,name,access_token,instagram_business_account{id,username}").get("data", [])
    if not pages:
        sys.exit("No Facebook Pages found. Give the token pages_show_list and select your Page when asked.")
    for number, page in enumerate(pages, 1):
        print(f"{number}. {page['name']} ({page['id']})")
    page = pages[int(input("Page number: ") or 1) - 1] if len(pages) > 1 else pages[0]

    save("facebook.json", {"graph_version": version, "account_id": page["id"], "access_token": page["access_token"]})
    account = page.get("instagram_business_account")
    if not account:
        print("This Page has no linked Instagram professional account, so instagram.json was not created.")
        return
    url = input("Public https address of your studio (e.g. https://studio.pdftool4u.com): ").strip().rstrip("/")
    save("instagram.json", {"graph_version": version, "account_id": account["id"],
                            "access_token": page["access_token"], "public_studio_url": url})
    print(f"Instagram account: @{account.get('username', account['id'])}. Keep these files private.")


if __name__ == "__main__":
    main()
