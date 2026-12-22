import pickle
import re

import httpx
import pytest

from ghala import VERSION, Ghala
from ghala.errors import GhalaError

from .conftest import KEY, make_rig


def test_refuses_to_start_without_a_key():
    with pytest.raises(ValueError, match="No Ghala key"):
        Ghala()


def test_reads_the_key_from_the_environment(monkeypatch):
    monkeypatch.setenv("GHALA_KEY", "ghala_test_envkey_secret")
    fake_rig = make_rig(api_key=None)
    fake_rig.ghala._api_key = "ghala_test_envkey_secret"
    fake_rig.http.reply(200, {"wallet": {}})
    fake_rig.ghala.wallet.balance()
    assert fake_rig.http.header("authorization") == "Bearer ghala_test_envkey_secret"
    assert Ghala().is_test_key()


def test_base_url_default_and_overrides(monkeypatch):
    assert Ghala("ghala_live_a_b").base_url == "https://api.ghala.io"
    monkeypatch.setenv("GHALA_API_URL", "https://example.test/")
    assert Ghala("ghala_live_a_b").base_url == "https://example.test"
    assert Ghala("ghala_live_a_b", base_url="https://other.test").base_url == "https://other.test"


def test_keeps_the_key_out_of_repr_and_pickle():
    g = make_rig().ghala
    assert "secretsecretsecret" not in repr(g)
    assert "ghala_test_abc1" in repr(g)
    with pytest.raises(TypeError):
        pickle.dumps(g)


def test_sends_the_standard_headers_and_no_key_on_a_read(rig):
    rig.http.reply(200, {"wallet": {}})
    rig.ghala.wallet.balance()
    r = rig.http.requests[0]
    assert r.method == "GET" and str(r.url) == "https://api.ghala.io/v1/wallet"
    assert r.headers["authorization"] == f"Bearer {KEY}"
    assert r.headers["accept"] == "application/json"
    assert r.headers["user-agent"] == f"ghala-python/{VERSION}"
    assert "idempotency-key" not in r.headers


def test_encodes_the_query_and_drops_none(rig):
    rig.http.reply(200, {"data": [], "has_more": False})
    rig.ghala.messages.list(phone="+255 712", test=True, status=None, campaign_id="c1", limit=5)
    assert httpx.URL(str(rig.http.requests[0].url)).params.multi_items() == [
        ("phone", "+255 712"),
        ("test", "true"),
        ("campaign_id", "c1"),
        ("limit", "5"),
    ]


def test_an_answer_that_is_not_json_is_an_error(make):
    r = make(max_retries=0)
    r.http.reply_raw(200, "<html>bad gateway</html>")
    with pytest.raises(GhalaError) as e:
        r.ghala.wallet.balance()
    assert e.value.error_code == "unknown" and e.value.status == 200


def test_package_version_and_exported_version_agree():
    from pathlib import Path

    import tomllib

    from ghala import __version__

    assert __version__ == VERSION
    assert re.search(f'VERSION = "{VERSION}"', (Path(__file__).parent.parent / "src/ghala/_version.py").read_text())
    assert (
        "version" in tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text())["project"]["dynamic"]
    )
