"""Load one or more CSV files straight into a user's account (no browser, no 5 MB limit).

Usage (from the backend folder):
  python -m scripts.load_csv --email you@example.com --file sample_bulk.csv
  python -m scripts.load_csv --email you@example.com --file big_part1.csv big_part2.csv --reset

Columns: text (required), source and date (optional). Each file shows up in the user's upload history.
"""
import argparse
import os
import time
from datetime import datetime

import pandas as pd
from sqlalchemy import delete, select

from app.auth.models import User
from app.database import SessionLocal
from app.models import Feedback, FeatureRequest, Issue, Topic, Upload
from app.services.ingest import ingest
from app.services.insights import rebuild_insights


def read_items(path: str) -> list[dict]:
    df = pd.read_csv(path)
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "text" not in df.columns:
        raise SystemExit(f"{path}: the CSV needs a column named 'text'.")
    dates = pd.to_datetime(df["date"], errors="coerce") if "date" in df.columns else None
    items = []
    for i in range(len(df)):
        d = dates.iloc[i] if dates is not None and not pd.isna(dates.iloc[i]) else None
        items.append({
            "text": df["text"].iloc[i] if isinstance(df["text"].iloc[i], str) else "",
            "source": df["source"].iloc[i] if "source" in df.columns and isinstance(df["source"].iloc[i], str) else "Upload",
            "date": d.to_pydatetime().replace(tzinfo=None) if d is not None else datetime.utcnow(),
        })
    return items


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email", required=True, help="the account that should own the data")
    ap.add_argument("--file", nargs="+", required=True, help="one or more CSV files")
    ap.add_argument("--reset", action="store_true", help="delete this account's existing data first")
    args = ap.parse_args()

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.lower().strip()))
        if user is None:
            raise SystemExit("No account with that email. Register in the app first.")
        if args.reset:
            for model in (Feedback, Upload, Issue, FeatureRequest, Topic):
                db.execute(delete(model).where(model.user_id == user.id))
            db.commit()
            print("Cleared the existing data for this account.")

        total = 0
        for path in args.file:
            t0 = time.perf_counter()
            items = read_items(path)
            added, skipped = ingest(db, items, user.id, os.path.basename(path), "file")
            total += added
            print(f"{path}: {added} comments added, {skipped} skipped ({time.perf_counter() - t0:.1f}s)")

        print("Building issues, requests and topics (this can take a while for large sets)...")
        t0 = time.perf_counter()
        rebuild_insights(db, user.id)
        print(f"Done in {time.perf_counter() - t0:.1f}s. {total} comments are now in {user.email}'s dashboard.")


if __name__ == "__main__":
    main()
