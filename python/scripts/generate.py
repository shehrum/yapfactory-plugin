"""Builds src/yapfactory/_operations.py from the Yap Factory OpenAPI document, so the client and tools always match
the REST API. Standard library only.

    python scripts/generate.py                  # reads https://yapfactory.com/api/v1/openapi.json
    python scripts/generate.py ./openapi.json   # or a local copy
"""

from __future__ import annotations

import json
import pprint
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

SOURCE = sys.argv[1] if len(sys.argv) > 1 else "https://yapfactory.com/api/v1/openapi.json"
OUT = Path(__file__).resolve().parent.parent / "src" / "yapfactory" / "_operations.py"

if SOURCE.startswith("http"):
    req = urllib.request.Request(SOURCE, headers={"User-Agent": "yapfactory-python-generate"})
    with urllib.request.urlopen(req, timeout=30) as res:
        doc = json.loads(res.read().decode("utf-8"))
else:
    doc = json.loads(Path(SOURCE).read_text(encoding="utf-8"))


def camel(s: str) -> str:
    return re.sub(r"_([a-z])", lambda m: m.group(1).upper(), s)


def deref(node: Any) -> Any:
    while isinstance(node, dict) and isinstance(node.get("$ref"), str):
        target: Any = doc
        for part in node["$ref"].lstrip("#/").split("/"):
            target = target[part]
        node = target
    return node


def clean(schema: Any) -> Any:
    """Inline $refs and drop what costs tokens without helping a model: UUID regexes (format: uuid says it) and examples."""
    if isinstance(schema, list):
        return [clean(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for k, v in deref(schema).items():
        if k == "pattern" and isinstance(v, str) and "[0-9a-fA-F]{8}" in v:
            continue
        if k in ("example", "examples"):
            continue
        out[k] = clean(v)
    return out


TIER_NOTE = {
    "read": "",
    "write": "",
    "outbound": " Other people are told when this runs (an email, a notification or a public post).",
    "money": "",
}
SIDES = {"account": "everyone", "everyone": "everyone", "brand": "brand", "creator": "creator"}

operations = []
for path, methods in doc["paths"].items():
    for method, op in methods.items():
        if not isinstance(op, dict) or not op.get("operationId"):
            continue
        name = op["operationId"]
        text = op.get("description") or ""
        # The tier is in the x-yap-tier extension and in the description ("Tier `outbound`"); they must agree.
        described = re.search(r"Tier `(\w+)`", text)
        tier = op.get("x-yap-tier") or (described.group(1) if described else None)
        if tier not in TIER_NOTE:
            raise SystemExit(f"No tier in {name}")
        if described and described.group(1) != tier:
            raise SystemExit(f"{name}: x-yap-tier {tier} but the description says {described.group(1)}")
        side_raw = op.get("x-yap-side")
        if not side_raw:
            for_who = re.search(r"For: ([^.]+)\.", text)
            who = for_who.group(1) if for_who else "Everyone"
            side_raw = "brand" if who == "Brands" else "creator" if who == "Creators" else "everyone"
        side = SIDES.get(side_raw)
        if not side:
            raise SystemExit(f"{name}: unknown side {side_raw}")
        lead = re.split(r"\n\nTier `", text)[0].strip()

        properties: dict = {}
        required: list = []
        fields: dict = {}
        array_query: list = []
        for raw in op.get("parameters") or []:
            p = deref(raw)
            if p["in"] == "header":
                continue
            prop = clean(p.get("schema") or {})
            if p.get("description"):
                prop["description"] = p["description"]
            properties[p["name"]] = prop
            fields[p["name"]] = p["in"]
            if p.get("required"):
                required.append(p["name"])
            if p["in"] == "query" and (p.get("schema") or {}).get("type") == "array":
                array_query.append(p["name"])
        body = deref(((op.get("requestBody") or {}).get("content") or {}).get("application/json", {}).get("schema"))
        if body:
            b = clean(body)
            for k, v in (b.get("properties") or {}).items():
                if k in fields:
                    raise SystemExit(f"{name}: {k} is both a parameter and a body field")
                properties[k] = v
                fields[k] = "body"
            required.extend(b.get("required") or [])

        input_schema: dict = {"type": "object", "properties": properties}
        if required:
            input_schema["required"] = required
        input_schema["additionalProperties"] = False
        operations.append(
            {
                "name": name,
                "tool_name": camel(name),
                "title": op.get("summary") or name,
                "method": method.upper(),
                "path": path,
                "tier": tier,
                "side": side,
                "description": lead + TIER_NOTE[tier],
                "fields": fields,
                "array_query": array_query,
                "input_schema": input_schema,
            }
        )

header = f'''# Generated by scripts/generate.py from the Yap Factory OpenAPI document (API {doc["info"]["version"]}). Don't edit by hand.
"""Every Yap Factory API operation, as data: method, path, tier, side, and a JSON Schema for its input."""

from typing import Any, Dict, List

API_VERSION = {doc["info"]["version"]!r}

OPERATIONS_DATA: List[Dict[str, Any]] = '''
OUT.write_text(header + pprint.pformat(operations, indent=1, width=120, sort_dicts=False) + "\n", encoding="utf-8")
print(f"Wrote {len(operations)} operations to {OUT.relative_to(Path.cwd()) if OUT.is_relative_to(Path.cwd()) else OUT}.")
