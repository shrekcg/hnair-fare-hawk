"""把查询观测固化进正式底表：以观测覆盖 flights_normalized.json 的可变事实字段。

流程：
1. 读 data/sediment/observations.json（查价时累积的实时观测）；
2. 对 flights_normalized.json 每条记录，若存在观测键则覆盖 dep_time/arr_time、stop，
   并在 origin/dest 补 terminal 字段；
3. 覆盖前存档时点快照（data/sediment/snapshots/），按需追加版本记录。

说明：查询层（/api/flights/query）已经实时应用观测，本脚本用于把观测正式落进底表
文件，使底表本体也渐进更新（供导出/巡检使用）。实时查价、监控和自扫成功后会自动
调用本脚本；价格、会员档位、舱位和余票仍只保留在观测快照，不写入底表。税费沿用
既有规则，作为阶段内稳定字段固化。sediment 重新 build 时会用上游 CSV/HNA 重建底表，
观测层仍独立存在并继续覆盖展示。
"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

import portalocker

ROOT = Path(__file__).resolve().parents[2]
NORMALIZED = ROOT / "data" / "sediment" / "flights_normalized.json"
OBS_FILE = ROOT / "data" / "sediment" / "observations.json"
VERSIONS = ROOT / "data" / "sediment" / "versions.json"
SNAPSHOTS = ROOT / "data" / "sediment" / "snapshots"


def apply(force: bool = False, quiet: bool = False, record_version: bool = True) -> dict:
    # web_api 与 daemon 可能同时固化，锁住底表/版本/快照的一次完整更新。
    lock_path = NORMALIZED.with_name(NORMALIZED.name + ".lock")
    with portalocker.Lock(str(lock_path), timeout=30):
        return _apply_locked(quiet=quiet, record_version=record_version)


def _apply_locked(quiet: bool = False, record_version: bool = True) -> dict:
    payload = json.loads(NORMALIZED.read_text(encoding="utf-8"))
    obs_payload = json.loads(OBS_FILE.read_text(encoding="utf-8"))
    obs = obs_payload.get("observations") or {}
    if not obs:
        if not quiet:
            print("观测库为空，无需固化。")
        return {"changed": 0, "count": len(payload["records"])}

    changed = 0
    for rec in payload["records"]:
        o = rec.get("origin") or {}
        de = rec.get("dest") or {}
        key = f"{rec.get('flight_no')}|{o.get('city')}|{de.get('city')}"
        ob = obs.get(key)
        if not ob:
            continue
        touched = False
        if ob.get("dep_time"):
            if rec.get("dep_time") != ob["dep_time"]:
                rec["dep_time"] = ob["dep_time"]
                touched = True
        if ob.get("arr_time"):
            if rec.get("arr_time") != ob["arr_time"]:
                rec["arr_time"] = ob["arr_time"]
                touched = True
        dep_terminal = str(ob.get("dep_terminal") or "").strip()
        if dep_terminal not in ("", "-", "--", "—") and o.get("terminal") != dep_terminal:
            rec["origin"] = {**o, "terminal": dep_terminal}
            touched = True
        arr_terminal = str(ob.get("arr_terminal") or "").strip()
        if arr_terminal not in ("", "-", "--", "—") and de.get("terminal") != arr_terminal:
            rec["dest"] = {**de, "terminal": arr_terminal}
            touched = True
        # 经停/中转信息（航段数/经停点明细）属于稳定事实，随观测固化进底表
        if isinstance(ob.get("stop"), dict):
            if rec.get("stop") != ob["stop"]:
                rec["stop"] = ob["stop"]
                touched = True
        # 税费：阶段内稳定，最新一次查价值固化（供导出/巡检使用；查询展示层仍走观测实时值）
        ps = ob.get("price_snapshot") or {}
        if ps.get("tax") is not None and rec.get("tax") != ps["tax"]:
            rec["tax"] = ps["tax"]
            touched = True
        if touched:
            changed += 1

    if not changed:
        if not quiet:
            print("观测已全部生效，无变更。")
        return {"changed": 0, "count": len(payload["records"])}

    # 覆盖前存档
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    snap = SNAPSHOTS / f"flights_normalized_{datetime.now().strftime('%Y%m%dT%H%M%S')}.json"
    shutil.copy2(NORMALIZED, snap)

    payload["note"] = (payload.get("note") or "") + "；查询观测固化: " + obs_payload.get("updated_at", "")
    NORMALIZED.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    try:
        snap_rel = str(snap.relative_to(ROOT))
    except ValueError:
        # 快照目录可能被外部（如测试）指到 ROOT 之外，此时记录绝对路径
        snap_rel = str(snap)
    if not record_version:
        return {"changed": changed, "count": len(payload["records"]), "snapshot": snap_rel}

    # 版本记录
    vlist = []
    if VERSIONS.exists():
        vlist = json.loads(VERSIONS.read_text(encoding="utf-8")).get("versions", [])
    entry = {
        "version": len(vlist) + 1,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "action": "apply_observations",
        "changed": changed,
        "count": len(payload["records"]),
        "product_dist": dict(Counter(r["product"] for r in payload["records"])),
        "snapshot": snap_rel,
    }
    vlist.append(entry)
    VERSIONS.write_text(json.dumps({"versions": vlist}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"changed": changed, "count": len(payload["records"]), "snapshot": snap_rel}


if __name__ == "__main__":
    args = set(__import__("sys").argv[1:])
    result = apply(quiet="--quiet" in args, record_version="--no-version" not in args)
    print("固化结果:", result)
