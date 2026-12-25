"""
Sets up Metabase from code: first-run setup, the Postgres connection, every question in metabase/questions/
and every dashboard in metabase/dashboards/. Idempotent: objects are matched by name and updated in place.

The open-source edition has no serialization (export/import of content), so the dashboards live here as JSON.
"""

import json
import os
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
URL = os.getenv("MB_URL", "http://localhost:3000")
EMAIL = os.getenv("MB_ADMIN_EMAIL", "admin@example.com")
PASSWORD = os.getenv("MB_ADMIN_PASSWORD", "Analytics-2026")
DB_NAME = os.getenv("MB_DB_NAME", "Analytics marts")
COLLECTION = os.getenv("MB_COLLECTION", "Experimentation program")


def wait_until_up(timeout=300):
    start = time.time()
    while time.time() - start < timeout:
        try:
            if requests.get(f"{URL}/api/health", timeout=5).json().get("status") == "ok":
                return
        except requests.RequestException:
            pass
        time.sleep(5)
    raise SystemExit("Metabase did not come up")


def session() -> requests.Session:
    s = requests.Session()
    props = s.get(f"{URL}/api/session/properties").json()
    if not props.get("has-user-setup"):
        s.post(f"{URL}/api/setup", json={
            "token": props["setup-token"],
            "user": {"email": EMAIL, "password": PASSWORD, "first_name": "Analytics", "last_name": "Admin"},
            "prefs": {"site_name": "Analytics", "allow_tracking": False},
        }).raise_for_status()
    r = s.post(f"{URL}/api/session", json={"username": EMAIL, "password": PASSWORD})
    r.raise_for_status()
    s.headers["X-Metabase-Session"] = r.json()["id"]
    return s


def database(s) -> int:
    details = {"host": os.getenv("MB_PG_HOST", "postgres"), "port": 5432, "dbname": os.getenv("PG_DB", "experiments"),
               "user": os.getenv("PG_USER", "analytics"), "password": os.getenv("PG_PASSWORD", "analytics"),
               "schema-filters-type": "inclusion", "schema-filters-patterns": "marts"}
    found = [d for d in s.get(f"{URL}/api/database").json()["data"] if d["name"] == DB_NAME]
    if found:
        db_id = found[0]["id"]
        s.put(f"{URL}/api/database/{db_id}", json={"details": details}).raise_for_status()
    else:
        r = s.post(f"{URL}/api/database", json={"engine": "postgres", "name": DB_NAME, "details": details})
        r.raise_for_status()
        db_id = r.json()["id"]
    s.post(f"{URL}/api/database/{db_id}/sync_schema")
    return db_id


def collection(s) -> int:
    for c in s.get(f"{URL}/api/collection").json():
        if c.get("name") == COLLECTION and not c.get("archived"):
            return c["id"]
    return s.post(f"{URL}/api/collection", json={"name": COLLECTION, "color": "#509EE3"}).json()["id"]


def upsert_cards(s, db_id, coll_id) -> dict:
    existing = {c["name"]: c["id"] for c in s.get(f"{URL}/api/card", params={"f": "all"}).json()
                if c.get("collection_id") == coll_id and not c.get("archived")}
    ids = {}
    for path in sorted((ROOT / "metabase" / "questions").glob("*.json")):
        q = json.loads(path.read_text())
        body = {"name": q["name"], "description": q.get("description"), "display": q["display"],
                "collection_id": coll_id, "visualization_settings": q.get("visualization_settings", {}),
                "dataset_query": {"type": "native", "database": db_id, "native": {"query": q["sql"]}}}
        if q["name"] in existing:
            r = s.put(f"{URL}/api/card/{existing[q['name']]}", json=body)
        else:
            r = s.post(f"{URL}/api/card", json=body)
        r.raise_for_status()
        ids[q["name"]] = r.json()["id"]
    return ids


def upsert_dashboards(s, coll_id, card_ids):
    existing = {d["name"]: d["id"] for d in s.get(f"{URL}/api/dashboard", params={"f": "all"}).json()
                if d.get("collection_id") == coll_id and not d.get("archived")}
    for path in sorted((ROOT / "metabase" / "dashboards").glob("*.json")):
        d = json.loads(path.read_text())
        if d["name"] in existing:
            dash_id = existing[d["name"]]
            s.put(f"{URL}/api/dashboard/{dash_id}", json={"description": d.get("description")}).raise_for_status()
        else:
            dash_id = s.post(f"{URL}/api/dashboard", json={"name": d["name"], "description": d.get("description"),
                                                             "collection_id": coll_id}).json()["id"]
        dashcards = [{"id": -(i + 1), "card_id": card_ids[c["card"]], "row": c["row"], "col": c["col"],
                      "size_x": c["size_x"], "size_y": c["size_y"]} for i, c in enumerate(d["cards"])]
        s.put(f"{URL}/api/dashboard/{dash_id}", json={"dashcards": dashcards}).raise_for_status()
        print(f"dashboard '{d['name']}': {len(dashcards)} cards -> {URL}/dashboard/{dash_id}")


def main():
    wait_until_up()
    s = session()
    db_id = database(s)
    coll_id = collection(s)
    card_ids = upsert_cards(s, db_id, coll_id)
    print(f"{len(card_ids)} questions")
    upsert_dashboards(s, coll_id, card_ids)


if __name__ == "__main__":
    main()
