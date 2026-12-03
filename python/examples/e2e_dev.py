"""End-to-end check against a running Yap Factory server (a local dev server by default), with a brand key.

    YAPFACTORY_API_KEY=yf_live_… python examples/e2e_dev.py [http://localhost:3300/api/v1]

Lists campaigns with the plain client, then with the LangChain tool, and checks they agree. Reads only.
"""

import json
import sys

from yapfactory import YapFactory, YapFactoryError

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3300/api/v1"


def summary(result):
    rows = result["data"]
    return [(c.get("id"), c.get("title"), c.get("status")) for c in rows]


with YapFactory(base_url=BASE_URL, access="read") as yf:
    account = yf.call("get_account")["data"]
    print("account:", {k: account.get(k) for k in ("sides", "country", "currency", "environment")})
    plain = yf.call("list_campaigns", limit=5)
    print(f"plain client: {len(plain['data'])} campaigns, hasMore={plain.get('hasMore')}")
    for row in summary(plain):
        print("  ", row)
    try:
        yf.call("get_campaign", campaign_id="00000000-0000-4000-8000-000000000000")
    except YapFactoryError as err:
        print("expected error:", err.to_dict())

try:
    from yapfactory.langchain import YapFactoryToolkit
except ImportError:
    print("langchain not installed: skipped the tool check")
    sys.exit(0)

toolkit = YapFactoryToolkit(base_url=BASE_URL, access="read", side="brand")
tool = {t.name: t for t in toolkit.get_tools()}["list_campaigns"]
msg = tool.invoke({"type": "tool_call", "id": "call_e2e_1", "name": "list_campaigns", "args": {"limit": 5}})
via_tool = json.loads(msg.content)
print(f"langchain tool: {len(via_tool['data'])} campaigns (ToolMessage for {msg.tool_call_id})")
assert summary(via_tool) == summary(plain), "the tool and the plain client disagree"
print("OK: plain client and LangChain tool agree")

try:
    from yapfactory.crewai import yapfactory_tools as crewai_tools
except ImportError:
    sys.exit(0)

crew_tool = {t.name: t for t in crewai_tools(base_url=BASE_URL, access="read")}["list_campaigns"]
via_crew = json.loads(crew_tool.run(limit=5))
assert summary(via_crew) == summary(plain), "the CrewAI tool and the plain client disagree"
print(f"OK: CrewAI tool agrees too ({len(via_crew['data'])} campaigns)")
