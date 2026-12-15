#!/opt/tljh/hub/bin/python3
import argparse
import csv
import os
import pwd
import shutil
import subprocess
import sys
from datetime import datetime

from jupyterhub.orm import User as HubUser
from nativeauthenticator.orm import UserInfo
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from tljh.normalize import generate_system_username

DB_PATH = "/opt/tljh/state/jupyterhub.sqlite"
USERNAME_COL = "Internet - Unique Logon"


def backup_database(db_path: str):
    if not os.path.exists(db_path):
        print(f"Error: Database not found at {db_path}")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{db_path}.bak_delete_{timestamp}"
    shutil.copy2(db_path, backup_path)
    print(f"[✓] Created database backup: {backup_path}")


def system_user_exists(sys_username: str) -> bool:
    try:
        pwd.getpwnam(sys_username)
        return True
    except KeyError:
        return False


def delete_linux_user(sys_username: str) -> bool:
    """
    Terminates any running processes for the user (e.g., active singleuser servers)
    and deletes the Linux account along with its home directory and mail spool.
    """
    if not system_user_exists(sys_username):
        return False

    # Stop any active Jupyter server processes owned by this user
    subprocess.run(["pkill", "-9", "-u", sys_username], check=False)

    # Remove Linux user and their /home/<sys_username> directory
    result = subprocess.run(
        ["userdel", "-r", sys_username],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"  [!] Warning: userdel output for '{sys_username}': {result.stderr.strip()}")
        return False

    return True


def read_usernames(csv_path: str) -> list[str]:
    if not os.path.exists(csv_path):
        print(f"Error: CSV file not found at '{csv_path}'")
        sys.exit(1)

    usernames = []
    with open(csv_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        if not reader.fieldnames:
            print("Error: CSV file is empty.")
            sys.exit(1)

        reader.fieldnames = [h.strip() for h in reader.fieldnames]

        if USERNAME_COL not in reader.fieldnames:
            print(
                f"Error: Missing required column: '{USERNAME_COL}'\n"
                f"Found headers: {reader.fieldnames}"
            )
            sys.exit(1)

        for line_num, row in enumerate(reader, start=2):
            username = (row.get(USERNAME_COL) or "").strip()
            if not username:
                print(f"[!] Line {line_num}: Skipping empty username.")
                continue
            if username not in usernames:
                usernames.append(username)

    return usernames


def delete_users(csv_path: str, auto_confirm: bool = False):
    usernames = read_usernames(csv_path)

    if not usernames:
        print("No valid usernames found in CSV. Nothing to delete.")
        return

    print(f"Found {len(usernames)} user(s) in '{csv_path}' queued for deletion:")
    for u in usernames:
        sys_u = generate_system_username(f"jupyter-{u}")
        print(f"  - {u} (Linux user: {sys_u}, Home: /home/{sys_u})")

    if not auto_confirm:
        print("\nWARNING: This will permanently delete their JupyterHub accounts AND /home directories.")
        answer = input("Type 'DELETE' to confirm: ").strip()
        if answer != "DELETE":
            print("Aborted. No changes were made.")
            sys.exit(0)

    backup_database(DB_PATH)

    engine = create_engine(f"sqlite:///{DB_PATH}")
    Session = sessionmaker(bind=engine)
    db = Session()

    deleted_count, not_found_count = 0, 0

    try:
        for username in usernames:
            sys_username = generate_system_username(f"jupyter-{username}")
            removed_anything = False

            # 1. Delete from NativeAuthenticator (users_info table)
            auth_user = db.query(UserInfo).filter_by(username=username).first()
            if auth_user:
                db.delete(auth_user)
                removed_anything = True

            # 2. Delete from core JupyterHub (users table)
            hub_user = db.query(HubUser).filter_by(name=username).first()
            if hub_user:
                db.delete(hub_user)
                removed_anything = True

            # Commit DB changes per user before OS removal
            db.commit()

            # 3. Delete Linux user and /home/jupyter-<username> directory
            sys_removed = delete_linux_user(sys_username)
            if sys_removed:
                removed_anything = True

            if removed_anything:
                print(
                    f"[-] Deleted '{username}' "
                    f"(AuthDB: {'yes' if auth_user else 'no'}, "
                    f"HubDB: {'yes' if hub_user else 'no'}, "
                    f"Linux/Home: {'yes' if sys_removed else 'no'})"
                )
                deleted_count += 1
            else:
                print(f"[.] Not found anywhere, skipped: '{username}'")
                not_found_count += 1

        print("\n--- Deletion Summary ---")
        print(f"Deleted:   {deleted_count}")
        print(f"Not Found: {not_found_count}")

    except Exception as e:
        db.rollback()
        print(f"\n[X] Error occurred during deletion: {e}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Batch delete TLJH users from NativeAuthenticator, JupyterHub DB, and Linux /home."
    )
    parser.add_argument("csv_file", help="Path to CSV file containing usernames to delete")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip interactive confirmation prompt",
    )
    args = parser.parse_args()

    if os.geteuid() != 0:
        print("Error: Please run this script with sudo (required to delete Linux users and access TLJH DB).")
        sys.exit(1)

    delete_users(args.csv_file, auto_confirm=args.yes)
