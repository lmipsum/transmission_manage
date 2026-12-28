"""The Transmission RPC fixtures cover every field the commands request, with one consistent schema.

With a local capture from scripts/capture_transmission_fixtures.py in tests/fixtures/captured, the committed
fixtures are also compared with it field by field.
"""

import json

import pytest

from modules.core import recheck
from modules.core import remove_orphaned
from modules.core import remove_unregistered
from modules.core import share_limits
from modules.core import tag_nohardlinks
from modules.core import tags
from tests.factories import FIXTURES
from tests.factories import SESSION
from tests.factories import TORRENT_ROWS

CAPTURED = FIXTURES.parent / "captured"
REQUESTED_TORRENT_FIELDS = {
    *recheck.FIELDS,
    *remove_orphaned.FIELDS,
    *remove_unregistered.FIELDS,
    *remove_unregistered.FILE_FIELDS,
    *share_limits.FIELDS,
    *share_limits.CLEANUP_FIELDS,
    *tag_nohardlinks.FIELDS,
    *tags.FIELDS,
}
REQUESTED_SESSION_FIELDS = {"version", *remove_orphaned.SESSION_FIELDS, *share_limits.SESSION_FIELDS}


def schema(value):
    """Field names and JSON types, nested through dicts; list entries are compared separately."""
    if isinstance(value, dict):
        return {key: schema(item) for key, item in value.items()}
    return "number" if isinstance(value, (int, float)) and not isinstance(value, bool) else type(value).__name__


def entries(rows, field):
    return [entry for row in rows for entry in row[field]]


def test_fixture_rows_carry_every_requested_field():
    assert REQUESTED_TORRENT_FIELDS | {"hash_string"} == set(TORRENT_ROWS[0])
    assert REQUESTED_SESSION_FIELDS <= set(SESSION)


@pytest.mark.parametrize("field", ["tracker_stats", "files"])
def test_every_fixture_row_has_one_schema(field):
    assert all(schema(row) == schema(TORRENT_ROWS[0]) for row in TORRENT_ROWS)
    assert all(schema(entry) == schema(TORRENT_ROWS[0][field][0]) for entry in entries(TORRENT_ROWS, field))


@pytest.mark.skipif(not CAPTURED.exists(), reason="no local capture in tests/fixtures/captured")
def test_fixtures_match_a_local_capture():
    rows = json.loads((CAPTURED / "torrent_get.json").read_text(encoding="utf-8"))
    session = json.loads((CAPTURED / "session_get.json").read_text(encoding="utf-8"))
    assert schema(rows[0]) == schema(TORRENT_ROWS[0])
    for field in ("tracker_stats", "files"):
        assert schema(entries(rows, field)[0]) == schema(TORRENT_ROWS[0][field][0])
    assert schema(session) == schema(SESSION)
