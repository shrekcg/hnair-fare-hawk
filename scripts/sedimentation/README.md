# 数据沉淀模块（scripts/sedimentation）

把两份全量航班计划数据源归一化、对比校验、输出可查询资产的工具集。

## 数据源

| 源 | 位置（参考资料/ 已 gitignore，各自带 .git） | 内容 |
|---|---|---|
| sxfroute | `参考资料/sxfroute/data/airport.csv` | 1594 条，产品分 `666/2666`(1072) 与 `2666`(522)；含班期/时刻/机场/IATA/备注限定 |
| HNA666-flight-map | `参考资料/HNA666-flight-map/666m.html`、`2666m.html` 等 | 当前 b44513e（提交标题 v1010，数据页 v1009）：`666m`=1530（666 档）、`2666m`=2155（2666 档）、`66666`=5121（全量计划底册）；旧版 `*fms.html` 仅作兼容回退 |

## 用法

```bash
# 1) 两源对比校验（输出控制台摘要 + data/sediment/reports/latest_compare.json）
.venv/bin/python scripts/sedimentation/compare.py

# 2) 构建规范化全量数据快照（data/sediment/flights_normalized.json）
.venv/bin/python scripts/sedimentation/build_normalized.py

# 3) 查询某城市可飞航班（666/2666 档位、指定日期、方向过滤）
.venv/bin/python scripts/sedimentation/query.py 海口 --product 666
.venv/bin/python scripts/sedimentation/query.py 海口 --date 2026-09-15 --json data/sediment/out/海口_666_20260915.json

# 4) 产品归属冲突复核（自动裁决，见下节）
.venv/bin/python scripts/sedimentation/review.py export   # 导出 data/sediment/review/conflicts.csv
.venv/bin/python scripts/sedimentation/review.py apply    # 读取填好的 decision，写 review_decisions.json
.venv/bin/python scripts/sedimentation/build_normalized.py  # 重新构建使裁决生效

# 5) 航季更新（拉上游 → 校验 → 按日期覆盖重建 → 版本记录+时点快照）
.venv/bin/python scripts/sedimentation/update.py              # 上游有更新则重跑全流程
.venv/bin/python scripts/sedimentation/update.py --hna-only   # 只拉取并同步 HNA666（推荐）
.venv/bin/python scripts/sedimentation/update.py --dry-run    # 只拉取并报告是否有更新，不写任何产物
.venv/bin/python scripts/sedimentation/update.py --force      # 即使上游无更新也强制重建基线
```

查询规则：`--product 666` 返回档位含 666 的航班（666/2666 双档，因为 666 卡能飞）；
`--date` 校验落在 effective_dates 且当天班期包含该日星期；`--json` 输出清单文件（第 5 阶段与实时监控联动用）。

## 产品归属与多时刻

当前生产重建策略是 `source_policy=date-aware-hna-overlay`：`666m.html` / `2666m.html` 是产品档位、班期、时刻和有效日期的权威源；新数据只覆盖同一业务键的日期交集，未覆盖的旧日期继续保留。CSV 不决定档位，仅用于机场全名、IATA 和差异审计；历史底表中已有的 CSV-only 记录仍作为回退保留。

同一 `(航班号, 出发城市, 到达城市)` 可能在不同批次/日期对应多个时刻，底表保留在 `schedule_variants`；单日查询会按档位和日期展开为正确时刻。`66666.html` 是全量计划底册，不用来推断可兑档位。

旧的 `review.py` 与 `review_decisions.json` 保留作历史审计；`build_normalized.py` 的默认函数仍支持旧的 `merge` 模式供历史测试/对比使用，但生产入口不会再用人工冲突裁决覆盖 HNA666。

## 航季更新机制（update.py）

两个上游（`参考资料/sxfroute`、`参考资料/HNA666-flight-map`）都各自带 .git 且可 `git pull`，作者随航季不定期更新。`update.py` 一键完成；日常推荐 `--hna-only`：

1. `git pull` HNA666（默认同时更新 sxfroute 作为机场/IATA 补全源，`--ff-only` 保护，无新提交则提示「无更新」退出）；
2. 重建前把旧底表存档为 `data/sediment/snapshots/flights_normalized_<ts>.json`（gitignore，可回滚）；
3. `compare.py` 重跑两源校验，刷新 `reports/latest_compare.json` 基线；
4. `build_normalized.py --previous <旧底表快照>` 按日期覆盖重建底表，多时刻写入 `schedule_variants`；
5. 回填既有 `observations.json` 中已确认的航站楼、经停、时刻、税费，不重复追加观测版本；
6. 版本记录追加 `data/sediment/versions.json`（上游 commit、条数、来源策略、快照路径）。

2026 冬春放票规则：同一业务键只要已有 HNA666 日期窗口覆盖 10-25，且上游批次把窗口截在 12-17/18，重建时将对应档位变体补齐到 12-31；该规则使用固定航季锚点，不按系统当前日期推断。官方实时查价只用于确认已有航班的真实基础事实，空结果不作为删除航班的依据。附加 Excel 交叉核验时，只有“Excel 有航段 + 官方在固定冬春日期明确命中”才允许新增或校正底表，未命中任务只保留审计证据。

