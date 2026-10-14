"""daemon 查价节流的最小行为测试。"""

import daemon


def test_wait_for_price_slot_enforces_configured_interval(monkeypatch):
    now = [100.0]
    sleeps = []
    logs = []

    monkeypatch.setattr(daemon.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(daemon.time, "sleep", lambda seconds: sleeps.append(seconds))
    monkeypatch.setattr(daemon, "append_log", logs.append)
    monkeypatch.setattr(daemon, "_last_price_request_ts", 0.0)

    daemon._wait_for_price_slot(30)
    assert sleeps == []

    now[0] = 110.0
    daemon._wait_for_price_slot(30)
    assert sleeps == [20.0]
