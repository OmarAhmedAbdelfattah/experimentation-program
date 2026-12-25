"""
Runs every question in the project's Metabase collection through the API and prints the first rows, so dashboard
numbers can be compared with the notebooks. Fails if a question errors or returns nothing.
"""

import os
import sys

import requests

URL = os.getenv("MB_URL", "http://localhost:3000")
EMAIL = os.getenv("MB_ADMIN_EMAIL", "admin@example.com")
PASSWORD = os.getenv("MB_ADMIN_PASSWORD", "Analytics-2026")
COLLECTION = os.getenv("MB_COLLECTION", "Experimentation program")


def main(rows=6):
    s = requests.Session()
    s.headers["X-Metabase-Session"] = s.post(f"{URL}/api/session", json={"username": EMAIL, "password": PASSWORD}).json()["id"]
    coll = next(c["id"] for c in s.get(f"{URL}/api/collection").json() if c.get("name") == COLLECTION and not c.get("archived"))
    cards = [c for c in s.get(f"{URL}/api/card", params={"f": "all"}).json() if c.get("collection_id") == coll and not c.get("archived")]
    failed = 0
    for c in sorted(cards, key=lambda c: c["name"]):
        r = s.post(f"{URL}/api/card/{c['id']}/query").json()
        data = r.get("data", {})
        if r.get("error") or not data.get("rows"):
            failed += 1
            print(f"FAIL {c['name']}: {r.get('error')}")
            continue
        cols = [col["display_name"] for col in data["cols"]]
        print(f"\n== {c['name']} ({len(data['rows'])} rows)\n   " + " | ".join(cols))
        for row in data["rows"][:rows]:
            print("   " + " | ".join(str(v) for v in row))
    dashboards = [d for d in s.get(f"{URL}/api/dashboard", params={"f": "all"}).json() if d.get("collection_id") == coll]
    print(f"\n{len(cards)} questions, {len(dashboards)} dashboard(s) in collection '{COLLECTION}', {failed} failing")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
