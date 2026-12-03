"""The API operations as typed objects, and how ``access``, ``side`` and ``only`` pick from them."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Literal, Optional, Tuple

from ._operations import API_VERSION, OPERATIONS_DATA

Tier = Literal["read", "write", "outbound", "money"]
Side = Literal["everyone", "brand", "creator"]
Access = Literal["read", "write", "all"]


@dataclass(frozen=True)
class Operation:
    """One Yap Factory API operation (and one tool)."""

    #: The REST operation id and MCP tool name, e.g. ``search_creators``. Also the LangChain and CrewAI tool name.
    name: str
    #: The camelCase name the JS package uses, e.g. ``searchCreators``.
    tool_name: str
    title: str
    method: str
    path: str
    #: ``read``: changes nothing. ``write``: changes your own things. ``outbound``: other people are told.
    #: ``money``: returns a link to finish on yapfactory.com and charges nothing.
    tier: str
    #: ``everyone``, ``brand`` or ``creator``.
    side: str
    description: str
    #: Where each input goes: ``path``, ``query`` or ``body``.
    fields: Dict[str, str] = field(default_factory=dict)
    array_query: List[str] = field(default_factory=list)
    #: A JSON Schema (object) for the input.
    input_schema: Dict[str, Any] = field(default_factory=dict)

    @property
    def reaches_people(self) -> bool:
        """True for tools that tell other people straight away: ask your user before running these."""
        return self.tier == "outbound"


OPERATIONS: Tuple[Operation, ...] = tuple(Operation(**d) for d in OPERATIONS_DATA)
_BY_NAME: Dict[str, Operation] = {}
for _op in OPERATIONS:
    _BY_NAME[_op.name] = _op
    _BY_NAME[_op.tool_name] = _op

TIER_RANK = {"read": 0, "write": 1, "outbound": 2, "money": 2}
ACCESS_RANK = {"read": 0, "write": 1, "all": 2}

__all__ = ["API_VERSION", "OPERATIONS", "Operation", "find_operation", "select_operations", "snake"]


def snake(name: str) -> str:
    """``creatorIds`` -> ``creator_ids``."""
    return re.sub(r"([A-Z])", lambda m: "_" + m.group(1).lower(), name)


def find_operation(name: str) -> Operation:
    """An operation by its name (``search_creators``) or camelCase tool name (``searchCreators``)."""
    op = _BY_NAME.get(name)
    if op is None:
        raise ValueError(f"Unknown Yap Factory operation: {name}")
    return op


def select_operations(
    access: str = "all", side: Optional[str] = None, only: Optional[Iterable[str]] = None
) -> Tuple[Operation, ...]:
    """The operations a client or toolkit with these options may use, in API order."""
    if access not in ACCESS_RANK:
        raise ValueError(f"access must be 'read', 'write' or 'all', not {access!r}")
    if side not in (None, "brand", "creator"):
        raise ValueError(f"side must be 'brand', 'creator' or None, not {side!r}")
    if isinstance(only, str):
        only = [only]
    wanted = None
    if only is not None:
        unknown = [n for n in only if n not in _BY_NAME]
        if unknown:
            raise ValueError(f"Unknown Yap Factory tool: {', '.join(unknown)}")
        wanted = {_BY_NAME[n].name for n in only}
    top = ACCESS_RANK[access]
    return tuple(
        op
        for op in OPERATIONS
        if TIER_RANK[op.tier] <= top
        and (side is None or op.side == "everyone" or op.side == side)
        and (wanted is None or op.name in wanted)
    )
