#!/opt/tljh/hub/bin/python3
import argparse
import csv
import os
import shutil
import sys
from datetime import datetime

import bcrypt
from jupyterhub.orm import User as HubUser
from nativeauthenticator.orm import UserInfo
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from tljh import user as tljh_user
from tljh.normalize import generate_system_username

DB_PATH = "/opt/tljh/state/jupyterhub.sqlite"
USERNAME_COL = "Internet - Unique Logon"
PASSWORD_COL = "Internet - Password Display - Student"
EMAIL_COL = "Student email - School"


def backup_database(db_path: str):
    if not os.path.exists(db_path):
        print(f"Error: Database not found at {db_path}")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{db_path}.bak_{timestamp}"
    shutil.copy2(db_path, backup_path)
    print(f"[✓] Created database backup: {backup_path}")


def provision_system_user(username: str) -> str:
    """
    Mirrors TLJH's UserCreatingSpawner.start() so the Linux user,
    /home/jupyter-<username> directory, and group memberships exist immediately.
    """
    sys_username = generate_system_username(f"jupyter-{username}")
    tljh_user.ensure_user(sys_username)
    tljh_user.ensure_user_group(sys_username, "jupyterhub-users")
    return sys_username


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
        with open(csv_path, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)

            if not reader.fieldnames:
                print("Error: CSV file is empty.")
                sys.exit(1)

            reader.fieldnames = [h.strip() for h in reader.fieldnames]

            required_cols = [USERNAME_COL, PASSWORD_COL]
            missing_cols = [col for col in required_cols if col not in reader.fieldnames]

            if missing_cols:
                print(
                    f"Error: Missing required column(s): {missing_cols}\n"
                    f"Found headers: {reader.fieldnames}"
                )
                sys.exit(1)

            has_email_col = EMAIL_COL in reader.fieldnames
            if not has_email_col:
                print(f"[i] '{EMAIL_COL}' column not found; importing without emails.")

            for line_num, row in enumerate(reader, start=2):
                username = (row.get(USERNAME_COL) or "").strip()
                password = (row.get(PASSWORD_COL) or "").strip()
                email = (row.get(EMAIL_COL) or "").strip() or None if has_email_col else None

                if not username or not password:
                    print(f"[!] Line {line_num}: Skipping row with missing username or password.")
                    skipped += 1
                    continue

                hashed_pw = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
                existing_auth = db.query(UserInfo).filter_by(username=username).first()

                try:
                    if existing_auth:
                        if update_existing:
                            existing_auth.password = hashed_pw
                            existing_auth.is_authorized = True
                            if email:
                                existing_auth.email = email

                            # Ensure core JupyterHub User & Linux home dir also exist
                            if not db.query(HubUser).filter_by(name=username).first():
                                db.add(HubUser(name=username))
                            sys_user = provision_system_user(username)

                            print(f"[~] Updated: {username} -> /home/{sys_user}")
                            updated += 1
                        else:
                            print(f"[-] Skipped existing user: {username}")
                            skipped += 1
                    else:
                        # 1. Add to NativeAuthenticator (users_info table)
                        new_auth = UserInfo(
                            username=username,
                            password=hashed_pw,
                            email=email,
                            is_authorized=True,
                        )
                        db.add(new_auth)

                        # 2. Add to core JupyterHub (users table)
                        if not db.query(HubUser).filter_by(name=username).first():
                            db.add(HubUser(name=username))

                        # 3. Create Linux user & /home/jupyter-<username> folder
                        sys_user = provision_system_user(username)

                        print(f"[+] Added & provisioned: {username} -> /home/{sys_user} ({email or 'no email'})")
                        added += 1

                except AssertionError:
                    print(f"[!] Line {line_num}: Skipping '{username}' due to invalid email format: '{email}'")
                    skipped += 1

        db.commit()
        print("\n--- Import Summary ---")
        print(f"Added:   {added}")
        print(f"Updated: {updated}")
        print(f"Skipped: {skipped}")

    except Exception as e:
        db.rollback()
        print(f"\n[X] Error occurred, rolled back database changes: {e}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Batch add TLJH users, JupyterHub accounts, and Linux home directories from CSV."
    )
    parser.add_argument("csv_file", help="Path to your exported CSV file")
    parser.add_argument(
        "--update",
        action="store_true",
        help="Update passwords/emails and ensure home directories exist for existing users",
    )
    args = parser.parse_args()

    if os.geteuid() != 0:
        print("Error: Please run this script with sudo (required to create Linux users and access TLJH DB).")
        sys.exit(1)

    import_users(args.csv_file, update_existing=args.update)
