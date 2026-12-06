#!/usr/bin/env python3
"""One-time authorisation of the Google Health API for the newspaper.

Run it on your own computer (it opens a browser):

1. https://console.cloud.google.com -> create a project in **Personal mode**
   (you are its only user: no verification, tokens do not expire after 7 days).
2. Enable the "Google Health API". OAuth consent screen: add the scope
   googlehealth.health_metrics_and_measurements.readonly.
3. Credentials -> Create OAuth client ID -> type "Desktop app". Copy the
   client id and secret.
4. pip install requests && python scripts/google_health_auth.py <client_id> <client_secret>
5. Log in, allow read access to health metrics. The script prints three
   values; add them as environment variables (secrets) of the scheduled task's
   cloud environment: GOOGLE_HEALTH_CLIENT_ID, GOOGLE_HEALTH_CLIENT_SECRET,
   GOOGLE_HEALTH_REFRESH_TOKEN. Never commit them.
"""

import http.server
import secrets
import sys
import urllib.parse
import webbrowser

import requests

SCOPE = "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly"
PORT = 8765
REDIRECT = f"http://localhost:{PORT}/"


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    cid, secret = sys.argv[1], sys.argv[2]
    state = secrets.token_urlsafe(16)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state})
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab.")

        def log_message(self, *a):
            pass

    print("Opening the browser. If it does not open, visit:\n" + url)
    webbrowser.open(url)
    http.server.HTTPServer(("localhost", PORT), Handler).handle_request()
    if got.get("state") != state or "code" not in got:
        sys.exit(f"Authorisation failed: {got.get('error', 'no code')}")
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "code": got["code"], "client_id": cid, "client_secret": secret,
        "redirect_uri": REDIRECT, "grant_type": "authorization_code"}, timeout=30)
    r.raise_for_status()
    tok = r.json()
    if "refresh_token" not in tok:
        sys.exit("No refresh token returned; revoke the app's access and run again.")
    print("\nAdd these to the scheduled task's environment (as secrets):\n")
    print(f"GOOGLE_HEALTH_CLIENT_ID={cid}")
    print(f"GOOGLE_HEALTH_CLIENT_SECRET={secret}")
    print(f"GOOGLE_HEALTH_REFRESH_TOKEN={tok['refresh_token']}")


if __name__ == "__main__":
    main()
