"""Offline tests against the public FUTO API DTOs."""
import importlib.util
from pathlib import Path
import unittest

# The API client is independent of HA; don't import the integration entry point.
spec = importlib.util.spec_from_file_location(
    "futo_api", Path(__file__).parents[1] / "custom_components/futo_backups/api.py"
)
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)

NOW = "2026-12-21T12:00:00Z"
OLDER = "2026-12-20T12:00:00Z"
ACCOUNT = {"id": "account", "scopes": ["account:read", "repositories:read"]}


def repository(**changes):
    return {
        "id": "repo",
        "name": "NAS",
        "worm": True,
        "connectionId": "conn",
        "connectionType": "standalone",
        "metrics": {"sizeBytes": 300, "lastStarted": OLDER, "lastBackup": NOW,
                    "lastBackupStatus": "complete", "lastBackupDuration": 2500},
        "meter": {"sizeBytes": 0, "objectCount": 0, "lastUpdated": NOW},
        "schedule": {"paused": False, "overdueSince": None},
        **changes,
    }


class Response:
    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def json(self):
        return self.payload


class Session:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        payload = self.routes[url.removeprefix(api.BASE_URL)]
        return payload if isinstance(payload, Response) else Response(payload)


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_snapshot(self):
        session = Session({
            "/auth": {**ACCOUNT, "email": "private", "scopes": ACCOUNT["scopes"] + ["connections:read", "billing:read"]},
            "/repository": {"repositories": [repository()]},
            "/connections": {"connections": [{"id": "conn", "name": "Server", "sizeBytes": 0, "lastSeenAt": NOW}]},
            "/billing": {"billableBytes": 0, "estimate": {"amount": 300, "currency": "USD"}, "statements": [{"private": True}]},
        })
        data = await api.FutoApi(session, "secret").snapshot("account")
        self.assertEqual(data["summary"]["complete_count"], 1)
        self.assertEqual(data["summary"]["size"], 0)
        self.assertEqual(data["repositories"]["repo"]["last_duration"], 2.5)
        self.assertEqual(data["repositories"]["repo"]["last_success"], api.timestamp(NOW))
        self.assertEqual(data["billing"]["estimate_minor"], 300)
        self.assertEqual(data["connections"]["conn"]["last_seen"], api.timestamp(NOW))
        self.assertNotIn("private", str(data))
        self.assertNotIn("secret", str(data))
        for _, kwargs in session.calls:
            self.assertEqual(kwargs["headers"]["Authorization"], "Bearer secret")
            self.assertFalse(kwargs["allow_redirects"])

    async def test_minimal_scopes_and_empty_account(self):
        session = Session({"/auth": ACCOUNT, "/repository": {"repositories": []}})
        data = await api.FutoApi(session, "token").snapshot()
        self.assertEqual(data["summary"]["backup_count"], 0)
        self.assertEqual(data["summary"]["size"], 0)
        self.assertIsNone(data["summary"]["connection_count"])
        self.assertIsNone(data["billing"])
        self.assertEqual(len(session.calls), 2)

    async def test_failed_backup_and_history(self):
        session = Session({
            "/auth": ACCOUNT,
            "/repository": {"repositories": [repository(
                metrics={"sizeBytes": 32, "lastBackupStatus": "failed", "lastBackup": NOW},
                meter=None, schedule={"paused": False, "overdueSince": OLDER}
            )]},
            "/metrics/repo/history": {"items": [
                {"backupStatus": "failed", "backup": NOW},
                {"backupStatus": "warn", "backup": OLDER},
                {"backupStatus": "complete", "backup": "2026-12-18T12:00:00Z"},
            ], "nextCursor": None},
        })
        data = await api.FutoApi(session, "token").snapshot()
        values = data["repositories"]["repo"]
        self.assertTrue(values["problem"])
        self.assertTrue(values["overdue"])
        self.assertEqual(values["size"], 32)
        self.assertEqual(values["last_success"], api.timestamp(OLDER))
        self.assertEqual(session.calls[-1][1]["params"], {"limit": "50"})

    async def test_scope_rejection_and_wrong_account(self):
        for scopes in (None, ["account:read"], ACCOUNT["scopes"] + ["metrics:write"]):
            session = Session({"/auth": {**ACCOUNT, "scopes": scopes}})
            with self.assertRaises(api.FutoAuthError):
                await api.FutoApi(session, "secret").snapshot()
        with self.assertRaises(api.FutoAuthError):
            await api.FutoApi(Session({"/auth": ACCOUNT}), "token").snapshot("other")

    async def test_rejected_token_and_server_error(self):
        for code, exc in ((401, api.FutoAuthError), (403, api.FutoAuthError),
                          (302, api.FutoError), (429, api.FutoError), (503, api.FutoError)):
            with self.subTest(code=code), self.assertRaises(exc):
                await api.FutoApi(Session({"/auth": Response({}, code)}), "secret").snapshot()

    async def test_bad_repository_response_not_zero(self):
        for payload in ({}, {"repositories": None}, {"repositories": [{"name": "broken"}]},
                        {"repositories": [repository(metrics=None)]},
                        {"repositories": [repository(), repository()]}):
            with self.subTest(payload=payload), self.assertRaises(api.FutoError):
                await api.FutoApi(Session({"/auth": ACCOUNT, "/repository": payload}), "token").snapshot()

    def test_missing_metrics_and_no_fake_success(self):
        data = api.repository_values(repository(metrics={"sizeBytes": 0}, meter=None, schedule=None))
        self.assertEqual(data["status"], "never_run")
        self.assertIsNone(data["problem"])
        self.assertIsNone(data["overdue"])
        self.assertIsNone(data["last_finish"])
        self.assertIsNone(data["last_duration"])
        self.assertIsNone(api.latest_success([{"backupStatus": "failed", "backup": NOW}]))

    def test_invalid_values(self):
        self.assertIsNone(api.timestamp("2026-12-21T12:00:00"))
        self.assertIsNone(api.timestamp("invalid"))
        self.assertIsNone(api.number(True))
        self.assertIsNone(api.number(float("inf")))
        self.assertIsNone(api.number(-1))


if __name__ == "__main__":
    unittest.main()
