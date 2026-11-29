"""Extract a JSON object from model output.

Models often wrap JSON in ```json fences or add a sentence around it. This
function handles those cases but refuses anything that is not a JSON *object*.
Error messages never include the model's text (it may contain email content).
"""
import json
import re

from src.exceptions import LLMResponseError

_FENCE = re.compile(r"^```[a-zA-Z0-9_-]*\s*\n?(.*?)\n?```\s*$", re.DOTALL)


def parse_json_object(text: str) -> dict:
    cleaned = (text or "").strip().lstrip("﻿")
    if not cleaned:
        raise LLMResponseError("The model returned an empty response")

    fence = _FENCE.match(cleaned)
    if fence:
        cleaned = fence.group(1).strip()

    decoder = json.JSONDecoder()
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        value = None
        for match in re.finditer(r"\{", cleaned):       # first parseable {...} block
            try:
                value, _ = decoder.raw_decode(cleaned[match.start():])
                break
            except json.JSONDecodeError:
                continue
        if value is None:
            raise LLMResponseError("The model's reply was not valid JSON") from None

    if not isinstance(value, dict):
        raise LLMResponseError("The model's JSON reply must be an object, not a list or value")
    return value
