"""Write the production configuration without putting credentials in shell history."""

import argparse
import getpass
import os
import re
import secrets
from pathlib import Path
from urllib.parse import quote

PROJECT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("account", help="Alwaysdata hosting account name.")
    account = parser.parse_args().account.strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", account):
        parser.error("Use a valid Alwaysdata account name.")
    config = PROJECT / ".env"
    if config.exists():
        raise SystemExit("Configuration already exists. Update the existing file when credentials change.")
    user = input(f"PostgreSQL user [{account}]: ").strip() or account
    name = input(f"PostgreSQL database [{account}_management]: ").strip() or account + "_management"
    password = getpass.getpass("PostgreSQL password: ")
    if not password or not all(text.isascii() and all(char.isalnum() or char in "_-" for char in text)
                               for text in (user, name)):
        raise SystemExit("A database password and valid PostgreSQL user and database names are required.")
    url = f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}@postgresql-{account}.alwaysdata.net:5432/{name}"
    fd = os.open(config, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(f"UE_HOSTS={account}.alwaysdata.net\nUE_SECRET_KEY={secrets.token_urlsafe(55)}\nUE_DATABASE_URL={url}\n")
    print("Production configuration saved.")


if __name__ == "__main__":
    main()
