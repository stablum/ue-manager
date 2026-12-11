"""Check staged source for common credentials and private deployment data."""

import re
import struct
import subprocess
import sys
from pathlib import PurePosixPath


PRIVATE_SUFFIXES = {
    ".log", ".sqlite", ".sqlite3", ".sql", ".dump", ".zip", ".gz", ".pem", ".key", ".pub", ".pfx", ".p12",
}
PRIVATE_DIRS = {"private", ".venv", ".uv-cache", "staticfiles", ".ssh", "__pycache__"}
RULES = (
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    ("Windows user path", r"(?i)\b[A-Z]:[/\\]+Users[/\\]+[^/\\\s]+"),
    ("production service address", r"(?i)\b(?:postgresql|ssh|ftp|webdav)-[a-z0-9][a-z0-9-]+\.alwaysdata\.net\b"),
    ("private mailing report", r"(?i)\b[a-z0-9]+\.admin\.mailchimp\.com\b"),
    ("app database credential", r"(?i)postgres(?:ql)?://(?!DATABASE_USER:URL_ENCODED_PASSWORD@)[^\s:/]+:[^\s@]+@"),
    ("Dutch phone number", r"(?:\+31[ -]*(?:\(0\)[ -]*)?6|\b06)[ -]+(?:\d[ -]*){8}\b"),
)
EMAIL = re.compile(r"(?i)\b[A-Z0-9._%+-]+@([A-Z0-9.-]+\.[A-Z]{2,})\b")
EXAMPLE_EMAIL_DOMAINS = {"example.com", "example.net", "example.org", "localhost.invalid"}
JPEG_MARKER = re.compile(rb"\xff+[^\xff\x00]")


def git(*args):
    return subprocess.check_output(["git", *args])


def check_png(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "invalid PNG"
    offset = 8
    while offset + 12 <= len(data):
        size = struct.unpack_from(">I", data, offset)[0]
        kind = data[offset + 4:offset + 8]
        offset += size + 12
        if kind in {b"tEXt", b"zTXt", b"iTXt", b"eXIf"}:
            return "PNG text or camera metadata"
        if kind == b"IEND" and offset == len(data):
            return None
    return "incomplete PNG or trailing data"


def check_jpeg(data):
    if not data.startswith(b"\xff\xd8"):
        return "invalid JPEG"
    offset = 2
    in_scan = False
    while offset < len(data):
        match = JPEG_MARKER.search(data, offset) if in_scan else JPEG_MARKER.match(data, offset)
        if not match:
            break
        marker, offset = data[match.end() - 1], match.end()
        if marker == 0xD9:
            return None if offset == len(data) else "trailing JPEG data"
        if 0xD0 <= marker <= 0xD7 and in_scan:
            continue
        if offset + 2 > len(data):
            break
        length = struct.unpack_from(">H", data, offset)[0]
        if length < 2 or offset + length > len(data):
            break
        if marker == 0xFE or 0xE0 <= marker <= 0xEF:
            payload = data[offset + 2:offset + length]
            if not (marker == 0xE0 and len(payload) == 14 and payload.startswith(b"JFIF\0")
                    and payload[-2:] == b"\0\0"):
                return "JPEG application or comment metadata"
        in_scan = marker == 0xDA
        offset += length
    return "incomplete JPEG"


def check_blob(path, data):
    if path.suffix.lower() == ".png":
        return check_png(data)
    if path.suffix.lower() in {".jpg", ".jpeg"}:
        return check_jpeg(data)
    if data.startswith((b"SQLite format 3\0", b"PK\x03\x04")):
        return "database or archive content"
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return "non-UTF-8 data requires review before committing"
    for label, pattern in RULES:
        if re.search(pattern, content):
            return label
    if any(match[1].lower() not in EXAMPLE_EMAIL_DOMAINS for match in EMAIL.finditer(content)):
        return "email address"
    return None


def main():
    files = [line for line in git("ls-files", "--stage", "-z").split(b"\0") if line]
    errors = 0
    for entry in files:
        metadata, raw_path = entry.split(b"\t", 1)
        mode, digest, stage = metadata.decode("ascii").split()
        path = PurePosixPath(raw_path.decode("utf-8"))
        name = path.name.lower()
        if stage != "0" or mode not in {"100644", "100755"}:
            error = "non-regular or conflicted index entry"
        elif (
            PRIVATE_DIRS.intersection(part.lower() for part in path.parts[:-1])
            or path.suffix.lower() in PRIVATE_SUFFIXES
            or name in {"agents.md", "agents.override.md"}
            or (name.startswith(".env") and name != ".env.example")
            or name.startswith(("id_ed25519", "id_rsa", "campaign-data", "ue24-bootstrap"))
        ):
            error = "private data or credential path"
        elif path == PurePosixPath("tools/check_git_source.py"):
            # Rule definitions are scanned separately by the secret scanner.
            continue
        else:
            error = check_blob(path, git("cat-file", "blob", digest))
        if error:
            print(f"{path}: {error}", file=sys.stderr)
            errors += 1
    if errors:
        return 1
    print(f"Source privacy check passed for {len(files)} Git index entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
