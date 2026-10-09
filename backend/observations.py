"""查询观测覆盖层：查价成功后记录实时航班事实，查询时优先于底表静态字段。

设计（2026-09-03）：
- 底表 flights_normalized.json 来自 GitHub 二手数据（sxfroute CSV + HNA666 HTML），
  时刻可能过期/误抓（如 Y87531 CSV 08:50 vs 官方 07:40）。海航实时查价接口
  返回的 flightSegments 才是权威事实（起降时刻/航站楼/经停）。
- 每次 /api/flights/prices 查价成功后，把 fares 的实时字段写入本文件；
  sediment.query 返回记录时，若能匹配到观测键则用观测覆盖 dep_time/arr_time，
  并在 origin/dest 附 terminal 字段。
- 价格/班期/可飞日期绝不回写（每日变化且查询响应不含）；只覆盖结构化事实。
- 与 sediment 重建解耦：build_normalized.py 不动本文件，观测独立累积；
  如需固化进正式底表，可运行 scripts/sedimentation/apply_observations.py。
"""

from __future__ import annotations

import json
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

OBS_PATH = Path(__file__).resolve().parents[1] / "data" / "sediment" / "observations.json"

_lock = threading.Lock()
_cache: Optional[Dict[str, Any]] = None


def obs_key(flight_no: str, origin_city: str, dest_city: str) -> str:
    return f"{flight_no}|{origin_city}|{dest_city}"


def load(force: bool = False) -> Dict[str, Any]:
    with _lock:
        return _load_locked(force)


def _load_locked(force: bool = False) -> Dict[str, Any]:
    global _cache
    if _cache is None or force:
        try:
            payload = json.loads(OBS_PATH.read_text(encoding="utf-8"))
            _cache = {
                "observations": payload.get("observations") or {},
                "updated_at": payload.get("updated_at", ""),
            }
        except (OSError, ValueError):
            _cache = {"observations": {}, "updated_at": ""}
    return _cache


