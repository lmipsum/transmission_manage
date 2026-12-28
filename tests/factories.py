"""Schema-checked test data built from the Transmission RPC fixtures in tests/fixtures/transmission_rpc.

The fixture rows are synthetic but carry every field, with the types, that a live Transmission returns for the
fields the commands request. Builders start from a fixture row and accept only overrides for fields that exist
there, and FakeClient answers with just the requested fields: a misspelt or unrequested field fails the test
instead of passing silently.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "transmission_rpc"


def load_fixture(name):
    """Return the parsed fixture file tests/fixtures/transmission_rpc/<name>.json."""
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


TORRENT_ROWS = load_fixture("torrent_get")
SESSION = load_fixture("session_get")
TRACKER_ROW = TORRENT_ROWS[0]["tracker_stats"][0]
FILE_ROW = TORRENT_ROWS[0]["files"][0]


def _merge(kind, base, overrides):
    unknown = sorted(set(overrides) - set(base))
    if unknown:
        raise KeyError(f"{kind} has no field(s) {', '.join(unknown)} in the Transmission RPC schema")
    return {**copy.deepcopy(base), **overrides}


def make_tracker(**overrides):
    """A tracker_stats entry: the first fixture tracker with the given fields replaced."""
    return _merge("tracker_stats", TRACKER_ROW, overrides)


def make_file(**overrides):
    """A files entry: the first fixture file with the given fields replaced."""
    return _merge("files", FILE_ROW, overrides)


def make_torrent(row=0, **overrides):
    """A torrent_get row: fixture row ``row`` with the given fields replaced.

    Entries of ``tracker_stats`` and ``files`` overrides are completed from the fixture the same way.
    """
    if "tracker_stats" in overrides:
        overrides["tracker_stats"] = [make_tracker(**entry) for entry in overrides["tracker_stats"]]
    if "files" in overrides:
        overrides["files"] = [make_file(**entry) for entry in overrides["files"]]
    return _merge("torrent", TORRENT_ROWS[row], overrides)


def make_session(**overrides):
    """A session_get result: the fixture session with the given fields replaced."""
    return _merge("session", SESSION, overrides)


def _check_fields(kind, fields, schema):
    unknown = sorted(set(fields) - set(schema))
    if unknown:
        raise KeyError(f"{kind} requested field(s) {', '.join(unknown)} missing from the Transmission RPC fixture")


class FakeClient:
    """Read side of TransmissionClient over in-memory rows; subclasses record the write calls they need."""

    def __init__(self, torrents=(), session=None):
        self.items = list(torrents)
        self.session_values = make_session(**(session or {}))

    def torrents(self, fields, hashes=None):
        wanted = ["hash_string", *fields]
        _check_fields("torrent_get", wanted, TORRENT_ROWS[0])
        rows = self.items if hashes is None else [t for t in self.items if t["hash_string"] in hashes]
        return [{field: copy.deepcopy(t[field]) for field in wanted} for t in rows]

    def session(self, fields=None):
        if fields is None:
            return copy.deepcopy(self.session_values)
        _check_fields("session_get", fields, SESSION)
        return {field: copy.deepcopy(self.session_values[field]) for field in fields}
