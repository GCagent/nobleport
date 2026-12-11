import hashlib
import hmac
import json
import time
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api import gcagent, github_webhook
from api.settings import get_settings


class AuthTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(gcagent.router)
        app.include_router(github_webhook.router)
        self.client = TestClient(app, raise_server_exceptions=False)
        config = patch.multiple(
            get_settings(), GCAGENT_API_TOKENS=["test-only"], SLACK_SIGNING_SECRET="fixture",
            GITHUB_WEBHOOK_SECRET="fixture", DEPLOY_BRANCH="main", DEPLOY_REF_TYPE="branch",
            GITHUB_ALLOWED_REPOS=["fixture/repo"],
        )
        config.start()
        self.addCleanup(config.stop)

    def test_bearer(self):
        url = gcagent.router.prefix + "/schema"
        self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.get(url, headers={"Authorization": "Bearer test-only"}).status_code, 200)
        with patch.object(get_settings(), "GCAGENT_API_TOKENS", []):
            self.assertEqual(self.client.get(url).status_code, 503)

    def test_slack(self):
        stamp = str(int(time.time()))
        body = b"{}"
        sig = hmac.new(b"fixture", f"v0:{stamp}:".encode() + body, hashlib.sha256)
        gcagent.verify_slack_signature(body, stamp, "v0=" + sig.hexdigest())
        for ts in ("1", "bad", "1" * 5000):
            with self.assertRaises(HTTPException) as ctx:
                gcagent.verify_slack_signature(body, ts, "")
            self.assertEqual(ctx.exception.status_code, 401)

    def send_push(self, ref):
        body = json.dumps({"repository": {"full_name": "fixture/repo"}, "ref": ref}).encode()
        digest = hmac.new(b"fixture", body, hashlib.sha256).hexdigest()
        return self.client.post("/deploy", content=body, headers={
            "X-GitHub-Event": "push", "X-Hub-Signature-256": "sha256=" + digest,
        })

    @patch("api.github_webhook.subprocess.Popen")
    def test_exact_ref(self, start):
        self.assertEqual(self.send_push("refs/heads/main-backup").json()["status"], "ignored")
        self.assertEqual(self.send_push("refs/tags/main").json()["status"], "ignored")
        start.assert_not_called()
        self.assertEqual(self.send_push("refs/heads/main").status_code, 200)
        start.assert_called_once()

    @patch("api.github_webhook.subprocess.Popen")
    def test_missing_secret(self, start):
        with patch.object(get_settings(), "GITHUB_WEBHOOK_SECRET", ""):
            self.assertEqual(self.send_push("refs/heads/main").status_code, 503)
        start.assert_not_called()
