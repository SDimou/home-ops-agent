"""Bridge from the MCP server's tools to the model."""

import json
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from mcp.client import Client

MAX_RESULT_CHARS = 20_000
_ISO = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)")


def to_local(value: Any, zone: ZoneInfo) -> Any:
    """Turn every UTC timestamp into local time in code, so the model never has to do it."""
    if isinstance(value, dict):
        return {k: to_local(v, zone) for k, v in value.items()}
    if isinstance(value, list):
        return [to_local(v, zone) for v in value]
    if isinstance(value, str) and _ISO.fullmatch(value):
        return datetime.fromisoformat(value).astimezone(zone).strftime("%Y-%m-%d %H:%M:%S %a")
    return value


class Toolbox:
    def __init__(self, client: Client, zone: ZoneInfo, schemas: list[dict]) -> None:
        self._client = client
        self._zone = zone
        self.schemas = schemas
        self._names = {s["function"]["name"] for s in schemas}

    @classmethod
    async def load(cls, client: Client, zone: ZoneInfo) -> "Toolbox":
        """Offer only tools the server marks read-only, whatever else it may gain later."""
        tools = (await client.list_tools()).tools
        schemas = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or t.name,
                    "parameters": t.input_schema,
                },
            }
            for t in tools
            if t.annotations and t.annotations.read_only_hint
        ]
        return cls(client, zone, schemas)

    async def call(self, name: str, arguments: dict) -> tuple[bool, str]:
        if name not in self._names:
            return False, f"There is no tool named {name}"
        result = await self._client.call_tool(name, arguments)
        if result.is_error:
            return False, " ".join(getattr(c, "text", "") for c in result.content)
        text = json.dumps(to_local(result.structured_content, self._zone), ensure_ascii=False)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " …[cut: ask for fewer rows]"
        return True, text
