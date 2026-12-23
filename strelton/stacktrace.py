"""Traceback -> protocol stacktrace frames, with source context.

Source lines are included by default (a known sentry-sdk pain point) and read
via linecache so repeated events are cheap.
"""
from __future__ import annotations

import linecache
import os
import traceback
from typing import Any, Dict, List, Optional

from . import scrubbing, utils

_CONTEXT_LINES = 5


def _module_from_frame(frame) -> str:
    return frame.f_globals.get("__name__", utils.get_module_name(frame.f_code.co_filename))


def _source_block(filename: str, lineno: int):
    if not filename or lineno <= 0:
        return None, [], []
    try:
        lines = linecache.getlines(filename)
    except Exception:
        return None, [], []
    if not lines or lineno > len(lines):
        return None, [], []
    context_line = scrubbing.scrub_source_line(lines[lineno - 1].rstrip("\n"))
    start = max(0, lineno - 1 - _CONTEXT_LINES)
    pre = [scrubbing.scrub_source_line(ln.rstrip("\n")) for ln in lines[start: lineno - 1]]
    post = [scrubbing.scrub_source_line(ln.rstrip("\n")) for ln in lines[lineno: lineno + _CONTEXT_LINES]]
    return context_line, pre, post


def frame_to_dict(frame, lineno: Optional[int] = None, project_root: str = "",
                  with_source: bool = True, with_vars: bool = False,
                  scrub=None) -> Dict[str, Any]:
    code = frame.f_code
    filename = code.co_filename
    abs_path = os.path.abspath(filename) if filename and not filename.startswith("<") else filename
    lineno = lineno or frame.f_lineno
    module = _module_from_frame(frame)
    in_app = utils.is_in_app(filename, module, project_root)
    frame_dict: Dict[str, Any] = {
        "filename": filename,
        "abs_path": abs_path,
        "module": module,
        "function": code.co_name,
        "lineno": lineno,
        "colno": 0,
        "in_app": in_app,
    }
    if with_source:
        context_line, pre, post = _source_block(filename, lineno)
        if context_line is not None:
            frame_dict["context_line"] = context_line
            frame_dict["pre_context"] = pre
            frame_dict["post_context"] = post
    if with_vars and in_app:
        variables = {}
        for name, value in list(frame.f_locals.items()):
            if name.startswith("__"):
                continue
            variables[name] = utils.trim_string(utils.safe_repr(value), 256)
        if variables and scrub is not None:
            variables = scrub(variables)
        if variables:
            frame_dict["vars"] = variables
    return frame_dict


def frames_from_traceback(tb, project_root: str = "", with_source: bool = True,
                          with_vars: bool = False, scrub=None) -> List[Dict[str, Any]]:
    frames = []
    while tb is not None:
        frames.append(frame_to_dict(tb.tb_frame, tb.tb_lineno, project_root,
                                    with_source, with_vars, scrub))
        tb = tb.tb_next
    return frames


def _single_exception(exc: BaseException, tb, project_root: str, with_source: bool,
                      with_vars: bool, scrub) -> Dict[str, Any]:
    frames = frames_from_traceback(tb, project_root, with_source, with_vars, scrub)
    value = utils.trim_string(str(exc), 2048)
    if scrub is not None:
        value = scrub(value)
    return {
        "type": type(exc).__name__,
        "value": value,
        "module": type(exc).__module__,
        "stacktrace": {"frames": frames},
        "mechanism": {"type": "generic", "handled": True},
    }


def exception_values(exc: BaseException, project_root: str = "", with_source: bool = True,
                     with_vars: bool = False, scrub=None) -> List[Dict[str, Any]]:
    """Build the exception.values chain: current exception first is NOT how the
    protocol wants it -- the protocol expects oldest cause first, current last.
    """
    values: List[Dict[str, Any]] = []
    seen = set()
    # walk causes: collect from outermost cause inward
    chain: List[BaseException] = []
    cur: Optional[BaseException] = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        chain.append(cur)
        cur = cur.__cause__ or (None if cur.__suppress_context__ else cur.__context__)
    # chain[0] == exc, its cause is chain[1]; protocol order = reversed
    for item in reversed(chain):
        tb = item.__traceback__
        values.append(_single_exception(item, tb, project_root, with_source, with_vars, scrub))
    # mark the last (the actual raised one) as handled=True default; caller overrides
    if not values:
        values.append(_single_exception(exc, exc.__traceback__, project_root,
                                        with_source, with_vars, scrub))
    return values


def stack_from_frame(frame, project_root: str = "", with_source: bool = True,
                     with_vars: bool = False, scrub=None) -> Dict[str, Any]:
    frames = []
    for finfo in traceback.walk_stack(frame):
        f, lineno = finfo
        frames.append(frame_to_dict(f, lineno, project_root, with_source, with_vars, scrub))
    return {"frames": frames}
