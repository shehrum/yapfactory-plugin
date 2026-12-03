"""The Yap Factory API clients: ``YapFactory`` (sync) and ``AsyncYapFactory``, both on httpx."""

from __future__ import annotations

import json
import os
import uuid
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple
from urllib.parse import quote

import httpx

from ._version import __version__
from .errors import MissingApiKeyError, YapFactoryError
from .operations import Operation, find_operation, select_operations

DEFAULT_BASE_URL = "https://yapfactory.com/api/v1"
DEFAULT_TIMEOUT = 30.0
USER_AGENT = f"yapfactory-python/{__version__}"


def new_idempotency_key(seed: Optional[str] = None) -> str:
    """``py-<seed>`` when a stable seed (a tool call id) is known, so a retried step never runs twice; else random."""
    if seed and len(seed) >= 2:
        return f"py-{seed}"[:200]
    return f"py-{uuid.uuid4()}"


def _query_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class _Base:
    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        access: str = "all",
        side: Optional[str] = None,
        only: Optional[Iterable[str]] = None,
        timeout: Optional[float] = DEFAULT_TIMEOUT,
        headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        self._api_key = api_key
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.access = access
        self.side = side
        self.timeout = timeout
        self.headers: Dict[str, str] = dict(headers or {})
        self._operations = select_operations(access, side, only)
        self._allowed = {op.name for op in self._operations}

    @property
    def operations(self) -> Tuple[Operation, ...]:
        """The operations this client may call, given ``access``, ``side`` and ``only``."""
        return self._operations

    @property
    def api_key(self) -> str:
        key = self._api_key or os.environ.get("YAPFACTORY_API_KEY")
        if not key:
            raise MissingApiKeyError()
        return key

    def operation(self, name: str) -> Operation:
        """An operation this client may call, by ``search_creators`` or ``searchCreators``."""
        op = find_operation(name)
        if op.name not in self._allowed:
            raise ValueError(
                f"{op.name} isn't available on this client (access={self.access!r}, side={self.side!r}). "
                f"It is a {op.tier} operation for {op.side}."
            )
        return op

    def _request(
        self, op: Operation, args: Mapping[str, Any], idempotency_key: Optional[str]
    ) -> Dict[str, Any]:
        path = op.path
        params: List[Tuple[str, str]] = []
        body: Dict[str, Any] = {}
        for key, value in args.items():
            if value is None:
                continue
            where = op.fields.get(key)
            if where is None:
                # Accept snake_case too: campaign_id -> campaignId.
                camel = key.split("_")[0] + "".join(p[:1].upper() + p[1:] for p in key.split("_")[1:])
                where = op.fields.get(camel)
                if where is None:
                    known = ", ".join(op.fields) or "none"
                    raise TypeError(f"{op.name} got an unknown argument {key!r} (it takes: {known})")
                key = camel
            if where == "path":
                path = path.replace("{" + key + "}", quote(str(value), safe=""))
            elif where == "query":
                if isinstance(value, (list, tuple)):
                    params.extend((key, _query_value(v)) for v in value)
                else:
                    params.append((key, _query_value(value)))
            else:
                body[key] = value
        if "{" in path:
            missing = [f for f, w in op.fields.items() if w == "path" and "{" + f + "}" in path]
            raise TypeError(f"{op.name} needs {', '.join(missing)}")
        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {self.api_key}",
            **self.headers,
        }
        request: Dict[str, Any] = {
            "method": op.method,
            "url": f"{self.base_url}{path}",
            "params": params,
            "headers": headers,
        }
        if op.method != "GET":
            headers["Content-Type"] = "application/json"
            headers["Idempotency-Key"] = idempotency_key or new_idempotency_key()
            request["content"] = json.dumps(body, separators=(",", ":"))
        return request

    @staticmethod
    def _result(res: httpx.Response) -> Any:
        try:
            data = res.json() if res.content else None
        except ValueError:
            data = None
        if res.is_success:
            return data
        e = data.get("error") if isinstance(data, dict) and isinstance(data.get("error"), dict) else {}
        retry_after: Optional[float] = None
        header = res.headers.get("Retry-After")
        if header:
            try:
                retry_after = float(header)
                if retry_after.is_integer():
                    retry_after = int(retry_after)
            except ValueError:
                retry_after = None
        raise YapFactoryError(
            code=e.get("code") if isinstance(e.get("code"), str) else "http_error",
            message=e.get("message") if isinstance(e.get("message"), str) else f"Yap Factory returned HTTP {res.status_code}.",
            status=res.status_code,
            request_id=e.get("requestId") if isinstance(e.get("requestId"), str) else res.headers.get("Request-Id"),
            retry_after_seconds=retry_after,
            meta=e.get("meta"),
        )

    @staticmethod
    def _transport_error(err: httpx.HTTPError) -> YapFactoryError:
        if isinstance(err, httpx.TimeoutException):
            return YapFactoryError("timeout", "Yap Factory didn't answer in time. Try again in a moment.")
        return YapFactoryError("network_error", f"Couldn't reach Yap Factory ({type(err).__name__}).")


