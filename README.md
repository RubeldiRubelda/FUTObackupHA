# FUTO Backups for Home Assistant

An unofficial, read-only Home Assistant custom integration for the hosted [FUTO Backups cloud](https://backups.futo.cloud). Monitor Immich, NAS, desktop, server and other backups registered in your FUTO account from a single integration.

**Beta:** developed against the public FUTO API implementation. Live testing with a cloud account is still needed. Home Assistant 2025.12 or newer is the intended minimum version.

## Installation with HACS

1. Open HACS in Home Assistant.
2. Open the three-dot menu → Custom repositories.
3. Add `https://github.com/RubeldiRubelda/FUTObackupHA` with category **Integration**.
4. Find **FUTO Backups**, download it and restart Home Assistant.
5. Open Settings → Devices & services → Add integration → **FUTO Backups**.

Alternatively copy `custom_components/futo_backups` into `/config/custom_components/` and restart.

## API token

Go to [FUTO API tokens](https://backups.futo.cloud/dashboard/api-tokens), create a token named Home Assistant and select:

| Resource | Access |
| --- | --- |
| Account | Read |
| Backups | Read |
| Backup reports | No access |
| Connections | Read (optional) |
| Notification settings | No access |
| Billing | Read (optional) |

Choose an expiration that suits your setup. Copy the token into the Home Assistant integration dialog; never share it in an issue, screenshot or YAML example. When it expires or is revoked, HA will request a replacement token from the same account. Tokens with write scopes are deliberately rejected.

## Entities

| Device | Sensors |
| --- | --- |
| FUTO Backups account | Backup count, total stored bytes, counts by status (successful, warning, failed, cancelled, incomplete, never run and unknown), reported overdue count, connection count |
| Each backup | Status, stored size, object count, last start/end, last successful run, last duration, storage measurement timestamp, overdue since |
| Each backup (binary sensors) | Backup problem, overdue, schedule paused, write-once protection (WORM) |
| Each connection (optional) | Type, last seen, backup count, size, stored object count, billable storage |
| FUTO Backups account with billing scope (optional) | Billable storage, billable backup count, billing status/period, billing started, free storage allowance, allowance exceeded, API estimate in minor currency units (currency attribute) |

New repositories and connections are added automatically on subsequent refreshes. Removed resources become unavailable, and can be cleaned up in Home Assistant. Status `incomplete` indicates a start without confirmed completion, not necessarily an actively running backup. `warn` counts as a successful run with warnings and is also a problem for alerting. An unknown schedule or never-run backup is not labeled healthy. The last successful backup is derived from the latest status or the newest 50 available metrics entries; an older success may not be found. No success is inferred from a missing value. Storage is the server meter where available, otherwise the reported repository size. Total storage is for the visible repositories, not necessarily the family's billable usage.

Cloud metrics are only as current as the reports sent to FUTO by the backup clients. There is no live percentage, file list, recovery key, backup content or restore functionality. Billing estimates are API-provided and are **not** calculated from guessed prices.

## Updates and automations

The integration polls every five minutes by default. Configure the interval in the integration options (60–3600 seconds). No webhook or exposed Home Assistant port is necessary. It makes only HTTPS GET requests. No backup can be started, edited, restored or deleted through this integration.

For notifications, use the **Backup problem** or **Backup overdue** binary sensor of a backup as a state trigger going to `on`, and then choose your notification action. You can also notify when the backup status becomes `unavailable`. Check your actual entity IDs in Settings → Devices & services → FUTO Backups.

## Development

API paths and field semantics were checked against [FUTO's public source](https://github.com/futo-org/backups/tree/6364e0c68288cddf08a9dbe60511efe030522dc2/packages/yucca-api/src), specifically the auth, repository, metrics, connection and billing controllers and DTOs. This is the hosted API, not the standalone container API.

Run the offline client tests:

```sh
python -m pip install aiohttp
python -m unittest discover -s tests -v
```

The CI also checks that the integration modules import with Home Assistant. Report bugs with Home Assistant version and redacted error details; never include your token or recovery key.
