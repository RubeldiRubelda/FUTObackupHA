"""Read-only client for the hosted FUTO Backups API."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from urllib.parse import quote

import aiohttp

BASE_URL = "https://backups.futo.cloud/api"
Json = dict[str, Any]
STATUSES = ("complete", "warn", "failed", "cancelled", "incomplete", "never_run", "unknown")


class FutoError(Exception):
    """Request or response error (never contains credentials or response bodies)."""


class FutoAuthError(FutoError):
    """Rejected token or missing permissions."""


class FutoApi:
    """Use only known GET endpoints; never follow redirects with credentials."""

    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        self._session = session
        self._token = token

    async def _get(self, path: str, **params: str) -> Json:
        try:
            async with self._session.get(
                BASE_URL + path,
                headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
                params=params,
                timeout=aiohttp.ClientTimeout(total=25),
                allow_redirects=False,
            ) as response:
                if response.status in (401, 403):
                    raise FutoAuthError(f"Access denied (HTTP {response.status})")
                if response.status != 200:
                    raise FutoError(f"FUTO API returned HTTP {response.status}")
                result = await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError):
            raise FutoError("Unable to read the FUTO API response") from None
        if not isinstance(result, dict):
            raise FutoError("Unexpected FUTO API response")
        return result

    async def account(self) -> Json:
        """Identify the account and ensure a scoped API token is used."""
        data = await self._get("/auth")
        if not isinstance(data.get("id"), str) or not data["id"]:
            raise FutoError("Missing account identifier")
        scopes = data.get("scopes")
        if not isinstance(scopes, list) or not all(isinstance(s, str) for s in scopes):
            raise FutoAuthError("A scoped API token is required")
        if not {"account:read", "repositories:read"}.issubset(scopes):
            raise FutoAuthError("Account and Backups read scopes are required")
        if any(s.endswith(":write") for s in scopes):
            raise FutoAuthError("Create a read-only token without write scopes")
        return {"id": data["id"], "scopes": scopes}

    async def history(self, repo_id: str) -> list[Json]:
        """Retrieve at most 50 recent metrics entries for a repository."""
        data = await self._get(f"/metrics/{quote(repo_id, safe='')}/history", limit="50")
        return object_list(data, "items", require_id=False)

    async def snapshot(self, expected_account: str | None = None) -> Json:
        """Fetch a consistent read-only snapshot (without account PII or logs)."""
        account = await self.account()
        if expected_account is not None and account["id"] != expected_account:
            raise FutoAuthError("Token belongs to a different account")
        repositories = object_list(await self._get("/repository"), "repositories")
        repo_data = {}
        for repo in repositories:
            values = repository_values(repo)
            # A completed or warning run is already visible in the summary.
            # Otherwise look back through the bounded API history.
            if values["status"] in ("complete", "warn"):
                values["last_success"] = values["last_finish"]
            elif values["status"] != "never_run":
                items = await self.history(repo["id"])
                values["last_success"] = latest_success(items)
            repo_data[repo["id"]] = values
        scopes = account["scopes"]
        connections = {}
        if "connections:read" in scopes:
            for item in object_list(await self._get("/connections"), "connections"):
                connections[item["id"]] = connection_values(item)
        billing = None
        if "billing:read" in scopes:
            billing = billing_values(await self._get("/billing"))
        return {
            "account": account["id"],
            "summary": summary_values(repo_data, connections if "connections:read" in scopes else None),
            "repositories": repo_data,
            "connections": connections,
            "billing": billing,
        }


def object_list(data: Json, key: str, *, require_id: bool = True) -> list[Json]:
    """Validate list shape rather than interpreting a broken response as empty."""
    items = data.get(key)
    if not isinstance(items, list) or any(
        not isinstance(item, dict)
        or (require_id and (not isinstance(item.get("id"), str) or not item["id"]))
        for item in items
    ):
        raise FutoError(f"Invalid {key} response")
    if require_id and len({item["id"] for item in items}) != len(items):
        raise FutoError(f"Duplicate identifiers in {key} response")
    return items


def nested(data: Json, key: str) -> Json:
    """Read an optional nested object."""
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def number(value: Any) -> int | float | None:
    """Accept real, nonnegative, finite JSON metrics, including zero."""
    if type(value) in (int, float) and 0 <= value < float("inf"):
        return value
    return None


def boolean(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def string(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value)
    except ValueError:
        return None
    return result if result.tzinfo is not None else None


def repository_values(repo: Json) -> Json:
    """Map the cloud repository DTO to HA-friendly values."""
    metrics, meter, schedule = (nested(repo, k) for k in ("metrics", "meter", "schedule"))
    if not isinstance(repo.get("metrics"), dict):
        raise FutoError("Missing repository metrics")
    raw = metrics.get("lastBackupStatus")
    status = raw if isinstance(raw, str) and raw in STATUSES else (
        "never_run" if raw is None and not metrics.get("lastStarted") and not metrics.get("lastBackup") else "unknown"
    )
    duration = number(metrics.get("lastBackupDuration"))
    size = number(meter.get("sizeBytes"))
    if size is None:
        size = number(metrics.get("sizeBytes"))
    overdue_since = timestamp(schedule.get("overdueSince"))
    paused = boolean(schedule.get("paused"))
    return {
        "name": string(repo.get("name")) or "Backup",
        "connection_id": string(repo.get("connectionId")),
        "connection_type": string(repo.get("connectionType")),
        "status": status,
        "size": size,
        "objects": number(meter.get("objectCount")),
        "last_start": timestamp(metrics.get("lastStarted")),
        "last_finish": timestamp(metrics.get("lastBackup")),
        "last_duration": duration / 1000 if duration is not None else None,
        "last_success": None,
        "meter_updated": timestamp(meter.get("lastUpdated")),
        "overdue_since": overdue_since,
        "overdue": (overdue_since is not None) if "overdueSince" in schedule and (schedule["overdueSince"] is None or overdue_since is not None) else None,
        "paused": paused,
        "worm": boolean(repo.get("worm")),
        "problem": True if status in ("warn", "failed", "cancelled") or overdue_since is not None else (
            False if status == "complete" else None
        ),
    }


def latest_success(history: list[Json]) -> datetime | None:
    """Find latest reported completed/warning backup in the returned history."""
    dates = [timestamp(item.get("backup")) for item in history if item.get("backupStatus") in ("complete", "warn")]
    return max((date for date in dates if date is not None), default=None)


def connection_values(item: Json) -> Json:
    return {
        "name": string(item.get("name")) or "Connection",
        "connection_type": string(item.get("type")),
        "last_seen": timestamp(item.get("lastSeenAt")),
        "backup_count": number(item.get("repositoryCount")),
        "size": number(item.get("sizeBytes")),
        "objects": number(item.get("objectCount")),
        "billable_size": number(item.get("billableBytes")),
    }


def billing_values(data: Json) -> Json:
    """Keep only non-sensitive, explicitly exposed billing metrics."""
    if "billableBytes" not in data:
        raise FutoError("Missing billing usage")
    estimate = nested(data, "estimate")
    allowance = nested(data, "storageAllowance") or nested(data, "entitlement")
    amount = number(estimate.get("amount"))
    currency = string(estimate.get("currency"))
    return {
        "billable_size": number(data.get("billableBytes")),
        "active_backups": number(data.get("activeBackups")),
        "billing_status": string(data.get("status")),
        "billing_started": boolean(data.get("started")),
        "billing_starts": timestamp(data.get("startsAt")),
        "period_end": timestamp(data.get("currentPeriodEnd")),
        "free_gb": number(allowance.get("freeGigabytes")),
        "over_quota": boolean(allowance.get("overQuota")),
        "estimate_minor": amount,
        "estimate_currency": currency,
    }


def summary_values(repos: dict[str, Json], connections: dict[str, Json] | None) -> Json:
    values = list(repos.values())
    sizes = [item["size"] for item in values]
    return {
        "backup_count": len(values),
        "size": sum(sizes) if all(size is not None for size in sizes) else None,
        **{f"{status}_count": sum(item["status"] == status for item in values) for status in STATUSES},
        "overdue_count": sum(item["overdue"] is True for item in values),
        "connection_count": len(connections) if connections is not None else None,
    }
