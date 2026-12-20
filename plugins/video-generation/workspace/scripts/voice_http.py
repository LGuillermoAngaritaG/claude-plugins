"""Shared policy for paid speech requests. Never retry a request whose result is uncertain."""
import os
import sys
import time
import urllib.error
import urllib.request


def request(req, name, timeout):
    if os.getenv("VIDEO_OFFLINE") == "1":
        sys.exit(f"{name}: a take is missing. Offline mode prohibits cloud speech.")
    for attempt in range(4):
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 3:
                raise
            wait = (e.headers or {}).get("Retry-After", "").strip()
            if wait and (not wait.isdecimal() or int(wait) > 120):
                raise  # never retry sooner than the provider allows
            delay = int(wait) if wait else 2 ** (attempt + 1)
            e.close()
            print(f"{name}: rate limited, retrying in {delay}s", file=sys.stderr, flush=True)
            time.sleep(delay)
