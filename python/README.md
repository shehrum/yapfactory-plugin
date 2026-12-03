# yapfactory

[Yap Factory](https://yapfactory.com) for Python agents: a plain API client, plus tools for [LangChain](https://www.langchain.com) and [CrewAI](https://www.crewai.com). Give your agent the Yap Factory UGC marketplace. It can:

- search UGC creators and read their profiles;
- draft, publish and manage campaigns, and invite creators;
- keep deals moving: messages and draft feedback;
- schedule finished videos to the brand's own TikTok and Instagram.

Creators can browse campaigns, ask to join and answer invites.

Every [Yap Factory API operation](https://yapfactory.com/developers/api) is one tool. No tool moves money: starting a deal and approving a draft return a link to finish on yapfactory.com.

## Install

```bash
pip install yapfactory                # the client
pip install "yapfactory[langchain]"   # + LangChain tools
pip install "yapfactory[crewai]"      # + CrewAI tools
```

Python 3.9+ (CrewAI needs 3.10+). The client needs only `httpx`.

## API key

In Yap Factory, open **Settings → AI agents → Make an API key** and set it as `YAPFACTORY_API_KEY`. The tools act as that account: a brand key gets the brand tools, a creator key the creator tools. To act for other people, get each person's token with [OAuth](https://yapfactory.com/developers/oauth) and pass it as `api_key`.

## Quick start

### Plain client

```python
from yapfactory import YapFactory

yf = YapFactory()  # reads YAPFACTORY_API_KEY

creators = yf.call("search_creators", niches=["skincare"], limit=3)
for c in creators["data"]:
    print(c["name"], c["rate"]["formatted"], c["summary"])

campaigns = yf.call("list_campaigns")
```

Arguments use the API's names (`campaignId`) or snake_case (`campaign_id`). `AsyncYapFactory` is the same with `await yf.call(...)`.

### LangChain

```python
from langchain.agents import create_agent
from yapfactory.langchain import YapFactoryToolkit

toolkit = YapFactoryToolkit(access="read")

agent = create_agent("anthropic:claude-sonnet-4-5", tools=toolkit.get_tools())
result = agent.invoke(
    {"messages": [{"role": "user", "content": "Find three UGC creators for my skincare campaign and say why each one fits."}]}
)
print(result["messages"][-1].content)
```

The tools are ordinary LangChain `BaseTool`s with a pydantic `args_schema`, so they work with LangGraph, `bind_tools` and any chat model that calls tools. Both `invoke` and `ainvoke` work.

### CrewAI

```python
from crewai import Agent, Crew, Task
from yapfactory.crewai import yapfactory_tools

scout = Agent(
    role="UGC scout",
    goal="Find creators who fit the brand's campaign",
    backstory="You know short-form video and what makes a creator a good fit.",
    tools=yapfactory_tools(access="read"),
)
task = Task(
    description="Find three UGC creators for my skincare campaign and say why each one fits.",
    expected_output="Three creators, one line each on why.",
    agent=scout,
)
print(Crew(agents=[scout], tasks=[task]).kickoff())
```

## Ask before anything reaches people

Some tools tell other people straight away:
- publishing, pausing or closing a campaign;
- inviting or passing on a creator;
- asking for changes to a draft;
- messages;
- asking to join or answering an invite;
- scheduled posts.

These are the `outbound` operations (`op.reaches_people` is `True`).

**LangChain / LangGraph.** Each of those tools carries `metadata["yapfactory_reaches_people"] = True` and the `yapfactory:reaches-people` tag, and `toolkit.interrupt_on()` plugs straight into LangChain's `HumanInTheLoopMiddleware`, so the agent stops and waits for your user's yes:

```python
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from yapfactory.langchain import YapFactoryToolkit

toolkit = YapFactoryToolkit()

agent = create_agent(
    "anthropic:claude-sonnet-4-5",
    tools=toolkit.get_tools(),
    middleware=[HumanInTheLoopMiddleware(interrupt_on=toolkit.interrupt_on())],
    checkpointer=InMemorySaver(),
)
config = {"configurable": {"thread_id": "1"}}

result = agent.invoke(
    {"messages": [{"role": "user", "content": "Draft a UGC campaign for my app, then invite the three best-fitting creators."}]},
    config,
)
# result["__interrupt__"] lists the calls waiting for a yes. Show them to your user, then:
agent.invoke(Command(resume={"decisions": [{"type": "approve"}]}), config)
```

**CrewAI** has no approval step of its own, so `yapfactory.crewai` leaves those tools out unless you pass `approve`, a function asked before each one:

```python
def approve(tool_name: str, args: dict) -> bool:
    return input(f"Run {tool_name} with {args}? [y/N] ").strip().lower() == "y"

tools = yapfactory_tools(approve=approve)
```

`approve` works with the LangChain toolkit too (it may be async there). A "no" returns `{"error": {"code": "not_approved", ...}}` to the model. For agents that run unattended, use `access="write"`, which leaves out everything that reaches people.

## Access levels and options

| Option | Default | |
|---|---|---|
| `api_key` | `YAPFACTORY_API_KEY` | An API key (`yf_live_…`) or OAuth access token |
| `access` | `"all"` | `"read"`: only tools that change nothing. `"write"`: also your own drafts, briefs and scheduled posts. `"all"`: also tools that reach people, and the payment links |
| `side` | both | `"brand"` or `"creator"`: only that side's tools (shared tools stay) |
| `only` | every tool | Tool names, e.g. `["search_creators", "get_creator"]` |
| `base_url` | `https://yapfactory.com/api/v1` | Another Yap Factory host |
| `timeout`, `headers` | `30`, none | Seconds per request; extra headers |
| `http_client` | none | Your own `httpx.Client` / `httpx.AsyncClient` (plain clients only) |

The toolkits take the same options (or `client=` / `async_client=`), plus `approve`. The CrewAI toolkit also takes `allow_unapproved=True`, for crews a person watches.

## Results and errors

- Each call returns the API's JSON:
  - `{"data": ...}` for single results;
  - lists also carry `nextCursor` and `hasMore`;
  - money is `{"minor", "currency", "formatted"}`.
- If the API refuses a call, the plain client raises `YapFactoryError` with `code`, `message`, `status`, `request_id` and `retry_after_seconds`. `message` is safe to show people.
- The tools don't raise: they return `{"error": {"code", "message", "status", "request_id"?, "retry_after_seconds"?}}` so the model can explain it. `status` is 0 when the call never got an answer (`network_error`, `timeout`) or wasn't approved (`not_approved`).
- Calls that change something send an `Idempotency-Key`. Tools make it from the model's tool call id, so a retried step never runs twice; with the plain client, pass `idempotency_key=` to make retries safe.
- Rate limits are per key, per minute: 120 reads, 20 writes and 10 calls that reach people.

## Tools

`get_account`, `list_deals`, `get_deal`, `send_deal_message`, `search_creators`, `get_creator`, `list_products`, `list_campaigns`, `create_campaign_draft`, `get_campaign`, `update_campaign_brief`, `publish_campaign`, `set_campaign_status`, `invite_creators`, `pass_on_creator`, `request_revision`, `browse_campaigns`, `view_campaign_brief`, `ask_to_join`, `respond_to_invite`, `list_post_accounts`, `get_post_account`, `list_postable_videos`, `prepare_post_upload`, `schedule_post`, `list_posts`, `update_post`, `cancel_post`, `start_deal`, `approve_draft`.

The names match the [MCP tools](https://yapfactory.com/developers/tools) and the REST operation ids. Details for each: [yapfactory.com/developers/api](https://yapfactory.com/developers/api). `yapfactory.OPERATIONS` has each one's method, path, tier, side and input JSON Schema; they are generated from the [OpenAPI spec](https://yapfactory.com/api/v1/openapi.json) (`python scripts/generate.py`).

## OpenAI Agents SDK

No wrapper needed: point it at the [MCP server](https://yapfactory.com/developers/mcp).

```python
import asyncio, os
from agents import Agent, Runner
from agents.mcp import MCPServerStreamableHttp

async def main():
    async with MCPServerStreamableHttp(
        name="Yap Factory",
        params={
            "url": "https://yapfactory.com/mcp",
            "headers": {"Authorization": f"Bearer {os.environ['YAPFACTORY_API_KEY']}"},
        },
    ) as yapfactory:
        agent = Agent(name="UGC scout", instructions="Help the brand find UGC creators.", mcp_servers=[yapfactory])
        result = await Runner.run(agent, "Find three UGC creators for my skincare campaign.")
        print(result.final_output)

asyncio.run(main())
```

## Links

- Docs: https://yapfactory.com/developers/python
- MCP server (for ChatGPT, Claude and other assistants): https://yapfactory.com/developers/mcp
- Vercel AI SDK (TypeScript): https://yapfactory.com/developers/ai-sdk
- Support: support@yapfactory.com

MIT licence.
