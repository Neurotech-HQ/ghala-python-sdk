import pickle

import httpx
import pytest

from ghala import VERSION, Ghala
from ghala.errors import GhalaError

from .conftest import KEY, Fake, make_rig


def test_refuses_to_start_without_a_key():
    with pytest.raises(ValueError, match="No Ghala key"):
        Ghala()


def test_reads_the_key_from_the_environment(monkeypatch):
    monkeypatch.setenv("GHALA_KEY", "ghala_test_envkey_secret")
    fake = Fake().reply(200, {"wallet": {}})
    g = Ghala(http_client=httpx.Client(transport=httpx.MockTransport(fake)))
    g.wallet.balance()
    assert fake.header("authorization") == "Bearer ghala_test_envkey_secret"
    assert g.is_test_key()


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
    from importlib.metadata import version

    from ghala import __version__

    assert __version__ == VERSION == version("ghala")


def test_the_key_is_not_visible_through_vars_repr_str_or_a_dump():
    g = make_rig().ghala
    seen = " ".join(
        [repr(vars(g)), repr(g.__dict__), repr(g), str(g), repr(vars(g.messages)), repr(vars(g)["_api_key"])]
    )
    assert "secretsecretsecret" not in seen
    with pytest.raises(TypeError):
        pickle.dumps(vars(g)["_api_key"])


def test_a_redirect_is_an_error_and_is_not_retried(rig):
    rig.http.reply(301, None, {"Location": "https://elsewhere.test/v1/messages"})
    with pytest.raises(GhalaError) as e:
        rig.ghala.messages.send(channel="sms", from_="ACME", to="255712345678", text="Hi")
    assert (e.value.error_code, e.value.status, e.value.retryable) == ("unexpected_redirect", 301, False)
    assert len(rig.http.requests) == 1


def test_a_stalled_or_cut_body_is_a_network_error(make):
    r = make(max_retries=0)
    r.http.fail(httpx.ReadError("cut"))
    with pytest.raises(GhalaError) as e:
        r.ghala.wallet.balance()
    assert e.value.error_code == "network_error"


@pytest.mark.parametrize("url", ["http://api.ghala.io", "ftp://x.test", "not a url", "https://"])
def test_refuses_a_base_url_that_would_send_the_key_in_clear_text(url):
    with pytest.raises(ValueError):
        Ghala("ghala_test_a_b", base_url=url)


@pytest.mark.parametrize(
    "url", ["https://api.ghala.io", "http://localhost:8080", "http://127.0.0.1:9", "http://[::1]:9"]
)
def test_allows_https_and_loopback_http(url):
    Ghala("ghala_test_a_b", base_url=url)


def test_also_checks_the_environment_url(monkeypatch):
    monkeypatch.setenv("GHALA_API_URL", "http://api.ghala.io")
    with pytest.raises(ValueError):
        Ghala("ghala_test_a_b")