class YapFactory(_Base):
    """A Yap Factory API client.

    ::

        from yapfactory import YapFactory

        yf = YapFactory()  # reads YAPFACTORY_API_KEY
        campaigns = yf.call("list_campaigns")
        yf.call("invite_creators", campaign_id="…", creator_ids=["…"])

    Args:
        api_key: An API key (``yf_live_…``) or OAuth access token. Defaults to ``YAPFACTORY_API_KEY``.
        base_url: Defaults to ``https://yapfactory.com/api/v1``.
        access: ``"read"``: only operations that change nothing. ``"write"``: also your own drafts, briefs and
            scheduled posts. ``"all"`` (default): also operations that reach other people, and the payment links.
        side: ``"brand"`` or ``"creator"``: only that side's operations (shared ones stay).
        only: Only these operations, e.g. ``["search_creators", "get_creator"]``.
        timeout: Seconds per request.
        headers: Extra headers sent with every request.
        http_client: Your own ``httpx.Client`` (proxies, transports, tests). You close it.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        access: str = "all",
        side: Optional[str] = None,
        only: Optional[Iterable[str]] = None,
        timeout: Optional[float] = DEFAULT_TIMEOUT,
        headers: Optional[Mapping[str, str]] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        super().__init__(api_key, base_url=base_url, access=access, side=side, only=only, timeout=timeout, headers=headers)
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(timeout=timeout)

    def call(self, operation: str, /, *, idempotency_key: Optional[str] = None, **args: Any) -> Any:
        """Calls one operation and returns its JSON: ``{"data": …}``; lists also carry ``nextCursor`` and ``hasMore``.

        Arguments use the API's names (``campaignId``) or snake_case (``campaign_id``). Raises ``YapFactoryError``
        when the API refuses the call. Calls that change something send ``idempotency_key`` (random if not given).
        """
        op = self.operation(operation)
        request = self._request(op, args, idempotency_key)
        try:
            res = self._client.request(**request)
        except httpx.HTTPError as err:
            raise self._transport_error(err) from err
        return self._result(res)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "YapFactory":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class AsyncYapFactory(_Base):
    """The async client: the same options as ``YapFactory``, and ``await yf.call(...)``."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        access: str = "all",
        side: Optional[str] = None,
        only: Optional[Iterable[str]] = None,
        timeout: Optional[float] = DEFAULT_TIMEOUT,
        headers: Optional[Mapping[str, str]] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        super().__init__(api_key, base_url=base_url, access=access, side=side, only=only, timeout=timeout, headers=headers)
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(timeout=timeout)

    async def call(self, operation: str, /, *, idempotency_key: Optional[str] = None, **args: Any) -> Any:
        """See ``YapFactory.call``."""
        op = self.operation(operation)
        request = self._request(op, args, idempotency_key)
        try:
            res = await self._client.request(**request)
        except httpx.HTTPError as err:
            raise self._transport_error(err) from err
        return self._result(res)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "AsyncYapFactory":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
