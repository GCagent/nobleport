"""Offline regression coverage for the configured NoblePort ENS identity."""

import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def load_settings(environment):
    # Settings reads the environment at import time and get_settings is cached.
    # A fresh process isolates each case without inheriting real credentials.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json; from api.settings import get_settings; "
            "s = get_settings(); print(json.dumps({"
            "'name': s.ENS_NAME, 'key': s.ENS_PRIVATE_KEY, "
            "'rpc': s.MAINNET_RPC_URL}))",
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    return json.loads(result.stdout)


def test_default_ens_identity_without_credentials():
    assert load_settings({}) == {
        "name": "nobleport.eth",
        "key": "",
        "rpc": "",
    }


def test_explicit_environment_configuration_is_preserved():
    assert load_settings({
        "ENS_NAME": "configured-name.eth",
        "ENS_PRIVATE_KEY": "test-only-not-a-wallet-key",
        "MAINNET_RPC_URL": "https://rpc.example.invalid",
    }) == {
        "name": "configured-name.eth",
        "key": "test-only-not-a-wallet-key",
        "rpc": "https://rpc.example.invalid",
    }


def test_explicit_empty_ens_name_is_not_replaced_by_default():
    assert load_settings({"ENS_NAME": ""})["name"] == ""


def test_example_environment_uses_canonical_name_and_no_key():
    assignments = [
        line.strip().split("=", 1)
        for line in (ROOT / ".env.example").read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    names = [value for key, value in assignments if key == "ENS_NAME"]
    keys = [value for key, value in assignments if key == "ENS_PRIVATE_KEY"]
    assert names == ["nobleport.eth"]
    assert keys == [""]


@pytest.mark.parametrize("path", ["README.md", "docs/register-eth-name.md"])
def test_documented_ens_identity_and_registration_link(path):
    content = (ROOT / path).read_text()
    assert "`nobleport.eth`" in content
    assert "https://app.ens.domains/nobleport.eth" in content
    assert "noblport.eth" not in content
