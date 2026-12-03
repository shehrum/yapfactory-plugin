import json

import httpx
import pytest
import respx

pytest.importorskip("crewai")

from yapfactory.crewai import YapFactoryCrewToolkit, yapfactory_tools  # noqa: E402

BASE = "https://yapfactory.com/api/v1"
CAMPAIGN = "3b2f6c1e-7a54-4d0b-9f1a-6e5d4c3b2a19"


def by_name(tools):
    return {t.name: t for t in tools}


def test_leaves_out_tools_that_reach_people_without_approval():
    tools = by_name(yapfactory_tools(api_key="k"))
    assert "search_creators" in tools and "create_campaign_draft" in tools
    assert "invite_creators" not in tools and "publish_campaign" not in tools
    assert "invite_creators" in by_name(yapfactory_tools(api_key="k", allow_unapproved=True))
    assert "invite_creators" in by_name(yapfactory_tools(api_key="k", approve=lambda name, args: True))


def test_args_schema_and_description():
    tool = by_name(yapfactory_tools(api_key="k", access="read"))["search_creators"]
    assert "niches" in tool.args_schema.model_json_schema()["properties"]
    assert "search_creators" in tool.formatted_description


@respx.mock
def test_run_returns_json_text_and_errors_as_data():
    route = respx.get(f"{BASE}/creators").mock(return_value=httpx.Response(200, json={"data": [{"id": "c1"}]}))
    tool = by_name(yapfactory_tools(api_key="k"))["search_creators"]
    out = tool.run(niches=["skincare"], limit=3)
    assert json.loads(out) == {"data": [{"id": "c1"}]}
    assert str(route.calls.last.request.url) == f"{BASE}/creators?niches=skincare&limit=3"

    respx.get(f"{BASE}/me").mock(return_value=httpx.Response(401, json={"error": {"code": "unauthorized", "message": "Bad key."}}))
    out = by_name(yapfactory_tools(api_key="k"))["get_account"].run()
    assert json.loads(out) == {"error": {"code": "unauthorized", "message": "Bad key.", "status": 401}}


@respx.mock
def test_approval_is_asked_before_reaching_people():
    route = respx.post(f"{BASE}/campaigns/{CAMPAIGN}/invites").mock(return_value=httpx.Response(200, json={"data": {}}))
    toolkit = YapFactoryCrewToolkit(api_key="k", approve=lambda name, args: name != "invite_creators")
    out = by_name(toolkit.get_tools())["invite_creators"].run(campaignId=CAMPAIGN, creatorIds=["c1"])
    assert json.loads(out)["error"]["code"] == "not_approved"
    assert not route.called
