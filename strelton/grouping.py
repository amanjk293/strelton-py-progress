"""Deterministic event grouping (fingerprints).

A good fingerprint is stable across occurrences but separates distinct bugs.
We combine the exception type, the top in-app frame, and a normalized message.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

_HEX = re.compile(r"0x[0-9a-fA-F]+")
_UUID = re.compile(r"\b[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}\b")
_NUM = re.compile(r"\d+")
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
_WS = re.compile(r"\s+")


def normalize_message(message: str, max_len: int = 120) -> str:
    if not message:
        return ""
    text = _HEX.sub("<addr>", message)
    text = _UUID.sub("<uuid>", text)
    text = _QUOTED.sub("<str>", text)
    text = _NUM.sub("<n>", text)
    text = _WS.sub(" ", text).strip()
    return text[:max_len]


def _top_in_app_frame(frames: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for frame in reversed(frames or []):
        if frame.get("in_app"):
            return frame
    if frames:
        return frames[-1]
    return None


def compute_fingerprint(exc_type: str, message: str, frames: List[Dict[str, Any]]) -> List[str]:
    top = _top_in_app_frame(frames)
    location = ""
    if top:
        location = "%s.%s" % (top.get("module") or "?", top.get("function") or "?")
    return [
        "strelton",
        exc_type or "Exception",
        location or "<unknown>",
        normalize_message(message),
    ]


def message_fingerprint(message: str) -> List[str]:
    return ["strelton", "message", normalize_message(message)]
