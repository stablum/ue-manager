"""Build a source-only deployment archive, optionally including local campaign data."""

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import django
from django.core.management import call_command

PROJECT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = ["ue_manager", "campaigns", "tools"]
SOURCE_FILES = ["manage.py", "requirements.txt", ".env.example", "README.md"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument(
        "--include-local-data", action="store_true",
        help="Include the configured database's campaign data. Keep the resulting archive private.",
    )
    args = parser.parse_args()
    with TemporaryDirectory() as temp_dir:
        if args.include_local_data:
            os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ue_manager.settings")
            django.setup()
            fixture = Path(temp_dir) / "campaign-data.json"
            with fixture.open("w", encoding="utf-8") as seed:
                call_command("dumpdata", "campaigns", stdout=seed)
        with ZipFile(args.archive, "w", ZIP_DEFLATED, compresslevel=8) as archive:
            for name in SOURCE_FILES:
                archive.write(PROJECT / name, name)
            for folder in SOURCE_DIRS:
                for entry in sorted((PROJECT / folder).rglob("*")):
                    if entry.is_file() and "__pycache__" not in entry.parts and entry.suffix != ".pyc":
                        archive.write(entry, entry.relative_to(PROJECT).as_posix())
            if args.include_local_data:
                archive.write(fixture, "campaign-data.json")
    print(f"{args.archive.resolve()} ({args.archive.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
