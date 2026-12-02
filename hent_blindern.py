import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

LOCATIONFORECAST_URL = (
    "https://api.met.no/weatherapi/locationforecast/2.0/complete"
    "?lat=59.9423&lon=10.7200"
)
SUBSEASONAL_URL = (
    "https://api.met.no/weatherapi/subseasonal/1.0/complete"
    "?lat=59.9423&lon=10.7200"
)
DATABASE = Path(__file__).resolve().with_name("vaerdata.sqlite3")


def collect(contact, url, table, label, database=DATABASE):
    request = Request(url, headers={"User-Agent": f"Vaerdata/0.2 {contact}"})
    with urlopen(request, timeout=30) as response:
        raw_json = response.read().decode("utf-8")
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    properties = json.loads(raw_json)["properties"]
    updated_at = properties["meta"]["updated_at"]
    if not properties["timeseries"]:
        raise ValueError("MET returnerte en tom tidsserie")

    with closing(sqlite3.connect(database)) as db, db:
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
        cursor = db.execute(f"""
            INSERT INTO {table}
                (location, source_url, fetched_at_utc, source_updated_at_utc, forecast_json)
            VALUES (?, ?, ?, ?, ?)
        """, ("Blindern", url, fetched_at, updated_at, raw_json))
        row_id = cursor.lastrowid

    with closing(sqlite3.connect(database)) as db:
        place, saved_at, saved_json = db.execute(f"""
            SELECT location, fetched_at_utc, forecast_json
            FROM {table} WHERE id = ?
        """, (row_id,)).fetchone()
    periods = json.loads(saved_json)["properties"]["timeseries"]
    print(f"{place} ({label}): rad {row_id}, hentet {saved_at}, {len(periods)} prognosetidspunkt.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lagre METs to varselprodukter for Blindern.")
    parser.add_argument("--contact", required=True, help="Din e-postadresse for METs User-Agent")
    parser.add_argument("--database", type=Path, default=DATABASE, help="Sti til SQLite-databasen")
    args = parser.parse_args()
    failed = False
    for url, table, label in (
        (LOCATIONFORECAST_URL, "forecast_snapshots", "Locationforecast"),
        (SUBSEASONAL_URL, "subseasonal_snapshots", "Subseasonal"),
    ):
        try:
            collect(args.contact, url, table, label, database=args.database)
        except (URLError, TimeoutError, sqlite3.Error, ValueError, KeyError) as error:
            print(f"{label}: innhentingen feilet: {error}", file=sys.stderr)
            failed = True
    print(f"Database: {args.database}")
    sys.exit(1 if failed else 0)

#test
