"""JSON Schema (as the OpenAPI spec writes it) to pydantic models, for frameworks that want an ``args_schema``.

Optional inputs default to ``None`` and are left out of the request, so the API applies its own defaults; the
API's default still shows in the model's JSON schema, which is what the LLM reads.
"""

from __future__ import annotations

import keyword
from typing import Annotated, Any, Dict, List, Literal, Optional, Tuple, Type, Union

from pydantic import BaseModel, ConfigDict, Field, create_model

_CONSTRAINTS = {
    "minimum": "ge",
    "maximum": "le",
    "exclusiveMinimum": "gt",
    "exclusiveMaximum": "lt",
    "minLength": "min_length",
    "maxLength": "max_length",
    "minItems": "min_length",
    "maxItems": "max_length",
}
_EXTRA_KEYS = ("format",)


def _pascal(s: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in s.replace("-", "_").split("_") if p)


def _python_name(name: str) -> str:
    if keyword.iskeyword(name) or name.startswith("_") or hasattr(BaseModel, name) or name.startswith("model_"):
        return f"{name.lstrip('_')}_"
    return name


def _field_kwargs(schema: Dict[str, Any], *, with_description: bool = True) -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {}
    for key, arg in _CONSTRAINTS.items():
        if key in schema and isinstance(schema[key], (int, float)) and not isinstance(schema[key], bool):
            # Numbers over 2**53 are JavaScript's "safe integer" ceilings: no use as a limit here.
            if abs(schema[key]) < 2**53 - 1:
                kwargs[arg] = schema[key]
    extra = {k: schema[k] for k in _EXTRA_KEYS if k in schema}
    if extra:
        kwargs["json_schema_extra"] = extra
    if with_description and schema.get("description"):
        kwargs["description"] = schema["description"]
    return kwargs


def _annotation(schema: Dict[str, Any], name: str) -> Any:
    """The Python type for one schema node, constraints attached with Annotated."""
    if "enum" in schema:
        return Literal[tuple(schema["enum"])]  # type: ignore[misc]
    if "const" in schema:
        return Literal[schema["const"]]  # type: ignore[misc]
    options = schema.get("anyOf") or schema.get("oneOf")
    if options:
        if all("const" in o for o in options):
            return Literal[tuple(o["const"] for o in options)]  # type: ignore[misc]
        members = tuple(_annotation(o, f"{name}{i + 1}") for i, o in enumerate(options))
        return Union[members] if len(members) > 1 else members[0]  # type: ignore[return-value]

    kind = schema.get("type")
    base: Any
    if kind == "string":
        base = str
    elif kind == "integer":
        base = int
    elif kind == "number":
        base = float
    elif kind == "boolean":
        base = bool
    elif kind == "array":
        base = List[_annotation(schema.get("items") or {}, f"{name}Item")]  # type: ignore[misc]
    elif kind == "object" or "properties" in schema:
        if schema.get("properties"):
            return model_from_schema(name, schema)
        base = Dict[str, Any]
    else:
        return Any
    kwargs = _field_kwargs(schema, with_description=False)
    return Annotated[base, Field(**kwargs)] if kwargs else base


def model_from_schema(name: str, schema: Dict[str, Any]) -> Type[BaseModel]:
    """A pydantic model for an object schema. Field names that can't be Python names (``from``) get an alias."""
    required = set(schema.get("required") or [])
    fields: Dict[str, Tuple[Any, Any]] = {}
    for prop, sub in (schema.get("properties") or {}).items():
        annotation = _annotation(sub, f"{name}{_pascal(prop)}")
        kwargs: Dict[str, Any] = {}
        if sub.get("description"):
            kwargs["description"] = sub["description"]
        py = _python_name(prop)
        if py != prop:
            kwargs["alias"] = prop
        if prop in required:
            fields[py] = (annotation, Field(..., **kwargs))
        else:
            if "default" in sub:
                kwargs["json_schema_extra"] = {"default": sub["default"]}
            fields[py] = (Optional[annotation], Field(None, **kwargs))
    extra = "forbid" if schema.get("additionalProperties") is False else "ignore"
    config = ConfigDict(extra=extra, populate_by_name=True)
    model = create_model(name, __config__=config, **fields)  # type: ignore[call-overload]
    if schema.get("description"):
        model.__doc__ = schema["description"]
    return model


def to_api_args(model: Type[BaseModel], values: Dict[str, Any]) -> Dict[str, Any]:
    """Tool arguments (Python names, nested models or dicts) to the API's JSON, without unset or null fields."""
    return model.model_validate(values).model_dump(by_alias=True, exclude_none=True, mode="json")
