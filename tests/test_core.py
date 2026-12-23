import json

import strelton
from strelton import MemoryTransport, scrubbing


def _fresh(**opts):
    t = MemoryTransport()
    opts.setdefault("environment", "test")
    client = strelton.init(transport=t, **opts)
    return client, t


def _boom(depth=0):
    if depth:
        return _boom(depth - 1)
    secret = "ghp_AAAABBBBCCCCDDDDEEEEFFFFGGGGHHHH1234"
    raise ValueError("cannot parse id %d for user %r password=%s" % (9182, "bob", "hunter" + "2"))


def _raises():
    try:
        _boom(2)
    except Exception as exc:
        return exc


def test_real_function_names_never_filtered():
    client, t = _fresh()
    exc = _raises()
    client.capture_exception(exc, handled=False)
    frames = t.events[0]["exception"]["values"][-1]["stacktrace"]["frames"]
    funcs = [f["function"] for f in frames]
    assert "_boom" in funcs and "_raises" in funcs
    assert all("[Filtered]" not in f["function"] for f in frames)


def test_source_lines_present_by_default():
    client, t = _fresh()
    exc = _raises()
    client.capture_exception(exc, handled=False)
    frames = t.events[0]["exception"]["values"][-1]["stacktrace"]["frames"]
    in_app = [f for f in frames if f["in_app"]]
    assert in_app, "expected in-app frames"
    boom = [f for f in in_app if f["function"] == "_boom"][-1]
    assert "context_line" in boom and "raise ValueError" in boom["context_line"]
    assert boom["pre_context"] is not None and boom["post_context"] is not None


def test_handled_flag_false_for_escaped():
    client, t = _fresh()
    exc = _raises()
    client.capture_exception(exc, handled=False)
    assert t.events[0]["exception"]["values"][-1]["mechanism"]["handled"] is False


def test_chained_exception_order_and_handled():
    client, t = _fresh()
    try:
        try:
            raise KeyError("root cause")
        except KeyError as root:
            raise RuntimeError("wrapped") from root
    except RuntimeError as exc:
        client.capture_exception(exc, handled=False)
    values = t.events[0]["exception"]["values"]
    assert [v["type"] for v in values] == ["KeyError", "RuntimeError"]
    assert values[0]["mechanism"]["handled"] is True      # cause is handled
    assert values[1]["mechanism"]["handled"] is False     # escaped


def test_secret_scrubbing_everywhere():
    client, t = _fresh()
    exc = _raises()
    strelton.set_user({"id": 1, "password": "hunter2"})
    strelton.set_tag("auth_token", "tok_live_123")
    client.capture_exception(
        exc, handled=False,
        extra={"api_key": "sk_live_ABCDEFGHIJKLMNOPQRST", "note": "password=hunter2"},
        request={"method": "POST", "headers": {"Authorization": "Bearer abc.def.ghi"}},
    )
    blob = json.dumps(t.events[0])
    for leak in ["ghp_AAA", "sk_live", "hunter2", "tok_live_123", "abc.def.ghi"]:
        assert leak not in blob, f"leaked {leak}"
    # structure preserved, secrets masked not removed
    assert t.events[0]["user"]["id"] == 1
    assert t.events[0]["user"]["password"] == scrubbing.MASK
    assert t.events[0]["request"]["headers"]["Authorization"] == scrubbing.MASK


def test_scrub_kv_pattern():
    assert "hunter2" not in scrubbing.scrub_text("login password=hunter2 ok")
    assert "s3cr3t" not in scrubbing.scrub_text("token: s3cr3t;")
    assert "AKIA" not in scrubbing.scrub_text("key AKIAABCDEFGHIJKLMNOP done")


def test_request_headers_deduplicated():
    from strelton.integrations import _request
    pairs = [("X-A", "1"), ("x-a", "2"), ("Host", "example.com"), ("X-B", "3")]
    headers = _request._headers(pairs)
    lower = [k.lower() for k in headers]
    assert len(lower) == len(set(lower))
    assert "host" not in lower
    assert headers["X-A"] == "1"


def test_grouping_stable_across_volatile_values():
    from strelton import grouping
    f1 = grouping.compute_fingerprint("ValueError", "bad id 1", [{"in_app": True, "module": "m", "function": "f"}])
    f2 = grouping.compute_fingerprint("ValueError", "bad id 99999", [{"in_app": True, "module": "m", "function": "f"}])
    assert f1 == f2
    f3 = grouping.compute_fingerprint("KeyError", "bad id 1", [{"in_app": True, "module": "m", "function": "f"}])
    assert f1 != f3


def test_capture_message():
    client, t = _fresh()
    client.capture_message("something notable happened", level="warning")
    ev = t.events[0]
    assert ev["message"]["formatted"] == "something notable happened"
    assert ev["level"] == "warning"
    assert ev["fingerprint"][1] == "message"


def test_push_scope_isolation():
    client, t = _fresh()
    strelton.set_tag("outer", "1")
    with strelton.push_scope():
        strelton.set_tag("inner", "2")
        client.capture_message("inside")
    client.capture_message("outside")
    assert "inner" in json.dumps(t.events[0]["tags"])
    assert "inner" not in json.dumps(t.events[1].get("tags", {}))


def test_before_send_can_drop():
    t = MemoryTransport()
    client = strelton.init(transport=t, before_send=lambda e: None)
    client.capture_message("dropped")
    assert t.events == []
