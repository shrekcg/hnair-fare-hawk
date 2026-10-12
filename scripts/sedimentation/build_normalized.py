"""把两份数据源合并成一份规范化全量数据资产。

输出：data/sediment/flights_normalized.json

合并策略（可追溯、不臆断）：
- 每条记录以 (航班号, 出港城市, 到港城市) 为键，两源各自的产品/日期/时刻分别保留；
- product = csv ∪ hna（并集，宁多勿漏）；两源判定不一致时 product_conflict=True，供人工复核；
- effective_dates：HNA666 的 date_range 是航班实际执飞日期（更精确），优先采用；
  仅 CSV 有或无 HNA666 日期时，用 CSV 有效日期按备注修正后的区间（如 "9.28始"/"10.8止"/"仅9.9"）。
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from models import Flight, canonical_key
from load_sxfroute import load_csv
from load_hna666 import (
    DEFAULT_DIR as HNA666_DIR,
    load_hna_bundle,
    product_records,
)
from city_align import AirportIndex
from review import load_decisions, DECISIONS

OUT_DIR = Path(__file__).resolve().parents[2] / "data" / "sediment"
CSV_DEFAULT = Path(__file__).resolve().parents[2] / "参考资料" / "sxfroute" / "data" / "airport.csv"
HNA666_FILES = ["666m.html", "2666m.html", "66666.html"]

# 冬春航季已确认的放票边界：上游页面会按批次逐步放票，当前批次常把
# 10-25 之后的可飞窗口暂时截到 12-17/18；底表按航季发布规则补齐到 12-31。
WINTER_RELEASE_START = date(2026, 10, 25)
WINTER_RELEASE_END = "2026-12-31"
WINTER_HORIZON_ENDS = {"2026-12-17", "2026-12-18"}

# ---------- CSV 备注解析（"仅9.9" / "9.28始" / "10.8止" / "9.28~10.9" / "仅9.2 9.3"） ----------

_MD = re.compile(r"^(\d{1,2})\.(\d{1,2})$")


def _md_to_date(month: int, day: int, season_year: int) -> str:
    """'9.28' -> '2026-09-28'；'10.8' -> '2026-10-08'。跨年（1 月初）视为次年。"""
    y = season_year
    if month <= 2:  # 1-2 月日期属次年航季
        y += 1
    return f"{y}-{month:02d}-{day:02d}"


def _parse_md_token(tok: str, season_year: int) -> tuple[int, int] | None:
    m = _MD.match(tok)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def parse_csv_notes(note: str | None, season_year: int = 2026) -> list[list[str]] | None:
    """备注 → 修正后的日期区间列表；无法解析/无备注返回 None（表示沿用全季）。

    支持：
    - "仅9.9" / "仅9.2 9.3"                 → 仅这些日期
    - "9.28始" / "10.8止"                   → 单侧修正（由调用方结合全季区间）
    - "9.28~10.9"                           → 区间
    返回 [["2026-09-28","2026-10-09"], ...]
    """
    if not note:
        return None
    toks = note.split()
    ranges: list[list[str]] = []
    # 仅<日期列表>
    if toks[0].startswith("仅") or _MD.match(toks[0]):
        all_dates = []
        for tok in toks:
            tok = tok[1:] if tok.startswith("仅") else tok
            md = _parse_md_token(tok, season_year)
            if md:
                d = _md_to_date(*md, season_year)
                all_dates.append(d)
        if all_dates:
            ranges = [[d, d] for d in all_dates]
        return ranges or None
    # 单区间："X始" / "X止" / "X~Y"
    for tok in toks:
        if tok.endswith("始"):
            md = _parse_md_token(tok[:-1], season_year)
            if md:
                d = _md_to_date(*md, season_year)
                ranges.append([d, "9999-12-31"])
        elif tok.endswith("止"):
            md = _parse_md_token(tok[:-1], season_year)
            if md:
                d = _md_to_date(*md, season_year)
                ranges.append(["0000-01-01", d])
        elif "~" in tok:
            a, _, b = tok.partition("~")
            ma, mb = _parse_md_token(a, season_year), _parse_md_token(b, season_year)
            if ma and mb:
                ranges.append([_md_to_date(*ma, season_year), _md_to_date(*mb, season_year)])
    return ranges or None


def intersect_ranges(base: list[list[str]], patches: list[list[str]]) -> list[list[str]]:
    """把修正区间（含 0000/9999 哨兵）按 base 全季区间截断取交集。"""
    out = []
    for r in patches:
        a, b = r
        for ba, bb in base:
            lo = max(a, ba)
            hi = min(b, bb)
            if lo <= hi:
                out.append([lo, hi])
    # 合并重叠
    out.sort()
    merged = []
    for r in out:
        if merged and r[0] <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], r[1])
        else:
            merged.append(r)
    return merged


def is_date_in_ranges(d: str, ranges: list[list[str]]) -> bool:
    return any(a <= d <= b for a, b in ranges)


# ---------- 合并构建 ----------

def product_label(products: set[str]) -> str:
    if products == {"666", "2666"}:
        return "666/2666"
    return "/".join(sorted(products)) if products else ""


DECISION_PRODUCT = {"666": "666", "2666": "2666", "both": "666/2666"}


def merge_date_ranges(ranges: list[list[str]]) -> list[list[str]]:
    """合并重叠或相邻的 ISO 日期区间，保留 HNA 分批发布的完整窗口。"""
    cleaned = sorted({(str(r[0]), str(r[1])) for r in ranges if len(r) >= 2})
    merged: list[list[str]] = []
    for start, end in cleaned:
        if not merged:
            merged.append([start, end])
            continue
        prev_end = merged[-1][1]
        try:
            adjacent = date.fromisoformat(start) <= date.fromisoformat(prev_end) + timedelta(days=1)
        except ValueError:
            adjacent = start <= prev_end
        if adjacent:
            merged[-1][1] = max(prev_end, end)
        else:
            merged.append([start, end])
    return merged


def extend_winter_release_window(variants: list[dict]) -> list[dict]:
    """把冬春批次被上游截断到 12-17/18 的日期补到 12-31。

    只有同一业务键已覆盖 10-25 的记录才触发；因此不会把秋季已结束、
    也没有冬春窗口证据的旧日期臆测延长。变体本身的档位/时刻/班期不改。
    """
    has_winter_window = any(
        str(start) <= WINTER_RELEASE_START.isoformat()
        and str(end) in WINTER_HORIZON_ENDS
        for variant in variants
        for start, end in (variant.get("effective_dates") or [])
    )
    if not has_winter_window:
        return variants
    out = []
    for variant in variants:
        dates = []
        for start, end in variant.get("effective_dates") or []:
            if str(end) in WINTER_HORIZON_ENDS and str(start) <= WINTER_RELEASE_END:
                dates.append([str(start), WINTER_RELEASE_END])
            else:
                dates.append([str(start), str(end)])
        out.append({**variant, "effective_dates": merge_date_ranges(dates)})
    return out


def _csv_effective_dates(csv_recs: list[Flight]) -> list[list[str]]:
    base = [list(r) for fl in csv_recs for r in fl.date_ranges]
    if not base:
        return []
    patches = []
    for fl in csv_recs:
        if fl.notes:
            parsed = parse_csv_notes(fl.notes)
            if parsed:
                patches.extend(parsed)
    return intersect_ranges(base, patches) if patches else base


def _schedule_variants(hna_by_product: dict[str, list[Flight]]) -> list[dict]:
    """按档位保留同一航班的多时刻/多日期版本，避免底表合并时丢失分批数据。"""
    grouped: dict[tuple, list[list[str]]] = {}
    for product, flights in hna_by_product.items():
        for fl in flights:
            key = (product, fl.dep_time or "", fl.arr_time or "", tuple(fl.days))
            grouped.setdefault(key, []).extend(fl.date_ranges)
    variants = []
    for (product, dep, arr, days), ranges in grouped.items():
        variants.append({
            "product": product,
            "dep_time": dep,
            "arr_time": arr,
            "days": list(days),
            "effective_dates": merge_date_ranges(ranges),
        })
    return sorted(
        variants,
        key=lambda v: (
            (v["effective_dates"] or [["9999-12-31", "9999-12-31"]])[0][0],
            0 if v["product"] == "666" else 1,
            v["dep_time"] or "99:99",
            v["arr_time"] or "99:99",
        ),
    )


def _record_key(record: dict) -> tuple[str, str, str]:
    return (
        str(record.get("flight_no", "")),
        str((record.get("origin") or {}).get("city", "")),
        str((record.get("dest") or {}).get("city", "")),
    )


def _record_variants(record: dict) -> list[dict]:
    variants = record.get("schedule_variants")
    if isinstance(variants, list) and variants:
        return [dict(v) for v in variants if isinstance(v, dict)]
    return [{
        "product": record.get("product", ""),
        "dep_time": record.get("dep_time", "") or "",
        "arr_time": record.get("arr_time", "") or "",
        "days": list(record.get("days") or []),
        "effective_dates": [list(r) for r in (record.get("effective_dates") or [])],
    }]


def subtract_date_ranges(base: list[list[str]], cuts: list[list[str]]) -> list[list[str]]:
    """从旧日期中扣除新数据覆盖的日期，保留未冲突的历史窗口。"""
    cut_ranges = merge_date_ranges(cuts)
    result: list[list[str]] = []
    for start, end in merge_date_ranges(base):
        fragments = [[start, end]]
        for cut_start, cut_end in cut_ranges:
            next_fragments = []
            for frag_start, frag_end in fragments:
                if cut_end < frag_start or cut_start > frag_end:
                    next_fragments.append([frag_start, frag_end])
                    continue
                if frag_start < cut_start:
                    try:
                        left_end = (date.fromisoformat(cut_start) - timedelta(days=1)).isoformat()
                    except ValueError:
                        left_end = cut_start
                    if frag_start <= left_end:
                        next_fragments.append([frag_start, left_end])
                if frag_end > cut_end:
                    try:
                        right_start = (date.fromisoformat(cut_end) + timedelta(days=1)).isoformat()
                    except ValueError:
                        right_start = cut_end
                    if right_start <= frag_end:
                        next_fragments.append([right_start, frag_end])
            fragments = next_fragments
            if not fragments:
                break
        result.extend(fragments)
    return merge_date_ranges(result)


def _merge_variants(variants: list[dict]) -> list[dict]:
    grouped: dict[tuple, list[list[str]]] = {}
    for variant in variants:
        product = str(variant.get("product", ""))
        dep = variant.get("dep_time", "") or ""
        arr = variant.get("arr_time", "") or ""
        days = tuple(variant.get("days") or [])
        grouped.setdefault((product, dep, arr, days), []).extend(
            variant.get("effective_dates") or []
        )
    rows = []
    for (product, dep, arr, days), ranges in grouped.items():
        rows.append({
            "product": product,
            "dep_time": dep,
            "arr_time": arr,
            "days": list(days),
            "effective_dates": merge_date_ranges(ranges),
        })
    return sorted(
        rows,
        key=lambda v: (
            (v["effective_dates"] or [["9999-12-31", "9999-12-31"]])[0][0],
            0 if v["product"] == "666" else 1,
            v["dep_time"] or "99:99",
            v["arr_time"] or "99:99",
        ),
    )


def _overlay_record(previous: dict, fresh: dict) -> dict:
    """新 HNA 记录只覆盖日期交集，旧记录作为未覆盖日期的回退。"""
    new_variants = _record_variants(fresh)
    new_dates = [r for v in new_variants for r in v.get("effective_dates") or []]
    old_variants = _record_variants(previous)
    old_remaining = []
    for variant in old_variants:
        remaining = subtract_date_ranges(variant.get("effective_dates") or [], new_dates)
        old_remaining.extend(
            [dict(variant, effective_dates=[r]) for r in remaining]
        )
    variants = _merge_variants(old_remaining + new_variants)
    representative = variants[0] if variants else {}
    products = {
        p
        for v in variants
        for p in str(v.get("product", "")).split("/")
        if p
    }
    merged = dict(previous)
    for side in ("origin", "dest"):
        value = dict(merged.get(side) or {})
        for key, item in (fresh.get(side) or {}).items():
            if not value.get(key) and item:
                value[key] = item
        merged[side] = value
    merged.update({
        "carrier": merged.get("carrier") or fresh.get("carrier", ""),
        "dep_time": representative.get("dep_time", ""),
        "arr_time": representative.get("arr_time", ""),
        "days": sorted({d for v in variants for d in v.get("days") or []}),
        "days_csv": fresh.get("days_csv") or previous.get("days_csv", []),
        "days_hna": fresh.get("days_hna") or previous.get("days_hna", []),
        "csv_dates": fresh.get("csv_dates") or previous.get("csv_dates", []),
        "hna_dates": fresh.get("hna_dates") or previous.get("hna_dates", []),
        "effective_dates": merge_date_ranges(
            [r for v in variants for r in v.get("effective_dates") or []]
        ),
        "schedule_variants": variants,
        "csv_products": fresh.get("csv_products") or previous.get("csv_products", []),
        "hna_products": fresh.get("hna_products") or previous.get("hna_products", []),
        "product": product_label(products),
        "product_conflict": False,
        "review_decision": None,
        "notes": fresh.get("notes") or previous.get("notes"),
        "source": "both" if fresh.get("source") == "both" or previous.get("source") == "both" else fresh.get("source", previous.get("source", "")),
        "source_policy": "date-aware-hna-overlay",
        "raw_csv_lines": sorted(set(previous.get("raw_csv_lines", [])) | set(fresh.get("raw_csv_lines", []))),
    })
    return merged


def _build_hna_overlay(
    csv_flights: list[Flight],
    hna_files: dict[str, list[Flight]],
    airports: AirportIndex,
    previous_records: list[dict] | None = None,
) -> list[dict]:
    fresh_records = _build_hna_primary(csv_flights, hna_files, airports)
    fresh_by_key = {_record_key(r): r for r in fresh_records}
    previous_by_key = {_record_key(r): r for r in (previous_records or [])}
    records = []
    for key in sorted(set(previous_by_key) | set(fresh_by_key)):
        previous = previous_by_key.get(key)
        fresh = fresh_by_key.get(key)
        if previous and fresh:
            records.append(_overlay_record(previous, fresh))
        elif previous:
            record = dict(previous)
            record["source_policy"] = "date-aware-hna-overlay"
            records.append(record)
        else:
            record = dict(fresh)
            record["source_policy"] = "date-aware-hna-overlay"
            records.append(record)
    return records


def _build_hna_primary(
    csv_flights: list[Flight],
    hna_files: dict[str, list[Flight]],
    airports: AirportIndex,
) -> list[dict]:
    """以 HNA666 最新档位页为主，CSV 只补机场/IATA 等结构化信息。"""
    csv_group: dict[tuple, list[Flight]] = {}
    for fl in csv_flights:
        csv_group.setdefault(canonical_key(fl), []).append(fl)
    hna_by_product = {
        product: product_records(hna_files, product)
        for product in ("666", "2666")
    }
    hna_groups: dict[tuple, dict[str, list[Flight]]] = {}
    for product, flights in hna_by_product.items():
        for fl in flights:
            hna_groups.setdefault(canonical_key(fl), {}).setdefault(product, []).append(fl)

    records = []
    for key in sorted(hna_groups):
        fl_no, o_city, d_city = key
        csv_recs = csv_group.get(key, [])
        by_product = hna_groups[key]
        hna_recs = [fl for product in ("666", "2666") for fl in by_product.get(product, [])]
        hna_products = set(by_product)
        variants = extend_winter_release_window(_schedule_variants(by_product))
        representative = variants[0] if variants else {
            "dep_time": "", "arr_time": "", "days": [], "effective_dates": [],
        }
        hna_dates = merge_date_ranges([r for v in variants for r in v.get("effective_dates") or []])
        hna_days = sorted({d for fl in hna_recs for d in fl.days})
        csv_products = {p for fl in csv_recs for p in fl.product.split("/") if p}

        # HNA 负责航班事实；CSV 仅作为机场全名/IATA 的补全源。
        hna_ref = hna_recs[0] if hna_recs else None
        ref = csv_recs[0] if csv_recs else hna_ref

        def resolve_iata(side_ref, city):
            if side_ref and side_ref.source == "csv" and side_ref.origin_iata and side_ref.dest_iata:
                return side_ref.origin_iata, side_ref.dest_iata
            if not side_ref:
                return "", ""
            if side_ref.origin_city == city:
                iata = side_ref.origin_iata or airports.lookup(city, side_ref.origin_airport)[0]
                return iata, side_ref.dest_iata
            iata = side_ref.dest_iata or airports.lookup(city, side_ref.dest_airport)[0]
            return side_ref.origin_iata, iata

        o_iata, _ = resolve_iata(ref, o_city)
        _, d_iata = resolve_iata(ref, d_city)
        records.append({
            "flight_no": fl_no,
            "carrier": (hna_ref.carrier if hna_ref and hna_ref.carrier else (ref.carrier if ref else "")),
            "origin": {"city": o_city, "airport": ref.origin_airport if ref else "", "iata": o_iata},
            "dest": {"city": d_city, "airport": ref.dest_airport if ref else "", "iata": d_iata},
            "dep_time": representative["dep_time"],
            "arr_time": representative["arr_time"],
            "days": hna_days,
            "days_csv": sorted({d for fl in csv_recs for d in fl.days}),
            "days_hna": hna_days,
            "csv_dates": _csv_effective_dates(csv_recs),
            "hna_dates": hna_dates,
            "effective_dates": hna_dates,
            "schedule_variants": variants,
            "csv_products": sorted(csv_products),
            "hna_products": sorted(hna_products),
            "product": product_label(hna_products),
            "product_conflict": False,
            "review_decision": None,
            "notes": next((fl.notes for fl in csv_recs if fl.notes), None),
            "source": "both" if csv_recs else "hna",
            "source_policy": "hna-primary",
            "raw_csv_lines": sorted({fl.raw.get("source_line", "") for fl in csv_recs if fl.raw.get("source_line")}),
        })
    return records


def build(csv_flights: list[Flight], hna_files: dict[str, list[Flight]],
          decisions: dict[str, str] | None = None, airports: AirportIndex | None = None,
          source_policy: str = "merge", previous_records: list[dict] | None = None) -> list[dict]:
    if source_policy == "hna-primary":
        return _build_hna_primary(csv_flights, hna_files, airports or AirportIndex())
    if source_policy == "date-aware":
        return _build_hna_overlay(
            csv_flights, hna_files, airports or AirportIndex(), previous_records
        )
    if source_policy != "merge":
        raise ValueError(f"未知 source_policy: {source_policy}")
    decisions = decisions or {}
    airports = airports or AirportIndex()
    csv_group: dict[tuple, list[Flight]] = {}
    for fl in csv_flights:
        csv_group.setdefault(canonical_key(fl), []).append(fl)
    hna_666: dict[tuple, list[Flight]] = {}
    hna_2666: dict[tuple, list[Flight]] = {}
    for name, product in (("666fms.html", "666"), ("2666fms.html", "2666")):
        for fl in hna_files.get(name, []):
            (hna_666 if product == "666" else hna_2666).setdefault(canonical_key(fl), []).append(fl)

    keys = set(csv_group) | set(hna_666) | set(hna_2666)
    records = []
    for key in sorted(keys):
        fl_no, o_city, d_city = key
        csv_recs = csv_group.get(key, [])
        hna_recs = hna_666.get(key, []) + hna_2666.get(key, [])

        csv_products = set()
        for fl in csv_recs:
            csv_products |= set(fl.product.split("/"))
        hna_products = set()
        if key in hna_666:
            hna_products.add("666")
        if key in hna_2666:
            hna_products.add("2666")

        merged_products = csv_products | hna_products
        # 只有两源都收录该键，档位判定不同才算冲突；纯单源键由 source 字段表达
        conflict = csv_products != hna_products if hna_recs and csv_recs else False

        # 已人工裁决的冲突键：按裁决覆盖，并从待复核中清除
        review = ""
        dkey = f"{fl_no}|{o_city}|{d_city}"
        if conflict and dkey in decisions:
            merged_products = set(DECISION_PRODUCT[decisions[dkey]].split("/"))
            conflict = False
            review = decisions[dkey]

        # 时刻/班期：CSV 优先，HNA666 兜底
        def pick_time(recs):
            for fl in recs:
                if fl.dep_time and fl.arr_time:
                    return fl.dep_time, fl.arr_time
            return None, None
        csv_dep, csv_arr = pick_time(csv_recs)
        hna_dep, hna_arr = pick_time(hna_recs)
        dep, arr = csv_dep or hna_dep, csv_arr or hna_arr

        days_set = set()
        for fl in csv_recs + hna_recs:
            days_set.update(fl.days)
        days = sorted(days_set)
        csv_days = sorted({d for fl in csv_recs for d in fl.days})
        hna_days = sorted({d for fl in hna_recs for d in fl.days})

        # 日期
        season_base = []
        for fl in csv_recs:
            season_base.extend([list(r) for r in fl.date_ranges])
        csv_dates: list[list[str]] = []
        if season_base:
            patches = []
            for fl in csv_recs:
                if fl.notes:
                    p = parse_csv_notes(fl.notes)
                    if p:
                        patches.extend(p)
            csv_dates = intersect_ranges(season_base, patches) if patches else season_base
        hna_dates = sorted({tuple(r) for fl in hna_recs for r in fl.date_ranges})
        hna_dates = [list(r) for r in hna_dates]

        effective_dates = hna_dates if hna_dates else csv_dates

        ref = csv_recs[0] if csv_recs else (hna_recs[0] if hna_recs else None)

        # IATA 对齐：CSV 侧已带；HNA666 侧用 CN271 补（同城多机场按机场名匹配）
        def resolve_iata(side_ref, city):
            if side_ref and side_ref.source == "csv" and side_ref.origin_iata and side_ref.dest_iata:
                return side_ref.origin_iata, side_ref.dest_iata
            if not side_ref:
                return "", ""
            if side_ref.origin_city == city:
                iata = side_ref.origin_iata or airports.lookup(city, side_ref.origin_airport)[0]
                return iata, side_ref.dest_iata
            iata = side_ref.dest_iata or airports.lookup(city, side_ref.dest_airport)[0]
            return side_ref.origin_iata, iata

        o_iata, _ = resolve_iata(ref, o_city)
        _, d_iata = resolve_iata(ref, d_city)

        records.append({
            "flight_no": fl_no,
            "carrier": ref.carrier if ref else "",
            "origin": {"city": o_city,
                       "airport": ref.origin_airport if ref else "",
                       "iata": o_iata},
            "dest": {"city": d_city,
                     "airport": ref.dest_airport if ref else "",
                     "iata": d_iata},
            "dep_time": dep,
            "arr_time": arr,
            "days": days,
            "days_csv": csv_days,
            "days_hna": hna_days,
            "csv_dates": csv_dates,
            "hna_dates": hna_dates,
            "effective_dates": effective_dates,
            "csv_products": sorted(csv_products),
            "hna_products": sorted(hna_products),
            "product": product_label(merged_products),
            "product_conflict": conflict,
            "review_decision": review or None,
            "notes": next((fl.notes for fl in csv_recs if fl.notes), None),
            "source": "both" if csv_recs and hna_recs else ("csv" if csv_recs else "hna"),
            "raw_csv_lines": sorted({fl.raw.get("source_line", "") for fl in csv_recs if fl.raw.get("source_line")}),
        })
    return records


def main() -> int:
    argv = sys.argv[1:]
    csv_flights = load_csv(CSV_DEFAULT)
    hna_files = load_hna_bundle(HNA666_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "flights_normalized.json"
    previous_path = out
    if "--previous" in argv:
        index = argv.index("--previous") + 1
        if index < len(argv):
            previous_path = Path(argv[index])
    previous_records = None
    if previous_path.exists():
        previous_payload = json.loads(previous_path.read_text(encoding="utf-8"))
        previous_records = previous_payload.get("records", [])
    records = build(
        csv_flights,
        hna_files,
        decisions=load_decisions(),
        source_policy="date-aware",
        previous_records=previous_records,
    )
    payload = {
        "generated_at": date.today().isoformat(),
        "count": len(records),
        "note": "source_policy=date-aware-hna-overlay；HNA666 新数据仅覆盖日期交集，未覆盖日期保留旧底表；CSV 仅补机场/IATA并保留审计字段；多时刻保存在 schedule_variants",
        "records": records,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"规范化快照已写入: {out}（{len(records)} 条，{out.stat().st_size/1024:.0f} KB）")
    print("产品分布:", dict(Counter(r["product"] for r in records)))
    print("产品冲突(待复核):", sum(1 for r in records if r["product_conflict"]))
    print("来源分布:", dict(Counter(r["source"] for r in records)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
