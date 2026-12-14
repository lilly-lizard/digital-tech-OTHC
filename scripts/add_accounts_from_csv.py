#!/opt/tljh/hub/bin/python3
import argparse
import csv
import os
import shutil
import sys
from datetime import datetime

import bcrypt
from nativeauthenticator.orm import UserInfo
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DB_PATH = "/opt/tljh/state/jupyterhub.sqlite"
USERNAME_COL = "Internet - Unique Logon"
PASSWORD_COL = "Internet - Password Display - Student"


def backup_database(db_path: str):
    if not os.path.exists(db_path):
        print(f"Error: Database not found at {db_path}")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{db_path}.bak_{timestamp}"
    shutil.copy2(db_path, backup_path)
    print(f"[✓] Created database backup: {backup_path}")


def import_users(csv_path: str, update_existing: bool = False):
    if not os.path.exists(csv_path):
        print(f"Error: CSV file not found at '{csv_path}'")
        sys.exit(1)

    backup_database(DB_PATH)

    engine = create_engine(f"sqlite:///{DB_PATH}")
    Session = sessionmaker(bind=engine)
    db = Session()

    added, updated, skipped = 0, 0, 0

    try:
        # utf-8-sig handles standard UTF-8 as well as Excel CSVs with a BOM
        with open(csv_path, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)

            if not reader.fieldnames:
                print("Error: CSV file is empty.")
                sys.exit(1)

            # Strip accidental leading/trailing whitespace from header names
            reader.fieldnames = [h.strip() for h in reader.fieldnames]

            if USERNAME_COL not in reader.fieldnames or PASSWORD_COL not in reader.fieldnames:
                print(
                    f"Error: Missing required columns.\n"
                    f"Expected: '{USERNAME_COL}' and '{PASSWORD_COL}'\n"
                    f"Found:    {reader.fieldnames}"
                )
                sys.exit(1)

            for line_num, row in enumerate(reader, start=2):
                username = (row.get(USERNAME_COL) or "").strip()
                password = (row.get(PASSWORD_COL) or "").strip()

                if not username or not password:
                    print(f"[!] Line {line_num}: Skipping row with missing username or password.")
                    skipped += 1
                    continue

                hashed_pw = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
                existing_user = db.query(UserInfo).filter_by(username=username).first()

                if existing_user:
                    if update_existing:
                        existing_user.password = hashed_pw
                        existing_user.is_authorized = True
                        print(f"[~] Updated password for existing user: {username}")
                        updated += 1
                    else:
                        print(f"[-] Skipped existing user: {username}")
                        skipped += 1
                else:
                    new_user = UserInfo(
                        username=username,
                        password=hashed_pw,
                        is_authorized=True,
                    )
                    db.add(new_user)
                    print(f"[+] Added & authorized: {username}")
                    added += 1

        db.commit()
        print("\n--- Import Summary ---")
        print(f"Added:   {added}")
        print(f"Updated: {updated}")
        print(f"Skipped: {skipped}")

    except Exception as e:
        db.rollback()
        print(f"\n[X] Error occurred, rolled back changes: {e}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Batch add users to TLJH NativeAuthenticator from a student CSV."
    )
    parser.add_argument("csv_file", help="Path to your exported CSV file")
    parser.add_argument(
        "--update",
        action="store_true",
        help="Update passwords if usernames already exist (default: skip existing)",
    )
    args = parser.parse_args()

    if os.geteuid() != 0:
        print("Error: Please run this script with sudo (required to access TLJH database).")
        sys.exit(1)

    import_users(args.csv_file, update_existing=args.update)

