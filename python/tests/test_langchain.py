import asyncio
import json

import httpx
import pytest
import respx

pytest.importorskip("langchain_core")

from langchain_core.utils.function_calling import convert_to_openai_tool  # noqa: E402

from yapfactory import OPERATIONS  # noqa: E402
from yapfactory.langchain import YapFactoryToolkit, yapfactory_tools  # noqa: E402

BASE = "https://yapfactory.com/api/v1"
CAMPAIGN = "3b2f6c1e-7a54-4d0b-9f1a-6e5d4c3b2a19"


def by_name(tools):
    return {t.name: t for t in tools}


def test_one_tool_per_operation_with_a_json_schema_for_each():
    tools = by_name(yapfactory_tools(api_key="k"))
    assert len(tools) == len(OPERATIONS)
    for tool in tools.values():
        params = convert_to_openai_tool(tool)["function"]["parameters"]
        assert params["type"] == "object"
    params = convert_to_openai_tool(tools["invite_creators"])["function"]["parameters"]
    assert set(params["required"]) == {"campaignId", "creatorIds"}
    assert params["properties"]["creatorIds"]["maxItems"] == 8


def test_marks_tools_that_reach_people():
    toolkit = YapFactoryToolkit(api_key="k")
    interrupt = toolkit.interrupt_on()
    assert interrupt["invite_creators"] is True
    assert interrupt["publish_campaign"] is True
    assert interrupt["schedule_post"] is True
    assert "search_creators" not in interrupt
    assert "start_deal" not in interrupt  # returns a link, moves no money
    tools = by_name(toolkit.get_tools())
    assert tools["invite_creators"].metadata["yapfactory_reaches_people"] is True
    assert "yapfactory:reaches-people" in tools["invite_creators"].tags
    assert tools["search_creators"].metadata["yapfactory_reaches_people"] is False


def test_filters():
    read = by_name(yapfactory_tools(api_key="k", access="read"))
    assert "search_creators" in read and "create_campaign_draft" not in read
    assert list(by_name(yapfactory_tools(api_key="k", only=["get_creator"]))) == ["get_creator"]


@respx.mock
def test_tool_call_sends_body_and_idempotency_key_from_tool_call_id():
    route = respx.post(f"{BASE}/campaigns/{CAMPAIGN}/invites").mock(
        return_value=httpx.Response(200, json={"data": {"invited": ["c1"]}})
    )
    tool = by_name(yapfactory_tools(api_key="k"))["invite_creators"]
    msg = tool.invoke(
        {"type": "tool_call", "id": "call_abc", "name": "invite_creators",
         "args": {"campaignId": CAMPAIGN, "creatorIds": ["c1"]}}
    )
    assert json.loads(msg.content) == {"data": {"invited": ["c1"]}}
    assert msg.tool_call_id == "call_abc"
    req = route.calls.last.request
    assert json.loads(req.content) == {"creatorIds": ["c1"]}
    assert req.headers["Idempotency-Key"] == "py-call_abc"


@respx.mock
def test_plain_invoke_and_nested_objects():
    route = respx.post(f"{BASE}/posts").mock(return_value=httpx.Response(200, json={"data": {"id": "p1"}}))
    tool = by_name(yapfactory_tools(api_key="k"))["schedule_post"]
    out = tool.invoke(
        {
            "accounts": [{"accountId": CAMPAIGN}],
            "media": [{"deliverableId": CAMPAIGN}],
            "caption": "New drop",
            "publishAt": "2026-12-10T17:00:00Z",
            "tiktok": {"privacy": "PUBLIC_TO_EVERYONE", "disclose": True},
        }
    )
    assert out == {"data": {"id": "p1"}}
    body = json.loads(route.calls.last.request.content)
    # Optional fields the model didn't set are left out, nested ones too.
    assert body == {
        "accounts": [{"accountId": CAMPAIGN}],
        "media": [{"deliverableId": CAMPAIGN}],
        "caption": "New drop",
        "publishAt": "2026-12-10T17:00:00Z",
        "tiktok": {"privacy": "PUBLIC_TO_EVERYONE", "disclose": True},
    }
    assert route.calls.last.request.headers["Idempotency-Key"].startswith("py-")


@respx.mock
def test_errors_come_back_as_data():
    respx.get(f"{BASE}/me").mock(
        return_value=httpx.Response(404, json={"error": {"code": "not_found", "message": "Nothing here.", "requestId": "r"}})
    )
    out = by_name(yapfactory_tools(api_key="k"))["get_account"].invoke({})
    assert out == {"error": {"code": "not_found", "message": "Nothing here.", "status": 404, "request_id": "r"}}


@respx.mock
def test_approve_callback_and_async():
    route = respx.post(f"{BASE}/campaigns/{CAMPAIGN}/publish").mock(return_value=httpx.Response(200, json={"data": {}}))
    asked = []

    def approve(name, args):
        asked.append((name, args))
        return False

    tool = by_name(yapfactory_tools(api_key="k", approve=approve))["publish_campaign"]
    out = tool.invoke({"campaignId": CAMPAIGN})
    assert out["error"]["code"] == "not_approved"
    assert asked == [("publish_campaign", {"campaignId": CAMPAIGN})]
    assert not route.called

    async def yes(name, args):
        return True

    tool = by_name(yapfactory_tools(api_key="k", approve=yes))["publish_campaign"]
    assert asyncio.run(tool.ainvoke({"campaignId": CAMPAIGN})) == {"data": {}}
    assert route.called


def test_invalid_args_are_rejected_before_any_call():
    tool = by_name(yapfactory_tools(api_key="k"))["list_deals"]
    with pytest.raises(ValueError):
        tool.invoke({"status": "nope"})
