import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LOCATIONFORECAST_URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
SUBSEASONAL_URL = "https://api.met.no/weatherapi/subseasonal/1.0/complete"
# Station coordinates from MET's Seklima station catalog.
STATIONS = (
    ("SN18700", "Blindern", "59.9423", "10.7200"),
    ("SN50540", "Bergen–Florida", "60.3830", "5.3327"),
    ("SN90450", "Tromsø", "69.6537", "18.9368"),
    ("SN68860", "Trondheim–Voll", "63.4107", "10.4538"),
    ("SN12680", "Lillehammer–Sætherengen", "61.0917", "10.4762"),
    ("SN23420", "Fagernes", "60.9785", "9.2240"),
    ("SN82310", "Bodø–Skivika", "67.3084", "14.4309"),
    ("SN39040", "Kjevik", "58.2000", "8.0767"),
    ("SN25830", "Finsevatn", "60.5938", "7.5270"),
    ("SN47300", "Utsira fyr", "59.3065", "4.8723"),
    ("SN97251", "Karasjok–Markannjarga", "69.4635", "25.5023"),
    ("SN10380", "Røros lufthavn", "62.5781", "11.3487"),
    ("SN59110", "Kråkenes", "62.0340", "4.9865"),
    ("SN44560", "Sola", "58.8843", "5.6370"),
    ("SN60990", "Vigra", "62.5617", "6.1150"),
)
PRODUCTS = (
    (LOCATIONFORECAST_URL, "forecast_snapshots", "Locationforecast"),
    (SUBSEASONAL_URL, "subseasonal_snapshots", "Subseasonal"),
)
DATABASE = Path(__file__).resolve().with_name("vaerdata.sqlite3")


def cached_forecast(db, table, url):
    db.execute("""
        CREATE TABLE IF NOT EXISTS forecast_fetches (
            id INTEGER PRIMARY KEY,
            product_table TEXT NOT NULL,
            source_url TEXT NOT NULL,
            checked_at_utc TEXT NOT NULL,
            snapshot_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            last_modified TEXT,
            expires TEXT
        )
    """)
    db.execute("""
        CREATE INDEX IF NOT EXISTS forecast_fetches_source
        ON forecast_fetches (product_table, source_url, id)
    """)
    return db.execute("""
        SELECT snapshot_id, last_modified, expires, checked_at_utc
        FROM forecast_fetches
        WHERE product_table = ? AND source_url = ? AND status != 'cached'
        ORDER BY id DESC LIMIT 1
    """, (table, url)).fetchone()


def collect(contact, url, table, label, database=DATABASE, *, location="Blindern"):
    headers = {"User-Agent": f"Vaerdata/0.2 {contact}"}
    now = datetime.now(timezone.utc)
    with closing(sqlite3.connect(database)) as db, db:
        saved = cached_forecast(db, table, url)
        status = "downloaded"
        raw_json = None
        if saved and (
            (saved[2] and now < parsedate_to_datetime(saved[2]))
            or (table == "forecast_snapshots" and now < datetime.fromisoformat(saved[3]) + timedelta(minutes=30))
        ):
            snapshot_id, last_modified, expires, _ = saved
            status = "cached"
        else:
            if saved and saved[1]:
                headers["If-Modified-Since"] = saved[1]
            try:
                with urlopen(Request(url, headers=headers), timeout=30) as response:
                    raw_json = response.read().decode("utf-8")
                    last_modified = response.headers.get("Last-Modified")
                    expires = response.headers.get("Expires")
            except HTTPError as error:
                if error.code != 304 or not saved:
                    raise
                with closing(error):
                    snapshot_id, last_modified, _, _ = saved
                    last_modified = error.headers.get("Last-Modified", last_modified)
                    expires = error.headers.get("Expires")
                status = "not_modified"

        checked_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        if raw_json is not None:
            properties = json.loads(raw_json)["properties"]
            updated_at = properties["meta"]["updated_at"]
            if not properties["timeseries"]:
                raise ValueError("MET returnerte en tom tidsserie")

            db.execute(f"""
                CREATE TABLE IF NOT EXISTS {table} (
                    id INTEGER PRIMARY KEY,
                    location TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    fetched_at_utc TEXT NOT NULL,
                    source_updated_at_utc TEXT NOT NULL,
                    forecast_json TEXT NOT NULL
                )
            """)
            previous = db.execute(
                f"SELECT forecast_json FROM {table} WHERE id = ?", (saved[0],)
            ).fetchone() if saved else None
            if previous and raw_json == previous[0]:
                snapshot_id = saved[0]
                status = "unchanged"
            else:
                snapshot_id = db.execute(f"""
                    INSERT INTO {table}
                        (location, source_url, fetched_at_utc, source_updated_at_utc, forecast_json)
                    VALUES (?, ?, ?, ?, ?)
                """, (location, url, checked_at, updated_at, raw_json)).lastrowid

        db.execute("""
            INSERT INTO forecast_fetches
                (product_table, source_url, checked_at_utc, snapshot_id, status, last_modified, expires)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (table, url, checked_at, snapshot_id, status, last_modified, expires))

    print(f"{location} ({label}): rad {snapshot_id}, {status}, {checked_at}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lagre METs to varselprodukter for 15 målestasjoner.")
    parser.add_argument("--contact", required=True, help="Din e-postadresse for METs User-Agent")
    parser.add_argument("--product", choices=("all", "hourly", "subseasonal"), default="all")
    parser.add_argument("--database", type=Path, default=DATABASE, help="Sti til SQLite-databasen")
    args = parser.parse_args()
    products = PRODUCTS if args.product == "all" else (PRODUCTS[0 if args.product == "hourly" else 1],)
    failed = False
    for station_id, location, latitude, longitude in STATIONS:
        query = urlencode({"lat": latitude, "lon": longitude})
        for endpoint, table, label in products:
            try:
                collect(
                    args.contact, f"{endpoint}?{query}", table, label,
                    database=args.database, location=location,
                )
            except (URLError, TimeoutError, sqlite3.Error, ValueError, KeyError) as error:
                print(f"{location} ({station_id}, {label}): innhentingen feilet: {error}", file=sys.stderr)
                failed = True
    print(f"Database: {args.database}")
    sys.exit(1 if failed else 0)
