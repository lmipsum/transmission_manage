#!/usr/bin/env python3
"""Capture sanitized Transmission RPC responses to check the test fixtures against a live daemon.

Requests the torrent and session fields the commands use, replaces names, paths, hashes, labels and tracker
URLs with placeholders, and writes torrent_get.json and session_get.json. The output stays local: the default
directory is git-ignored, and the committed fixtures under tests/fixtures/transmission_rpc remain synthetic.

    python scripts/capture_transmission_fixtures.py --config config/config.yml --limit 5
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules.config import Config  # noqa: E402
from modules.core import recheck  # noqa: E402
from modules.core import remove_orphaned  # noqa: E402
from modules.core import remove_unregistered  # noqa: E402
from modules.core import share_limits  # noqa: E402
from modules.core import tag_nohardlinks  # noqa: E402
from modules.core import tags  # noqa: E402
from modules.transmission import TransmissionClient  # noqa: E402
from modules.util import redact  # noqa: E402

TORRENT_FIELDS = list(
    dict.fromkeys(
        [
            "hash_string",
            *recheck.FIELDS,
            *remove_orphaned.FIELDS,
            *remove_unregistered.FIELDS,
            *remove_unregistered.FILE_FIELDS,
            *share_limits.FIELDS,
            *share_limits.CLEANUP_FIELDS,
            *tag_nohardlinks.FIELDS,
            *tags.FIELDS,
        ]
    )
)
SESSION_FIELDS = list(
    dict.fromkeys(["version", "rpc_version_semver", *remove_orphaned.SESSION_FIELDS, *share_limits.SESSION_FIELDS])
)
DEFAULT_PORTS = {"http": 80, "https": 443, "udp": 6969, "ws": 80, "wss": 443}
DEFAULT_OUTPUT = ROOT / "tests" / "fixtures" / "captured"


class Sanitizer:
    """Replaces identifying values with stable placeholders, so equal inputs map to equal outputs."""

    def __init__(self):
        self.maps = {}

    def placeholder(self, kind, value, template):
        known = self.maps.setdefault(kind, {})
        if value not in known:
            known[value] = template.format(n=len(known) + 1)
        return known[value]

    def tracker(self, entry):
        entry = dict(entry)
        scheme = urlsplit(entry.get("announce") or "").scheme
        for key in ("announce", "scrape"):
            if entry.get(key):
                parts = urlsplit(entry[key])
                host = self.placeholder("host", parts.hostname or "", "tracker-{n}.example.org")
                entry[key] = f"{parts.scheme}://{host}/{key}"
        if entry.get("host"):
            # A tracker's port can identify it as well as its name can, so only the scheme's default stays.
            name = entry["host"].rpartition(":")[0] or entry["host"]
            host = self.placeholder("host", name, "tracker-{n}.example.org")
            entry["host"] = f"{host}:{DEFAULT_PORTS.get(scheme, 443)}"
        if entry.get("sitename"):
            entry["sitename"] = self.placeholder("site", entry["sitename"], "tracker-{n}")
        for key in ("last_announce_result", "last_scrape_result"):
            if entry.get(key):
                entry[key] = redact(entry[key])
        return entry

    def torrent(self, torrent, index):
        torrent = dict(torrent)
        name = f"Example.Release.{index}"
        torrent["hash_string"] = hashlib.sha1(name.encode()).hexdigest()
        if "name" in torrent:
            torrent["name"] = name
        if "download_dir" in torrent:
            torrent["download_dir"] = self.placeholder("dir", torrent["download_dir"], "/path/to/downloads-{n}")
        if "labels" in torrent:
            torrent["labels"] = [self.placeholder("label", label, "label-{n}") for label in torrent["labels"]]
        if "files" in torrent:
            torrent["files"] = [
                {**file, "name": f"{name}/file-{number}{Path(file.get('name', '')).suffix}"}
                for number, file in enumerate(torrent["files"], start=1)
            ]
        if "tracker_stats" in torrent:
            torrent["tracker_stats"] = [self.tracker(entry) for entry in torrent["tracker_stats"]]
        return torrent

    def session(self, session):
        session = dict(session)
        if session.get("incomplete_dir"):
            session["incomplete_dir"] = "/path/to/incomplete"
        return session


def capture(client, limit):
    sanitizer = Sanitizer()
    torrents = client.torrents(TORRENT_FIELDS)[:limit]
    return (
        [sanitizer.torrent(torrent, index) for index, torrent in enumerate(torrents, start=1)],
        sanitizer.session(client.session(SESSION_FIELDS)),
    )


def write(output, torrents, session):
    output.mkdir(parents=True, exist_ok=True)
    for name, data in (("torrent_get.json", torrents), ("session_get.json", session)):
        (output / name).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=os.environ.get("TM_CONFIG", "config/config.yml"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--limit", type=int, default=5, help="number of torrents to keep")
    args = parser.parse_args(argv)

    tx = Config(args.config, {}).transmission
    client = TransmissionClient(
        host=tx["host"],
        rpc_path=tx["rpc_path"],
        user=tx["user"],
        password=tx["pass"],
        ssl=tx["ssl"],
        protocol=tx["protocol"],
        timeout=tx["timeout"],
        retries=tx["retries"],
    )
    torrents, session = capture(client, args.limit)
    write(args.output, torrents, session)
    print(f"Wrote {len(torrents)} torrents and the session to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
