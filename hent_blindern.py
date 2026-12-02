import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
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


def collect(contact, url, table, label, database=DATABASE, *, location="Blindern"):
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
        """, (location, url, fetched_at, updated_at, raw_json))
        row_id = cursor.lastrowid

    with closing(sqlite3.connect(database)) as db:
        place, saved_at, saved_json = db.execute(f"""
            SELECT location, fetched_at_utc, forecast_json
            FROM {table} WHERE id = ?
        """, (row_id,)).fetchone()
    periods = json.loads(saved_json)["properties"]["timeseries"]
    print(f"{place} ({label}): rad {row_id}, hentet {saved_at}, {len(periods)} prognosetidspunkt.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lagre METs to varselprodukter for 15 målestasjoner.")
    parser.add_argument("--contact", required=True, help="Din e-postadresse for METs User-Agent")
    parser.add_argument("--database", type=Path, default=DATABASE, help="Sti til SQLite-databasen")
    args = parser.parse_args()
    failed = False
    for station_id, location, latitude, longitude in STATIONS:
        query = urlencode({"lat": latitude, "lon": longitude})
        for endpoint, table, label in PRODUCTS:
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
