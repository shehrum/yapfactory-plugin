"""Yap Factory tools for LangChain and LangGraph. ``pip install "yapfactory[langchain]"``.

::

    from yapfactory.langchain import YapFactoryToolkit

    toolkit = YapFactoryToolkit(access="read")
    tools = toolkit.get_tools()

Tools that reach other people (publishing, invites, messages, scheduled posts) carry
``metadata["yapfactory_reaches_people"] = True`` and the ``yapfactory:reaches-people`` tag, and
``toolkit.interrupt_on()`` is ready for LangChain's ``HumanInTheLoopMiddleware``.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Type

try:
    from langchain_core.tools import BaseTool
except ImportError as err:  # pragma: no cover
    raise ImportError('yapfactory.langchain needs LangChain: pip install "yapfactory[langchain]"') from err

from pydantic import BaseModel, ConfigDict

from ._schema import model_from_schema, to_api_args
from ._tools import Approver, Toolset
from .client import AsyncYapFactory, YapFactory
from .operations import Operation

__all__ = ["YapFactoryTool", "YapFactoryToolkit", "yapfactory_tools"]

_CALL_ID = "__yapfactory_tool_call_id"


class YapFactoryTool(BaseTool):
    """One Yap Factory API operation as a LangChain tool. Returns the API's JSON, or ``{"error": {...}}``."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    operation: Any  # Operation
    toolset: Any  # Toolset; Any keeps pydantic from inspecting it.
    args_schema: Optional[Type[BaseModel]] = None

    def _to_args_and_kwargs(self, tool_input: Any, tool_call_id: Optional[str], *rest: Any, **kw: Any) -> Tuple[tuple, dict]:
        # Carry the model's tool call id through to _run, so the Idempotency-Key is stable for that call.
        args, kwargs = super()._to_args_and_kwargs(tool_input, tool_call_id, *rest, **kw)
        if tool_call_id:
            kwargs[_CALL_ID] = tool_call_id
        return args, kwargs

    def _api_args(self, kwargs: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[str]]:
        call_id = kwargs.pop(_CALL_ID, None)
        kwargs.pop("run_manager", None)
        values = {k: v for k, v in kwargs.items() if v is not None}
        args = to_api_args(self.args_schema, values) if self.args_schema is not None else values
        return args, call_id

    def _run(self, **kwargs: Any) -> Any:
        args, call_id = self._api_args(kwargs)
        return self.toolset.run(self.operation, args, call_id)

    async def _arun(self, **kwargs: Any) -> Any:
        args, call_id = self._api_args(kwargs)
        return await self.toolset.arun(self.operation, args, call_id)


def _tool(op: Operation, toolset: Toolset) -> YapFactoryTool:
    tags = ["yapfactory", f"yapfactory:{op.tier}"]
    if op.reaches_people:
        tags.append("yapfactory:reaches-people")
    return YapFactoryTool(
        name=op.name,
        description=op.description,
        args_schema=model_from_schema("".join(p.title() for p in op.name.split("_")) + "Input", op.input_schema),
        operation=op,
        toolset=toolset,
        tags=tags,
        metadata={
            "yapfactory_operation": op.name,
            "yapfactory_tier": op.tier,
            "yapfactory_side": op.side,
            "yapfactory_reaches_people": op.reaches_people,
        },
    )


class YapFactoryToolkit:
    """Every Yap Factory API operation as a LangChain tool, named like the API (``search_creators``).

    Args:
        api_key: An API key (``yf_live_…``) or OAuth access token. Defaults to ``YAPFACTORY_API_KEY``.
        access: ``"read"``: only tools that change nothing. ``"write"``: also your own drafts, briefs and scheduled
            posts. ``"all"`` (default): also tools that reach other people, and the payment links.
        side: ``"brand"`` or ``"creator"``: only that side's tools (shared tools stay).
        only: Only these tools, e.g. ``["search_creators", "get_creator"]``.
        approve: ``approve(tool_name, args) -> bool``, asked before any tool that reaches people. For LangGraph
            agents, prefer ``HumanInTheLoopMiddleware(interrupt_on=toolkit.interrupt_on())``.
        client, async_client: Your own ``YapFactory`` / ``AsyncYapFactory`` instead of the options above.
        base_url, timeout, headers: Passed to the client.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        access: str = "all",
        side: Optional[str] = None,
        only: Optional[Iterable[str]] = None,
        approve: Optional[Approver] = None,
        client: Optional[YapFactory] = None,
        async_client: Optional[AsyncYapFactory] = None,
        base_url: Optional[str] = None,
        timeout: Optional[float] = 30.0,
        headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.toolset = Toolset(
            api_key,
            client=client,
            async_client=async_client,
            approve=approve,
            base_url=base_url,
            access=access,
            side=side,
            only=only,
            timeout=timeout,
            headers=headers,
        )
        self._tools = [_tool(op, self.toolset) for op in self.toolset.operations]

    def get_tools(self) -> List[YapFactoryTool]:
        return list(self._tools)

    @property
    def operations(self) -> Tuple[Operation, ...]:
        return self.toolset.operations

    def interrupt_on(self) -> Dict[str, bool]:
        """``{tool_name: True}`` for each tool that reaches other people, for ``HumanInTheLoopMiddleware``."""
        return self.toolset.interrupt_on()

    def reaching_people(self) -> List[str]:
        """Names of the tools that tell other people straight away."""
        return [op.name for op in self.operations if op.reaches_people]


def yapfactory_tools(api_key: Optional[str] = None, **options: Any) -> List[YapFactoryTool]:
    """Just the tools: ``tools = yapfactory_tools(access="read")``. Takes the same options as ``YapFactoryToolkit``."""
    return YapFactoryToolkit(api_key, **options).get_tools()
