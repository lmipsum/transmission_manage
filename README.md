# transmission_manage

[![Tests](https://img.shields.io/github/actions/workflow/status/lmipsum/transmission_manage/tests.yml?branch=main&label=tests&style=plastic)](https://github.com/lmipsum/transmission_manage/actions/workflows/tests.yml)
[![Secrets scan](https://img.shields.io/github/actions/workflow/status/lmipsum/transmission_manage/secrets-scan.yml?branch=main&label=secrets%20scan&style=plastic)](https://github.com/lmipsum/transmission_manage/actions/workflows/secrets-scan.yml)
[![Release](https://img.shields.io/github/v/release/lmipsum/transmission_manage?style=plastic)](https://github.com/lmipsum/transmission_manage/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/transmission-manage?style=plastic)](https://pypi.org/project/transmission-manage/)
[![License](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Flmipsum%2Ftransmission_manage%2Fmain%2Fpyproject.toml&query=%24.project.license&label=license&color=blue&style=plastic)](LICENSE)
[![Python](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Flmipsum%2Ftransmission_manage%2Fmain%2Fpyproject.toml&query=%24.project%5B'requires-python'%5D&label=python&logo=python&logoColor=white&color=3776AB&style=plastic)](https://www.python.org/)
[![Ruff](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Flmipsum%2Ftransmission_manage%2Fmain%2F.pre-commit-config.yaml&query=%24.repos%5B2%5D.rev&label=ruff&logo=ruff&logoColor=white&color=D7FF64&style=plastic)](https://github.com/astral-sh/ruff)

A port of [qbit_manage](https://github.com/StuffAnthings/qbit_manage) to the
[Transmission](https://transmissionbt.com/) BitTorrent client.

It keeps qbit_manage's behaviour, module names and configuration keys wherever
Transmission allows it; where Transmission works differently (no categories, a
different tracker status model), the table below says so.

## Supported Transmission Versions

| Transmission | RPC | Notes |
|---|---|---|
| 4.1+ | JSON-RPC 2.0 (`rpc_version_semver` 6.x) | Detected automatically from the CSRF handshake. |
| 3.00 – 4.0.x | legacy protocol | Labels, which several modules rely on, exist since 3.00 (`rpc-version` 16). |

## Getting Started

Requires Python 3.11+ and network access to Transmission's RPC port.

```bash
python -m pip install transmission-manage
curl -fsSLo config.yml https://raw.githubusercontent.com/lmipsum/transmission_manage/main/config/config.yml.sample   # then edit it
```

The sample config starts in `dry_run` mode; review the log of a dry run before
switching it off.

## Usage

```bash
python -m transmission_manage --config-file config.yml
```

Runs are one-shot: schedule them with cron or a systemd timer. Command-line
flags mirror qbit_manage (`--rem-unregistered`, `--tag-nohardlinks`,
`--rem-orphaned`, `--dry-run`, ...); a `commands:` section in the config file
overrides them. Commands that are not ported yet are skipped with a warning, and
configuration keys the port does not use are ignored with a warning.

Exit codes: `0` success, `1` Transmission unreachable or an RPC error, `2` invalid
configuration.

### Ported modules

| qbit_manage module | Status | Transmission notes |
|---|---|---|
| Client (replaces `qbittorrent.py`) | done | Torrents are addressed by info hash, and calls that change torrents refuse an empty selection (an omitted `ids` acts on every torrent). |
| Config, `dry_run`, webhooks | done | qbit_manage key names. Webhooks are plain URLs; Notifiarr and Apprise are not ported. |
| `remove_unregistered` + `tag_tracker_error` | done | Tracker state is read from `tracker_stats`: a successful announce on any tracker means working (qBittorrent's WORKING); not yet announced or announcing means inconclusive (NOT_CONTACTED / UPDATING), a queued tracker counts by its last result; backup trackers are ignored. |
| `tag_nohardlinks` | done | The `nohardlinks` section is keyed by Transmission label, since Transmission has no categories; `ignore_category_dir` is therefore not available. |
| `remove_orphaned` | done | Torrent file paths are `download_dir` + `files`; for torrents that are not complete, the session's `incomplete_dir` and the `.part` suffix stand in for qBittorrent's download path. Download directories of torrents are kept when empty folders are removed, in place of category save paths. |
| `recheck` | done | A per-torrent ratio limit exists only with `seed_ratio_mode` 1; global and unlimited modes count as no limit, as upstream treats qBittorrent's -2 and -1. The seeding-time limit is the one `share_limits` enforces for the torrent's group. |
| `tag_update` | done | Tags are Transmission `labels`, added to the existing ones. qBittorrent's `stalledDL` is a downloading torrent with `is_stalled`; privacy comes from `is_private`. Tracker keywords match the announce URLs case-sensitively, as upstream; `other` and the host fallback work as upstream. |
| `share_limits` | done | Groups filter by label and size (no categories). The ratio limit maps to `seed_ratio_mode`/`seed_ratio_limit`; Transmission stops a torrent that reaches it. Transmission has no seeding-time limit, so the port stops a torrent that has seeded `max_seeding_time` on its next run, and `recheck` does not resume it. `share_limit_action` is `Default` or `Stop`; `disable_qbt_default_share_limits` turns off the session's ratio and idle limits. Upload speeds stay in KiB/s. Removals go through `pre_remove`; the recycle bin is not ported. |
| Categories and other qBittorrent-only features | out of scope | No Transmission equivalent. |

### Hooks

External commands that let another tool apply its own rules; without them the
port behaves as upstream.

```yaml
hooks:
  pre_remove: /path/to/check-removal
  pre_remove_batch: /path/to/check-batch
  classify_unregistered: /path/to/classify
  timeout: 60
```

Each command receives a JSON object on stdin with an `event` field naming the
hook. A command that fails to run or exceeds the timeout counts as a no.
Payloads carry tracker hosts and messages, never announce URLs.

- `pre_remove` runs before every torrent removal (`command`, `hash`, `name`,
  `tracker`, `delete_data`, `dry_run`, plus `status` for `rem_unregistered` or
  `grouping` and `reason` for `share_limits`). Exit status `0` lets the removal
  proceed; anything else skips it. On exit `0`, a JSON object on the last line
  of stdout may set `"delete_data": false` to remove only the torrent and keep
  its files; it can never turn a keep into a delete.
- `pre_remove_batch` runs once per `rem_unregistered` run, before anything is
  removed, with every planned removal (`command`, `dry_run`, `torrents`: each
  with `hash`, `name`, `tracker`, `status`), counted after the ignore list and
  the grace period but before the per-tracker limit. Exit status `0` lets the
  run proceed; anything else skips all of its removals.
- `classify_unregistered` runs during `rem_unregistered` for a failing torrent
  whose tracker messages match none of the built-in unregistered messages
  (`command`, `hash`, `name`, `trackers`: each with `host` and `message`).
  Messages the built-in lists treat as never unregistered are not offered.
  Exit status `0` marks the torrent unregistered.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## Support

Bug reports and questions: [GitHub issues](https://github.com/lmipsum/transmission_manage/issues).

## Credits and license

Derived from [qbit_manage](https://github.com/StuffAnthings/qbit_manage),
Copyright (c) 2021 StuffAnThings, released under the MIT License. See
[NOTICE](NOTICE). This project is not affiliated with qbit_manage or
Transmission.

Released under the [MIT License](LICENSE).
