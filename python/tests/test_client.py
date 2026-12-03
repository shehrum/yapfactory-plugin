import asyncio
import json

import httpx
import pytest
import respx

from yapfactory import (
    OPERATIONS,
    AsyncYapFactory,
    MissingApiKeyError,
    YapFactory,
    YapFactoryError,
    __version__,
    select_operations,
)

BASE = "https://yapfactory.com/api/v1"
CAMPAIGN = "3b2f6c1e-7a54-4d0b-9f1a-6e5d4c3b2a19"


def names(ops):
    return [op.name for op in ops]


def test_one_operation_per_api_operation():
    assert len(OPERATIONS) == 30
    assert len({op.name for op in OPERATIONS}) == len(OPERATIONS)
    for op in OPERATIONS:
        assert op.tier in ("read", "write", "outbound", "money")
        assert op.side in ("everyone", "brand", "creator")
        assert op.input_schema["type"] == "object"
        assert op.input_schema["additionalProperties"] is False
        assert op.method in ("GET", "POST", "PATCH", "DELETE")


def test_filters_by_access_side_and_name():
    read = names(select_operations("read"))
    assert "search_creators" in read
    assert "create_campaign_draft" not in read
    assert "invite_creators" not in read
    write = names(select_operations("write"))
    assert "create_campaign_draft" in write
    assert "invite_creators" not in write
    assert "start_deal" not in write
    everything = names(select_operations("all"))
    assert "invite_creators" in everything and "start_deal" in everything
    creator = names(select_operations(side="creator"))
    assert "browse_campaigns" in creator and "get_account" in creator
    assert "search_creators" not in creator
    assert names(select_operations(only=["getCreator"])) == ["get_creator"]
    assert names(select_operations(only=["get_creator"])) == ["get_creator"]
    with pytest.raises(ValueError, match="Unknown Yap Factory tool"):
        select_operations(only=["nope"])
    with pytest.raises(ValueError):
        select_operations("admin")


@respx.mock
def test_get_sends_query_repeats_arrays_and_bearer_token():
    route = respx.get(f"{BASE}/creators").mock(
        return_value=httpx.Response(200, json={"data": [], "nextCursor": None, "hasMore": False})
    )
    with YapFactory("yf_live_abc") as yf:
        out = yf.call("search_creators", niches=["skincare", "pets"], country="US", limit=5, verifiedOnly=True)
    assert out == {"data": [], "nextCursor": None, "hasMore": False}
    req = route.calls.last.request
    assert str(req.url) == f"{BASE}/creators?niches=skincare&niches=pets&country=US&limit=5&verifiedOnly=true"
    assert req.headers["Authorization"] == "Bearer yf_live_abc"
    assert req.headers["User-Agent"] == f"yapfactory-python/{__version__}"
    assert "Idempotency-Key" not in req.headers
    assert req.content == b""


@respx.mock
def test_post_fills_path_sends_body_and_idempotency_key():
    route = respx.post(f"http://localhost:3300/api/v1/campaigns/{CAMPAIGN}/invites").mock(
        return_value=httpx.Response(200, json={"data": {"invited": []}})
    )
    yf = YapFactory("k", base_url="http://localhost:3300/api/v1/")
    yf.call("invite_creators", campaign_id=CAMPAIGN, creator_ids=["c1"], idempotency_key="py-call_abc")
    req = route.calls.last.request
    assert req.method == "POST"
    assert json.loads(req.content) == {"creatorIds": ["c1"]}
    assert req.headers["Idempotency-Key"] == "py-call_abc"
    assert req.headers["Content-Type"] == "application/json"


@respx.mock
def test_random_idempotency_key_when_none_given():
    route = respx.post(f"{BASE}/campaigns/{CAMPAIGN}/publish").mock(return_value=httpx.Response(200, json={"data": {}}))
    yf = YapFactory("k")
    yf.call("publish_campaign", campaignId=CAMPAIGN)
    yf.call("publish_campaign", campaignId=CAMPAIGN)
    keys = [c.request.headers["Idempotency-Key"] for c in route.calls]
    assert all(k.startswith("py-") for k in keys) and keys[0] != keys[1]


@respx.mock
def test_errors_raise_with_the_js_fields():
    respx.get(f"{BASE}/me").mock(
        return_value=httpx.Response(
            429,
            json={"error": {"code": "rate_limited", "message": "Slow down a little.", "requestId": "req_1"}},
            headers={"Retry-After": "7"},
        )
    )
    with pytest.raises(YapFactoryError) as info:
        YapFactory("k").call("get_account")
    err = info.value
    assert (err.code, err.message, err.status, err.request_id, err.retry_after_seconds) == (
        "rate_limited",
        "Slow down a little.",
        429,
        "req_1",
        7,
    )
    assert err.to_dict() == {
        "error": {
            "code": "rate_limited",
            "message": "Slow down a little.",
            "status": 429,
            "request_id": "req_1",
            "retry_after_seconds": 7,
        }
    }


@respx.mock
def test_non_json_error_and_network_error():
    respx.get(f"{BASE}/me").mock(return_value=httpx.Response(502, text="<html>bad gateway</html>"))
    with pytest.raises(YapFactoryError) as info:
        YapFactory("k").call("get_account")
    assert info.value.to_dict() == {
        "error": {"code": "http_error", "message": "Yap Factory returned HTTP 502.", "status": 502}
    }
    respx.get(f"{BASE}/deals").mock(side_effect=httpx.ConnectError("boom"))
    with pytest.raises(YapFactoryError) as info:
        YapFactory("k").call("list_deals")
    assert info.value.code == "network_error" and info.value.status == 0


def test_missing_key_explains(monkeypatch):
    monkeypatch.delenv("YAPFACTORY_API_KEY", raising=False)
    with pytest.raises(MissingApiKeyError, match="YAPFACTORY_API_KEY"):
        YapFactory().call("get_account")


@respx.mock
def test_key_from_environment(monkeypatch):
    monkeypatch.setenv("YAPFACTORY_API_KEY", "yf_live_env")
    route = respx.get(f"{BASE}/me").mock(return_value=httpx.Response(200, json={"data": {}}))
    YapFactory().call("get_account")
    assert route.calls.last.request.headers["Authorization"] == "Bearer yf_live_env"


def test_refuses_operations_outside_access_and_unknown_args():
    yf = YapFactory("k", access="read")
    with pytest.raises(ValueError, match="access='read'"):
        yf.call("invite_creators", campaignId=CAMPAIGN, creatorIds=["c1"])
    with pytest.raises(TypeError, match="unknown argument 'nope'"):
        yf.call("search_creators", nope=1)
    with pytest.raises(TypeError, match="needs campaignId"):
        yf.call("get_campaign")


@respx.mock
def test_async_client():
    route = respx.patch(f"{BASE}/campaigns/{CAMPAIGN}/brief").mock(
        return_value=httpx.Response(200, json={"data": {"ok": True}})
    )

    async def main():
        async with AsyncYapFactory("k") as yf:
            return await yf.call("update_campaign_brief", campaignId=CAMPAIGN, cta="Download it")

    assert asyncio.run(main()) == {"data": {"ok": True}}
    req = route.calls.last.request
    assert req.method == "PATCH"
    assert json.loads(req.content) == {"cta": "Download it"}
    assert req.headers["Idempotency-Key"].startswith("py-")
