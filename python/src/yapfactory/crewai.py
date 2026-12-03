"""Yap Factory tools for CrewAI. ``pip install "yapfactory[crewai]"``.

::

    from crewai import Agent
    from yapfactory.crewai import yapfactory_tools

    scout = Agent(role="UGC scout", goal="…", backstory="…", tools=yapfactory_tools(access="read"))

CrewAI has no per-tool approval step, so tools that reach other people (publishing, invites, messages, scheduled
posts) are left out unless you pass ``approve`` (asked before each of them) or ``allow_unapproved=True``.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

try:
    from crewai.tools import BaseTool
except ImportError as err:  # pragma: no cover
    raise ImportError('yapfactory.crewai needs CrewAI (Python 3.10+): pip install "yapfactory[crewai]"') from err

from pydantic import PrivateAttr

from ._schema import model_from_schema, to_api_args
from ._tools import Approver, Toolset
from .client import AsyncYapFactory, YapFactory
from .operations import Operation

__all__ = ["YapFactoryCrewTool", "YapFactoryCrewToolkit", "yapfactory_tools"]


def _no_cache(_args: Any = None, _result: Any = None) -> bool:
    return False


def _dump(result: Any) -> str:
    return json.dumps(result, ensure_ascii=False)


class YapFactoryCrewTool(BaseTool):
    """One Yap Factory API operation as a CrewAI tool. Returns the API's JSON as text, or ``{"error": {...}}``."""

    _operation: Operation = PrivateAttr()
    _toolset: Toolset = PrivateAttr()

    @property
    def operation(self) -> Operation:
        return self._operation

    def _api_args(self, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        values = {k: v for k, v in kwargs.items() if v is not None}
        return to_api_args(self.args_schema, values)

    def _run(self, **kwargs: Any) -> str:
        return _dump(self._toolset.run(self._operation, self._api_args(kwargs)))

    async def _arun(self, **kwargs: Any) -> str:
        return _dump(await self._toolset.arun(self._operation, self._api_args(kwargs)))


def _tool(op: Operation, toolset: Toolset) -> YapFactoryCrewTool:
    kwargs: Dict[str, Any] = {}
    if op.tier != "read":
        kwargs["cache_function"] = _no_cache  # never answer a change from CrewAI's cache
    tool = YapFactoryCrewTool(
        name=op.name,
        description=op.description,
        args_schema=model_from_schema("".join(p.title() for p in op.name.split("_")) + "Input", op.input_schema),
        **kwargs,
    )
    tool._operation = op
    tool._toolset = toolset
    return tool


class YapFactoryCrewToolkit:
    """Yap Factory API operations as CrewAI tools, named like the API (``search_creators``).

    Args:
        api_key: An API key (``yf_live_…``) or OAuth access token. Defaults to ``YAPFACTORY_API_KEY``.
        access: ``"read"``: only tools that change nothing. ``"write"``: also your own drafts, briefs and scheduled
            posts. ``"all"`` (default): also tools that reach other people, and the payment links.
        side: ``"brand"`` or ``"creator"``: only that side's tools (shared tools stay).
        only: Only these tools, e.g. ``["search_creators", "get_creator"]``.
        approve: ``approve(tool_name, args) -> bool``, asked before any tool that reaches people. Without it those
            tools are left out, unless ``allow_unapproved=True``.
        allow_unapproved: Include tools that reach people with no approval step. Only for crews a person watches.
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
        allow_unapproved: bool = False,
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
        keep_outbound = approve is not None or allow_unapproved
        self._tools = [
            _tool(op, self.toolset) for op in self.toolset.operations if keep_outbound or not op.reaches_people
        ]

    def get_tools(self) -> List[YapFactoryCrewTool]:
        return list(self._tools)

    @property
    def operations(self) -> Tuple[Operation, ...]:
        return tuple(t.operation for t in self._tools)


def yapfactory_tools(api_key: Optional[str] = None, **options: Any) -> List[YapFactoryCrewTool]:
    """Just the tools: ``tools=yapfactory_tools(access="read")``. Takes the same options as ``YapFactoryCrewToolkit``."""
    return YapFactoryCrewToolkit(api_key, **options).get_tools()