def _save_locked(data: Dict[str, Any]) -> None:
    OBS_PATH.parent.mkdir(parents=True, exist_ok=True)
    OBS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def record(
    flight_no: str,
    origin_city: str,
    dest_city: str,
    dep_time: str = "",
    arr_time: str = "",
    dep_terminal: str = "",
    arr_terminal: str = "",
    stop: Optional[Dict[str, Any]] = None,
    observed_at: str = "",
    price: Optional[int] = None,
    fare_type: str = "normal",
    tiers: Optional[List[str]] = None,
    cabins: Optional[List[Dict[str, Any]]] = None,
    seats: Optional[int] = None,
    tax: Optional[int] = None,
) -> bool:
    """写入一条观测。同键同日只更新一次；返回是否真正写入。

    价格/档位/舱位/余票等实时信息会组装为 ``price_snapshot`` 一并落库：
    - 带 ``queried_at`` 时效值（本次查询发生时刻），后续查询有内容即覆盖更新；
    - 目的是在风控/停实时查价后仍有历史价格参考；**不影响**时刻/航站楼/经停覆盖逻辑，
      ``apply_to_record`` 也只消费时刻类字段，价格/税费绝不回写正式底表；
    - ``price=None`` 表示本次响应未提供价格，保留旧快照不清空；
    - ``tax``（机建+燃油等税费）随快照记录，供前端「税费」列展示；无新值保留旧值。
    """
    if not flight_no or not origin_city or not dest_city:
        return False
    key = obs_key(flight_no, origin_city, dest_city)
    today = observed_at or date.today().isoformat()
    snapshot = None
    if price is not None:
        snapshot = {
            "price": int(price),
            "fare_type": fare_type,
            "queried_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        if tiers:
            snapshot["tiers"] = list(tiers)
        if cabins:
            snapshot["cabins"] = list(cabins)
        if seats is not None:
            snapshot["seats"] = int(seats)
        if tax is not None:
            snapshot["tax"] = int(tax)
    changed = False
    with _lock:
        data = _load_locked(force=True)
        obs = data["observations"]
        cur = obs.get(key)
        # 同日已观测过且字段未变化时不重复写
        if cur and cur.get("observed_at") == today:
            same = (
                cur.get("dep_time") == dep_time
                and cur.get("arr_time") == arr_time
                and cur.get("dep_terminal") == dep_terminal
                and cur.get("arr_terminal") == arr_terminal
                and cur.get("stop") == stop
                and cur.get("price_snapshot") == snapshot
            )
            if same:
                return False
        entry = {
            "flight_no": flight_no,
            "origin": origin_city,
            "dest": dest_city,
            "dep_time": dep_time,
            "arr_time": arr_time,
            "dep_terminal": dep_terminal,
            "arr_terminal": arr_terminal,
            "stop": stop,
            "observed_at": today,
            "source": "price_api",
        }
        # 本次无价格时保留旧快照（如遇解析缺字段，不丢历史价格）；都没有则不写该字段
        if snapshot is not None:
            entry["price_snapshot"] = snapshot
        elif cur and cur.get("price_snapshot"):
            entry["price_snapshot"] = cur["price_snapshot"]
        obs[key] = entry
        data["updated_at"] = f"{today} {date.today().strftime('%H:%M:%S')}"
        _save_locked(data)
        changed = True
    return changed


def record_fares(fares: List[Dict[str, Any]], origin_city: str, dest_city: str, observed_at: str = "") -> int:
    """批量记录一次查价响应中的实时事实（按航班号去重，只取首条 times/stop/价格等）。"""
    written = 0
    seen: set[str] = set()
    for fare in fares:
        flight_no = str(fare.get("flight") or "").strip()
        if not flight_no or flight_no in seen:
            continue
        seen.add(flight_no)
        times = fare.get("times") or {}
        stop = fare.get("stop")
        if record(
            flight_no,
            origin_city,
            dest_city,
            dep_time=str(times.get("dep") or "").strip(),
            arr_time=str(times.get("arr") or "").strip(),
            dep_terminal=str(times.get("dep_terminal") or "").strip(),
            arr_terminal=str(times.get("arr_terminal") or "").strip(),
            stop=stop if isinstance(stop, dict) else None,
            observed_at=observed_at,
            price=fare.get("price"),
            fare_type=str(fare.get("fare_type") or "normal"),
            tiers=fare.get("tiers"),
            cabins=fare.get("cabins"),
            seats=fare.get("seats"),
            tax=fare.get("tax"),
        ):
            written += 1
    return written


def _observation_date_matches(record_: Dict[str, Any], observed_at: str) -> bool:
    if not observed_at:
        return True
    try:
        observed = date.fromisoformat(observed_at)
    except ValueError:
        return True
    ranges = record_.get("effective_dates") or []
    if ranges and not any(a <= observed_at <= b for a, b in ranges):
        return False
    days = record_.get("days") or []
    return not days or observed.isoweekday() in days


def apply_to_record(record_: Dict[str, Any]) -> Dict[str, Any]:
    """用观测覆盖单条底表记录的可变事实字段（时刻/航站楼）。返回新 dict，不修改入参。"""
    out = dict(record_)
    o = out.get("origin") or {}
    de = out.get("dest") or {}
    key = obs_key(
        str(out.get("flight_no", "")).strip(),
        str(o.get("city", "")).strip(),
        str(de.get("city", "")).strip(),
    )
    obs = (load().get("observations") or {}).get(key)
    if not obs:
        return out
    out = dict(out)
    apply_time = _observation_date_matches(out, str(obs.get("observed_at") or ""))
    if apply_time and obs.get("dep_time"):
        out["dep_time"] = obs["dep_time"]
        out["_obs_time"] = True
    if apply_time and obs.get("arr_time"):
        out["arr_time"] = obs["arr_time"]
    if obs.get("dep_terminal"):
        out["origin"] = {**o, "terminal": obs["dep_terminal"]}
    if obs.get("arr_terminal"):
        out["dest"] = {**de, "terminal": obs["arr_terminal"]}
    if obs.get("stop"):
        out["stop"] = obs["stop"]
    # 价格快照里的税费：最新一次查价记录（阶段内税费稳定，供「税费」列展示）
    ps = obs.get("price_snapshot") or {}
    if ps.get("tax") is not None:
        out["tax"] = ps["tax"]
    if obs.get("observed_at"):
        out["_obs_at"] = obs["observed_at"]
    return out
