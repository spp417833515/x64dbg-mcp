from agent.logic.events import to_hook_event


def test_to_hook_event_with_data():
    ev = to_hook_event(
        {"api": "send", "tid": 7, "args": ["0x1", "0x2"]}, "s1", 123.0, data=b"GET /"
    )
    d = ev.to_dict()
    assert d["api"] == "send" and d["tid"] == 7 and d["session_id"] == "s1"
    assert d["data_len"] == 5 and "GET" in d["data_preview"]


def test_to_hook_event_status_only():
    ev = to_hook_event({"status": "hooked", "api": "send"}, "s1", 1.0)
    assert ev.note == "hooked" and ev.data_len == 0 and ev.data_preview is None


def test_to_hook_event_error_note():
    ev = to_hook_event({"error": "export_not_found", "api": "nope"}, "s1", 1.0)
    assert ev.note == "export_not_found"