上游是第三方非官方仓库，数据质量以官网为准；换航季后等新 CSV/HTML 发布再更新。

## 机场对齐（城市级 → IATA 级）

- 用 `参考资料/HNA666-flight-map/CN271_cityairport_name_IATA_ICAO_coords.csv`（271 机场）把 HNA666 侧缺失的 IATA 补全；
- 同城多机场（北京首都 PEK/大兴 PKX、上海 PVG/SHA、成都 CTU/TFU 等）按 hna 机场名精确匹配，无法唯一确定时保留空 IATA；
- 机场补全仍以当前底表 `origin.iata` / `dest.iata` 结果为准；无法唯一确定的同城多机场保持空值。

## 统一 schema（Flight）

跨源归一化的记录字段（`scripts/sedimentation/models.py`）：
`source` / `product` / `carrier` / `flight_no` / 起降城市·机场·IATA / `dep_time` / `arr_time` /
`days`(1=周一…7=周日) / `date_ranges`(ISO 区间可多段) / `notes` / `raw`(原文保留)。

- **product 语义**：`666`、`2666`、`666/2666`（双档）。
- HNA666 的产品由文件名推导；`66666.html` 记为 `666/2666` 但**只是全量底册，不代表可兑档位**（对比时单独统计）。
- HNA666 多航段记录（ticketable_segments 多个）拆分一条航段一条 Flight，与 CSV 一行一航段对齐。
- 跨源主键：`(航班号, 出港城市, 到港城市)`——城市级对齐，机场名书写差异不影响。

## 规范化快照（flights_normalized.json）

以当前 HNA666 v1009/v1010 批次重建后，底表以 HNA666 可兑档位为新日期的权威来源，同时保留旧日期回退（当前重建结果以 JSON 顶部 `count` 为准），每条含两源审计视角 + date-aware overlay 合并视角：
- `csv_products` / `hna_products` / `product`（HNA666 档位权威）/ `product_conflict`（生产策略下固定为 false）/ `review_decision`（历史字段）
- `csv_dates`（CSV 备注修正日期，仅审计）/ `hna_dates`（当前 HNA666 实际执飞日期）/ `effective_dates`（旧日期回退 + 新日期覆盖后的查询日期）
- `schedule_variants`（同一业务键的档位、时刻、班期和日期分批版本）
- `source`：both=HNA666 与 CSV 都有 / hna=当前仅 HNA666 有 / csv=历史底表仅保留 CSV 键 / official=本次 Excel 与官方接口共同确认后新增的显式航段
- `origin.iata` / `dest.iata`：CSV 侧原生，HNA666 侧用 CN271 对照表补齐

## 对比维度与当前基线（2026-10-13，HNA666 b44513e）

- 存在性：CSV 1520 键 / HNA666 可兑 2095 键 / 共同 1236；仅 CSV 284、仅 HNA666 可兑 859、仅全量底册 2343。
- 生产底表：2574 条；其中 `both=1470`、`hna=1053`、`csv=50`、`official=1`，`product_conflict=0`。50 条 `csv` 是旧底表回退记录，不代表本轮新 CSV 航线被强行加入；`official=1` 是 `9H6009` 的 Excel+官方明确命中记录。
- 指纹（时刻+班期）一致 331；不一致 905；HNA666 缺时刻 209（多为经停中间段无 `time_details`，需结合实时观测）。
- 产品归属差异 122 条仅作审计，不进入生产裁决；生产底表直接采用 HNA666 产品文件归属，`product_conflict=0`。
- 日期范围差异 1234：CSV 与 HNA666 的发布窗口粒度不同，新 HNA 日期覆盖旧底表日期交集，其余日期回退保留；分批时刻与日期版本保存在 `schedule_variants`。
- Excel 官方核验：`data/sediment/reports/excel_official_validation_20261013.json` 记录 90 个差异键 / 83 条航线的审计范围；84 个新任务按 31 秒间隔完成，64 个任务命中目标、20 个任务未命中（其中部分有网络失败），另有 3 个机场代码补查全部命中。该报告不包含票据、价格或请求头。
- 失败任务复核：`data/sediment/reports/excel_official_validation_20261013_retry.json` 记录 20 个任务的首轮重试与 2 个残留网络任务的二次重试；最终 5 个航班号命中、15 个仍未命中，空结果不作为删除依据。

## 生成物

- `data/sediment/reports/latest_compare.json` —— 最近一次对比全量明细（入 git，作基线）
- `data/sediment/reports/compare_<ts>.json` —— 带时间戳历史报告（gitignore，本地留档）
- `data/sediment/versions.json` —— 更新版本记录（上游 commit、条数、冲突数、快照路径；入 git）
- `data/sediment/snapshots/flights_normalized_<ts>.json` —— 每次更新前的旧底表时点快照（gitignore，可回滚）

## 纪律

- 只读解析，不写参考资料/、不读取敏感文件；
- 新增对比逻辑必须带 pytest（`tests/test_sedimentation.py`，样本内嵌不依赖参考资料）。
