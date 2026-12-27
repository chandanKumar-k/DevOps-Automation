"""Verify the API, the built page and the actual entry bundle served on localhost."""
import json
import re
import sys
import time
from pathlib import Path
from urllib.request import urlopen


def read(path):
    with urlopen(f"http://127.0.0.1:{int(sys.argv[1])}{path}", timeout=3) as response:
        return response.read()


root = Path(__file__).resolve().parents[1]
dist = root / "frontend/dist"
for attempt in range(30):
    try:
        if json.loads(read("/api/health")).get("status") != "ok":
            raise ValueError("Unexpected API status")
        html = read("/")
        if html != (dist / "index.html").read_bytes():
            raise ValueError("Server returned a different build")
        entry = re.search(r'src="(/assets/[A-Za-z0-9_.-]+[.]js)"', html.decode())
        if not entry or read(entry[1]) != (dist / entry[1][1:]).read_bytes():
            raise ValueError("Entry bundle missing or stale")
        print("Healthy DriveDesk release", (root / "REVISION").read_text().strip())
        break
    except (OSError, ValueError):
        if attempt == 29:
            raise
        time.sleep(1)
