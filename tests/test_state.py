import json
import time

from backend.state import (
    AlertStateManager,
    read_runtime_health,
    record_notification_health,
    record_price_query_health,
    update_runtime_health,
)


def test_backoff_exponential_and_success_reset(tmp_path):
    state = AlertStateManager(state_path=str(tmp_path / "runtime_state.json"))

    assert state.get_task_backoff("task-1") == (0, 0)

    state.mark_task_failure("task-1")
    fail_count, next_ok_ts = state.get_task_backoff("task-1")
    assert fail_count == 1
    assert next_ok_ts > time.time()  # 5 分钟后可重试

    state.mark_task_failure("task-1")
    fail_count, next_ok_ts = state.get_task_backoff("task-1")
    assert fail_count == 2
    assert next_ok_ts > time.time() + 9 * 60  # 10 分钟档

    state.mark_task_success("task-1")
    assert state.get_task_backoff("task-1") == (0, 0)


def test_backoff_caps_at_one_hour():
    delay = AlertStateManager._backoff_delay_seconds(6)  # 5*2^5=160min -> 封顶 60
    assert delay == 3600


def test_runtime_health_is_shared_without_secrets(tmp_path):
    path = str(tmp_path / "runtime_state.json")
    update_runtime_health(path, "daemon", {"state": "sleeping", "at": "2026-10-10T10:00:00"})
    record_price_query_health(path, "plus", "ok", "manual")
    record_notification_health(path, "wechat", True, "manual")

    health = read_runtime_health(path)
    assert health["daemon"]["state"] == "sleeping"
    assert health["price_query"]["plus"]["status"] == "ok"
    assert health["notifications"]["wechat"]["status"] == "ok"
    assert "token" not in json.dumps(health, ensure_ascii=False).lower()
