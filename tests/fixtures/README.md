# Test fixtures

The JSON files under `transmission_rpc/` are Transmission RPC responses for the fields the commands request,
in the snake_case form `TransmissionClient` returns for both protocols. Names, paths, hashes, labels and
trackers are synthetic; field names and types follow a live Transmission.

| File                | Method                                     |
| ------------------- | ------------------------------------------ |
| `torrent_get.json`  | `torrent_get` (the `torrents` list)        |
| `session_get.json`  | `session_get`                              |

`tests/factories.py` builds torrents, trackers, files and sessions from these rows and rejects fields that
are not in them.

## Checking against a live Transmission

```bash
python scripts/capture_transmission_fixtures.py --config config/config.yml
python -m pytest tests/test_fixtures.py
```

The script writes sanitized responses to `tests/fixtures/captured/`, which git ignores; the test then compares
the committed fixtures with them field by field. Never commit a capture.
