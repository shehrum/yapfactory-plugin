"""What the LangChain and CrewAI tools share: which operations, which clients, approval, and errors as data."""

from __future__ import annotations

import inspect
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Tuple

from .client import AsyncYapFactory, YapFactory, new_idempotency_key
from .errors import YapFactoryError
from .operations import Operation

#: ``approve(tool_name, args) -> bool``, called before any tool that reaches other people. May be async for async runs.
Approver = Callable[[str, Dict[str, Any]], Any]

NOT_APPROVED = YapFactoryError(
    "not_approved",
    "The person didn't approve this, so it wasn't done. Ask them what they'd like instead.",
)


class Toolset:
    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        client: Optional[YapFactory] = None,
        async_client: Optional[AsyncYapFactory] = None,
        approve: Optional[Approver] = None,
        base_url: Optional[str] = None,
        access: str = "all",
        side: Optional[str] = None,
        only: Optional[Iterable[str]] = None,
        timeout: Optional[float] = 30.0,
        headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        if client is not None and (api_key or base_url or access != "all" or side or only or headers):
            raise ValueError("Pass either client or the client options (api_key, base_url, access, …), not both.")
        self.client = client or YapFactory(
            api_key, base_url=base_url, access=access, side=side, only=only, timeout=timeout, headers=headers
        )
        self._async_client = async_client
        self.approve = approve

    @property
    def operations(self) -> Tuple[Operation, ...]:
        return self.client.operations

    @property
    def async_client(self) -> AsyncYapFactory:
        if self._async_client is None:
            c = self.client
            self._async_client = AsyncYapFactory(
                c._api_key,
                base_url=c.base_url,
                access=c.access,
                side=c.side,
                only=[op.name for op in c.operations],
                timeout=c.timeout,
                headers=c.headers,
            )
        return self._async_client

    def interrupt_on(self) -> Dict[str, bool]:
        """``{tool_name: True}`` for every tool that reaches other people."""
        return {op.name: True for op in self.operations if op.reaches_people}

    def run(self, op: Operation, args: Dict[str, Any], call_id: Optional[str] = None) -> Any:
        if self.approve is not None and op.reaches_people:
            answer = self.approve(op.name, args)
            if inspect.isawaitable(answer):
                raise TypeError("approve returned a coroutine: use the async tool path (ainvoke/arun) for async approval.")
            if not answer:
                return NOT_APPROVED.to_dict()
        try:
            return self.client.call(op.name, idempotency_key=new_idempotency_key(call_id), **args)
        except YapFactoryError as err:
            return err.to_dict()

    async def arun(self, op: Operation, args: Dict[str, Any], call_id: Optional[str] = None) -> Any:
        if self.approve is not None and op.reaches_people:
            answer = self.approve(op.name, args)
            if inspect.isawaitable(answer):
                answer = await answer
            if not answer:
                return NOT_APPROVED.to_dict()
        try:
            return await self.async_client.call(op.name, idempotency_key=new_idempotency_key(call_id), **args)
        except YapFactoryError as err:
            return err.to_dict()
