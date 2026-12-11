"""Create secrets/youtube.json for Marketing Studio.

Run on your own computer:  python tools/connect_youtube.py
You need the Client ID and Client secret of a Google OAuth client of type "Desktop app"
with YouTube Data API v3 enabled. A browser window opens; sign in with the Google account
that owns the channel and allow access. Nothing is sent anywhere except Google.
"""
import getpass
import http.server
import json
import os
import secrets
import sys
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def post(url, data):
    request = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode())
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def get(url, token):
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def main():
    client_id = input("Google OAuth Client ID: ").strip()
    client_secret = getpass.getpass("Google OAuth Client secret (hidden): ").strip()
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if query.get("state", [""])[0] == state:
                result.update({key: values[0] for key, values in query.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab and go back to the terminal.")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{server.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent", "state": state})
    print("\nOpening your browser. If it does not open, paste this link into it:\n" + url + "\n")
    webbrowser.open(url)
    while "code" not in result and "error" not in result:
        server.handle_request()
    if "error" in result:
        sys.exit("Google returned: " + result["error"])

    tokens = post("https://oauth2.googleapis.com/token", {
        "code": result["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code"})
    if "refresh_token" not in tokens:
        sys.exit("Google did not return a refresh token. Remove the app's access at "
                 "https://myaccount.google.com/permissions and run this again.")
    channels = get("https://www.googleapis.com/youtube/v3/channels?part=id,snippet&mine=true",
                   tokens["access_token"]).get("items", [])
    if not channels:
        sys.exit("This Google account has no YouTube channel.")
    for number, channel in enumerate(channels, 1):
        print(f"{number}. {channel['snippet']['title']} ({channel['id']})")
    channel = channels[int(input("Channel number: ") or 1) - 1] if len(channels) > 1 else channels[0]
    kids = input("Are these videos made for kids? [y/N]: ").strip().lower() == "y"

    out = Path("secrets") / "youtube.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({
        "client_id": client_id, "client_secret": client_secret, "refresh_token": tokens["refresh_token"],
        "channel_id": channel["id"], "made_for_kids": kids}, indent=2))
    if os.name != "nt":
        out.chmod(0o600)
    print(f"\nSaved {out.resolve()} for channel {channel['snippet']['title']}. Keep this file private.")


if __name__ == "__main__":
    main()
