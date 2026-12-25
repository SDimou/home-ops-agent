"""A scripted stand-in for a model: tries the whole path with no API key and no cost.

It always runs the same script for the demo home, whatever the question is.
"""

import json
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, ToolMessage

INTERNET = "binary_sensor.internet"


def _calls(*calls: tuple[str, dict]) -> AIMessage:
    return AIMessage(
        "",
        tool_calls=[{"name": n, "args": a, "id": f"{n}-{i}"} for i, (n, a) in enumerate(calls)],
    )


class DemoModel:
    def bind_tools(self, tools: list[Any]) -> "DemoModel":
        return self

    async def ainvoke(self, messages: list[AnyMessage]) -> AIMessage:
        results = {m.name: m.text for m in messages if isinstance(m, ToolMessage)}
        if "search_events" not in results:
            return _calls(("search_events", {}))
        if "get_history" not in results:
            return _calls(("get_history", {"entity_id": INTERNET}), ("dns_stats", {}))
        if results["get_history"].startswith("Error"):
            text = "Η επίδειξη θέλει HOME_OPS_MODE=fake."
            empty = {"facts": [], "hypotheses": []}
            return _calls(("Answer", {"summary": text, **empty}))
        changes = json.loads(results["get_history"].partition("] ")[2])["changes"]
        off = next(c["at"] for c in changes if c["state"] == "off")
        on = next(c["at"] for c in changes if c["state"] == "on" and c["at"] > off)
        answer = {
            "summary": f"Το ίντερνετ έπεσε στις {off[11:16]} και επανήλθε στις {on[11:16]}.",
            "facts": [
                {"text": f"Διακοπή από {off[:19]} έως {on[:19]}.", "evidence": ["E2"]},
                {"text": "Το gateway δεν απαντούσε στη διάρκεια της διακοπής.", "evidence": ["E1"]},
                {"text": "Οι χρόνοι του DNS είναι φυσιολογικοί.", "evidence": ["E3"]},
            ],
            "hypotheses": ["Πιθανή αιτία ο router, π.χ. επανεκκίνηση."],
            "gaps": [{"what": "Το log του router", "why": "outside", "source": "none"}],
        }
        return _calls(("Answer", answer))
