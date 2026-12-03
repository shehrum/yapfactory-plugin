"""The approval recipe in the README: HumanInTheLoopMiddleware(interrupt_on=toolkit.interrupt_on())."""

import httpx
import pytest
import respx

pytest.importorskip("langchain.agents.middleware")

from langchain.agents import create_agent  # noqa: E402
from langchain.agents.middleware import HumanInTheLoopMiddleware  # noqa: E402
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

from yapfactory.langchain import YapFactoryToolkit  # noqa: E402

CAMPAIGN = "3b2f6c1e-7a54-4d0b-9f1a-6e5d4c3b2a19"


class FakeModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def _agent():
    model = FakeModel(
        messages=iter(
            [
                AIMessage(content="", tool_calls=[{"name": "publish_campaign", "args": {"campaignId": CAMPAIGN}, "id": "call_1"}]),
                AIMessage(content="Done."),
            ]
        )
    )
    toolkit = YapFactoryToolkit(api_key="k")
    return create_agent(
        model,
        tools=toolkit.get_tools(),
        middleware=[HumanInTheLoopMiddleware(interrupt_on=toolkit.interrupt_on())],
        checkpointer=InMemorySaver(),
    )


@respx.mock
@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_publishing_waits_for_the_person(decision):
    route = respx.post(f"https://yapfactory.com/api/v1/campaigns/{CAMPAIGN}/publish").mock(
        return_value=httpx.Response(200, json={"data": {"status": "live"}})
    )
    agent = _agent()
    config = {"configurable": {"thread_id": decision}}
    first = agent.invoke({"messages": [{"role": "user", "content": "Publish my campaign."}]}, config)
    assert first.get("__interrupt__"), "the agent should stop before publishing"
    assert not route.called
    answer = {"type": "approve"} if decision == "approve" else {"type": "reject", "message": "Not yet."}
    agent.invoke(Command(resume={"decisions": [answer]}), config)
    assert route.called is (decision == "approve")
    if decision == "approve":
        assert route.calls.last.request.headers["Idempotency-Key"] == "py-call_1"
