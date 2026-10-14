# 海航监控 · Agent 交接与协作准则（AGENT_HANDOFF）

> 本文件 = **项目现状快照** + **任何 agent（含本项目原 agent）接手/修改时的协作契约**。
> 新 agent 接手第一步：完整读完本文件、`README.md`、`PROJECT_NOTES.md`，再看一遍 `git log --oneline -10`。
> 每轮改完必须按「§6.6 交接循环」收尾，并更新本文件 §1 的快照。

---

## 1. 项目快照（2026-10-14，第 22 轮查价节流与 429 分类完成）

- **是什么**：海航随心飞（666/2666 会员专享价）机票低价监控 + 航线查询控制台。监控任务命中低价（≤199 元）自动推微信/飞书等渠道通知；航线查询基于底表静态数据 + 官方实时查价（原价/优惠价/税费/经停/余票）。
- **路径**：`/Users/Wcg/Desktop/Project_local/海航监控`（用户桌面，会持续迭代）
- **技术栈**：前端 React + Vite + Ant Design 5（`web/`，lucide-react 图标）；后端为纯标准库 HTTP API `web_api.py`（托管静态文件 + 业务路由），监控循环 `daemon.py`；Python venv `.venv/bin/python`（3.14）
- **端口**：8501，仅绑定 127.0.0.1
- **服务进程（以 `pgrep -fl "daemon.py|web_api.py|sync_from_price_api|progress_reporter"` 为准，pid 文件常过期；⚠️ 实测杀掉进程后系统会自动拉起，无需手动 nohup）**：
  - 本轮验收：web_api 与 daemon 均已由 Python 进程运行，web_api 监听 `127.0.0.1:8501` 并已加载 date-aware HNA overlay 底表；daemon 真实查价按 `price_query.min_interval` 排队，自扫 / watchdog 本轮未在 `pgrep` 中发现，需以后续运行时检查为准。
  - 自扫 `sync_from_price_api.py`：**已跑完退出**（1298 任务：done 1234 / failed 64，进度文件 updated 2026-09-06 11:01，输出 `/tmp/autoscan.log`）；failed 清单在 `data/sediment/autoscan_failed_routes.json`（不入库）
  - 进度汇报 watchdog：当前未运行（自扫已结束；如需重新监控以实时 `pgrep` 结果为准）。
- **git HEAD**：本轮为查价错误分类与 daemon 逐请求节流，具体以 `git log --oneline -5` 为准；HNA666 上游当前为 `b44513e`（提交标题 v1010，数据页标题 v1009）。
- **验证基线**：`.venv/bin/python -m pytest tests/ -q` → 191 passed；前端本轮未改，沿用上一轮成功产物（dist 不入库）。429/5xx/其他 HTTP/网络状态分类与 daemon 逐真实请求节流已通过测试；web_api / daemon 已按 LaunchAgent 重载，8501 与 `/api/state` 冒烟通过。
- **底表同步口径**：`666m.html` / `2666m.html` 是新日期的产品档位、班期、时刻和有效日期权威源；只覆盖同一业务键的日期交集，未覆盖旧日期保留；对已覆盖 10-25 且被批次截到 12-17/18 的冬春窗口固定补齐到 12-31；CSV 只补机场/IATA和审计，历史底表中的 CSV-only 记录作为回退保留；同一业务键多时刻保留在 `schedule_variants`，单日/区间查询按档位和日期展开。附加 Excel 仅作为冬春交叉核验参考，不能用空结果删除底表航线；只有官方接口明确命中且 Excel 有对应航段时，才允许新增或校正静态基础事实。
- **当前底表**：`flights_normalized.json` 2574 条，整体有效日期 `2026-09-01`～`2026-12-31`，来源 `both=1470` / `hna=1053` / `csv=50` / `official=1`，`product_conflict=0`；产品分布为 `666/2666=1796`、`2666=778`。本轮官方交叉核验补入 `9H6009 西安→哈尔滨`（2026-10-25～12-31，06:15→09:15，两档），并校正/补齐已有记录的冬春时刻、经停、航站楼等基础事实；失败任务复核又确认 `8L9517`、`8L9568`、`8L9988`、`9H6018`、`9H8398` 五个航班号，其中补齐了 3 条缺失/缺冬春变体。核验报告为 `data/sediment/reports/excel_official_validation_20261013.json`，重试报告为 `data/sediment/reports/excel_official_validation_20261013_retry.json`，旧底表快照位于被忽略的 `data/sediment/snapshots/`。
- **底表可观测信息**：`/api/state.bottom_table` 返回底表最早/最晚有效日期、有效记录数、最新固化时间、最近一次 HNA666 同步版本/时间和来源策略；日期范围只表示底表总体边界，具体可查性仍由班期、档位和航班记录决定。
- **系统健康信息**：`/api/state.health` 聚合监控链路、查价票据、微信 / 飞书通知三项；健康摘要不主动请求海航接口，daemon/查价/微信通知运行态只写入被忽略的 `runtime_state.json`，飞书状态与多通道通知记录沿用现有运行态和 `notification_history.jsonl`；飞书已配置但长连接停止/失败会标记异常。
- **开源化状态（已完成）**：README 已改为开源版并统一仓库名 `hnair-fare-hawk`；MIT LICENSE + assets/readme/ 截图已入库；`config.example.json` 已补全为完整模板。**GitHub 已建仓并推送**：origin=`https://github.com/shrekcg/hnair-fare-hawk.git`，本地 main 与 origin/main 同步。源码无硬编码凭证。

---

## 2. 目录地图（改哪看哪）

| 路径 | 作用 |
|---|---|
| `web/src/App.jsx` (~3181 行) | 全部前端页面/组件（多 tab 常驻挂载，display:none 切换；command bar、主题切换、批转成功摘要、统计卡语义文案、实时查价弹窗、任务筛选栏） |
| `web/src/styles.css` | Graphite Night 全局 token（浅/暗）、控件/表格/状态带/按钮样式与 ghost 规则、响应式与 reduced-motion；班期日历 cal-* 系列 |
| `web/src/icons.jsx` / `cityProvince.js` | lucide 图标包装 / 175 城省份映射 |
| `web_api.py` | HTTP API：/api/tasks/*、/api/flights/*、/api/notify/*、/api/price_query 等；`_build_state` 组装 bottom_table/health/任务页面状态；/api/flights/prices 返回 taxes(按档位)/tiers/queried_at |
| `daemon.py` | 监控主循环：任务展开/查价/阈值命中/渠道通知；queried 缓存、任务错峰、逐真实请求节流与状态分类日志 |
| `backend/state.py` | 价格提醒去重、任务退避，以及 web_api/daemon 共享的运行健康摘要 |
| `backend/app.py` | 任务/配置/票据/通知保存等核心逻辑（`_task_key`、`expand_task_dates`、`add_tasks_batch`、`save_price_query`；任务 group/created_at） |
| `backend/fetcher.py` | 海航官方接口：抓包模板、签名 `_make_hnair_sign`、票据派生、经停识别、余票/舱位、税费 tax；区分 429/网关/其他 HTTP/网络状态 |
| `backend/sediment.py` | 底表只读查询（懒加载缓存）：`query()`/`options()`/`meta()`/档位×日期规则 `tier_block_rules()` 等 |
| `backend/city_codes.py` / `observations.py` / `third_party.py` / `channels.py` / `feishu_ws.py` | 城市码、实时观测覆盖、第三方校正、多渠道通知、飞书长连接 |
| `scripts/sedimentation/` | 底表构建/更新管线：`build_normalized.py`、`load_hna666.py`、`compare.py`、`update.py`、`sync_from_price_api.py`（免费自扫并自动固化）、`apply_observations.py`、`sync_third_party.py` |
| `data/sediment/` | `flights_normalized.json`(2574 条，含 `schedule_variants`)、`tier_block_rules.json`(档位规则单一事实源)、`observations.json`、`third_party/`、`snapshots/`、`versions.json`；`autoscan_failed_routes.json` / `autoscan_ignored_routes.json`（自扫失败/忽略清单，运行数据不入库） |
| `tests/` | pytest 191 用例（fetcher/sediment/observations/third_party/notify/task_batch/web_api/daemon…） |
| `docs/` | `notify_channels_guide.md`（渠道配置）、`plus-remain-seat-feasibility.md`、`消息通知渠道调研.md` |

---

## 3. 运行命令速查

```bash
cd /Users/Wcg/Desktop/Project_local/海航监控

# 前端构建（dist 不入库；改前端后必须 build）
cd web && pnpm build

# 后端测试（改后端后必须全量跑）
cd /Users/Wcg/Desktop/Project_local/海航监控 && .venv/bin/python -m pytest tests/ -q

# 进程确认（⚠️ 勿用 pgrep -f "python web_api.py"：实际命令行是大写 Python 路径，匹配不到）
pgrep -fl "daemon.py|web_api.py"
lsof -nP -i :8501   # 端口占用/连接状况

# 一键启停（agent 环境里不可靠：nohup & 会被进程组清理，见下）
./stop_all.sh / ./start_all.sh
```

**长驻服务重启规范（重要，违反会死进程）**：
1. 先 `lsof -nP -i :8501` 确认端口释放；残留旧进程会 bind 失败。
2. kill 时**两个都要停**：bash 包装进程 + Python 子进程（`kill <bash_pid> <py_pid>`，或 `kill 0` 组内）。
3. 启动必须用 harness 的 `exec_command(run_in_background=true)` 且命令前加 `env -u ELECTRON_RUN_AS_NODE`：
   `env -u ELECTRON_RUN_AS_NODE .venv/bin/python web_api.py`
   严禁 shell 里 `... &` 自己后台化——整个进程组在命令退出时会被清理。
4. 启动后 curl 冒烟：`curl -s http://127.0.0.1:8501/api/tasks` 等。

---

## 4. 核心机制（改动前必读）

- **数据链路**：底表（静态：航线/班期/时刻/可飞日期）→ 航线查询；价格/经停/余票/税费 = 官方接口**实时查价**（`/api/flights/prices`，需抓包票据，`config.json` 中，不入库）。无静态价格数据。
- **档位**：真实可兑档位仅 **666**（限 20:00 后/08:00 前航班，屏蔽春运/五一/暑运/十一）与 **2666**（限 19:00 后/09:00 前，仅屏蔽春运/暑运）。
- **档位×日期规则**：`data/sediment/tier_block_rules.json` 单一事实源 → `sediment.meta()` 下发 → 前端 `DEFAULT_TIER_BLOCK_RULES` 兜底；`filterTierDates()` 三处调用（编辑弹窗 x2、批转弹窗 x2）。**日期限制（只能当天及以后）只在前端做**，后端 query() 不加强制（避免测试随真实日期推移挂掉）。
- **监控任务**：`tasks.json`（不入库）；同航线+航班号+起降时刻分组、日期合并且行内展示最多 4 个+「+N」；任务不能手动建，只能从航线查询批转/编辑/启停/删除；**第 12 轮起任务带 `group`（默认「未分组」，批量转监控可自定义）与 `created_at`（组内最早）**，监控任务 tab 有筛选栏（分组/出发地/到达地/状态/档位/监控日期/添加日期 + 重置）。
- **通知**：7 渠道（微信 Server酱/企业微信/钉钉/Bark/ntfy/飞书）；important 加急默认开、critical 强制全渠道 + 通知历史；飞书长连接 `feishu_ws.py` 收卡片回执；**加急权限 `im:message.urgent` 已于 2026-09-04 由用户开通**（遗留关闭）。
- **观测/校正优先级**：实时观测（海航查价）> 第三方校正（落底表）> 旧静态；单次实时响应不自动推断整季班期/可飞日期，只有本轮明确核验的已有航班变体才按官方结果写回；对冬春 10-25～12-31 的放票边界使用构建管线中的固定规则。实时观测的起降时刻/航站楼/经停会落观测库并自动固化匹配的底表记录；价格/会员档位/舱位/余票只落 `price_snapshot` 作历史参考、**绝不回写底表**。Excel 差异任务的首次审计和失败复核均按 31 秒间隔执行：20 个未命中任务重试后 5 个命中、15 个仍未命中；`8L9831` 二次网络恢复后仍为空，所有未命中结果继续只作未证实证据，不做删除依据。**例外：税费 `tax`（A2/A3）**——阶段内视为稳定，最新查价值由 `apply_observations.py` 固化进底表，查询展示层也优先观测实时值；字段名注意是 `origin.terminal` / `dest.terminal`，不是 `dep_terminal`。
- **前端结构**：紧凑 command bar + 六个 tab 常驻挂载（不要在切 tab 时条件卸载组件）；航段状态线作为航线识别元素；视觉对齐「个人工作台 V0.4」（Tabler 浅色专业后台）；浅/暗双主题同构，暗色为深色派生，主色 #0054A6 / #5B9BD3；ghost 主按钮须排除全局背景覆盖（`:not(.ant-btn-background-ghost)`）；监控任务表航线/起降时间加粗加深；统计卡文案与「观测/命中」语义对齐；查询结果表：班期列两行（数字+班期日历按钮）、税费列（实时税费优先 normal 档，否则底表 r.tax）、日期列跟随筛选联动、经停列与到达地标识在区间/不限查询时回退到底表 `r.stop`、操作列「实时查询」+「转为监控任务」；实时查价弹窗（票面价/税费/总价/会员档位/舱位余量，`rtKey` 机制实现「已查过再点直接展示已有结果，除非点再次查询」）；查价频控锁（前端锁 + 后端 min_interval 当前 30s + 429）。
- **前端坑**：dayjs **未加载 isoWeek 插件，禁用 `.isoWeekday()`**（用 `d.day()===0?7:d.day()` 换算）；React import 需含 `useMemo`。

---

## 5. Git 边界

**入库**：源码、测试、底表静态数据（flights_normalized.json、tier_block_rules.json）、文档。
**不入库（.gitignore，动态运行数据/凭证）**：`config.json`（票据/通知/时段）、`tasks.json`、`runtime_state.json`、`notification_history.jsonl`、`price_history.jsonl`、`run_log.txt`、`*.pid`、`*.bak`、`web/dist/`、`web/node_modules/`、`.private/`、`参考资料/`（各带 .git 可独立更新）、`data/sediment/observations.json`、`data/sediment/sync_from_price_api_progress.json`、`data/sediment/progress_reporter_state.json`（watchdog 断点）、`data/sediment/snapshots/`、`.impeccable/`（前端评审缓存）。
**敏感约束**：任何输出不回显完整凭证（SendKey 掩码、AppSecret 永不回显、票据摘要去 query）；绝不读 `.project_config.toml` / 任何 `.vault.toml`。

---

## 6. 协作准则（双方契约——本项目所有 agent 必须遵守）

### 6.1 Git 纪律
1. **每批功能一个提交**，延续现有风格：`feat: 第 N 轮迭代 — …` / `docs: …` / `data: …` / `fix: …`，中文描述、可读。
2. 提交信息末尾附验证结果（本轮按实际结果填写；前端未改时说明沿用既有 pnpm build 产物）。
3. 工作区保持干净：不留未提交脏文件过夜；运行数据/凭证绝不 `git add`。
4. 复杂混合改动一次收尾（历史教训：App.jsx 大 hunk 交织导致长期无法提交，最终 `6443b50` 一次性收尾）。
5. 只提交本批相关文件；`git status` 先自查再提交。

### 6.2 改动规范
1. **最小改动**：只改任务相关文件；不动无关文件；不添加臆测功能/抽象/配置/依赖。
2. **改前先读**：用 read_file 精确定位原内容再 edit_file（整串替换），不盲改。
3. **修根因，不修表象**；Bug 先建最小复现再定位（可参考 tests/ 已有用例写法）。
4. 前端改动默认同时补好暗色主题样式；后端改动默认补 pytest 用例。
5. **破坏性/不可逆操作需用户授权**（删文件、清数据、对外发送、发布）。本地验证性操作可直接做。
6. 尊重既有命名与结构约定（如 `cityNameOf`、`filterTierDates`、mono 字体类、Row/Col 栅格风格）。

### 6.3 验证纪律
1. **前端改动**：必须 `pnpm build` 成功；涉及交互（表单/弹窗/日历/表格）需 Playwright 冒烟——系统 Chrome `executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'`，可用 `/tmp/hn-smoke`（playwright-core + 系统 Chrome，2026-09-06 用过）或 `/Users/Wcg/.npm/_npx/360550e4913b8759/node_modules/playwright`；可参考 `/tmp/smoke_r8.mjs`、`/tmp/hn-smoke/smoke2.js` 等既有脚本（注意：多 tab 常驻下表格/选项定位必须用 `:visible` 或可见 Dropdown 限定，antd 两字按钮会插空格）。
2. **后端改动**：必须全量 `pytest tests/ -q`（当前 188 个），新增逻辑配套用例。
3. **热加载边界**：改前端 → build 即可（web_api 静态托管 dist，无需重启）；**改后端 Python → 必须按 §3 规范重启 web_api/daemon**（内存代码）。
4. **测试时间炸弹**：后端不写"相对今天"的硬限制/断言（如"过去日期查空"）；锚点日期用固定值（如 2026-10-10）。
5. 长驻服务任何操作遵守 §3 重启规范。

### 6.4 文档与记忆同步（每轮必做）
1. 每轮结束更新：`README.md`（结构性变化）、`PROJECT_NOTES.md`（进度条目：本轮做了什么/验证/提交号）、**本文件 §1 快照 + 目录地图/机制如有变化**。
2. 更新 agent 侧记忆 `hna-monitor-project.md`（用户目录，仅事实/决策/教训，不重复代码状态）：新增本轮条目、删除过时遗留。
3. 文档删除需用户确认或留备份（历史教训：曾删一批文档，备份在 scratchpad）。

### 6.5 沟通与授权
1. 中文沟通，结论先行；复杂交付用四段：做了什么 / 验证了什么 / 遗留限制与风险 / 是否更新了记忆。
2. 明确目标就直接执行；模糊处声明假设后继续（低风险可回滚），影响范围/安全/授权类先问。
3. 用户是项目主人：所有"可选项/歧义项"在交付时列明，等用户拍板。

### 6.6 交接循环（每轮结束 checklist）
- [ ] 代码改动完成、无无关文件
- [ ] 验证过（build / pytest / 冒烟）并把结果写进提交信息
- [ ] `git add` 只含本批文件，提交完成，`git status` 干净
- [ ] README（如涉及）/ PROJECT_NOTES / 本文件快照已同步
- [ ] agent 记忆已更新，遗留事项移出/标记
- [ ] 需要重启的服务已按规范重启并 curl 验证

---

## 7. 当前遗留与待办

- **已解决**：顶部说明文字已删、「去航线查询添加」按钮保留为任务入口（ghost 文字可见性已修复）；无需再确认。
- **规则近似值**：春运区间（02-02~03-13）为 2026 农历近似换算；五一/暑运/十一为法定±1 天，航季外不影响当前选择。
- **自扫（已跑完）**：`sync_from_price_api.py --supervised --interval 60` 已完成退出，1298 任务 done 1234 / failed 64（进度文件 updated 2026-09-06 11:01，输出 `/tmp/autoscan.log`）；watchdog `progress_reporter.py` 仍在跑（last_node=9）。
  - **empty 航线已修复**（2026-09-06）：empty 查询视为疑似无航线，试一次即入忽略清单（`data/sediment/autoscan_ignored_routes.json`），不再反复重试；网络/解析失败保留在 `autoscan_failed_routes.json`。
  - **待用户拍板**：是否处理 failed 64 条（多为 BAR→HAK 等偏门航线，可能是航线不存在或接口偶发失败），可重跑自扫脚本只补 failed，或接受现状。57 条疑似失效航线的分析见根目录 `疑似失效航线.md`（未入库，用户放置）。
- **优惠价结论（B4，已确认非 bug）**：PLUS 档只有部分航班有会员专享价（如 HAK→PEK normal 3-4 航班、plus 仅 1-2 航班），接口数据如此；「优惠价」列为空属正常。
- **实时查价防风控**：手动查价 `price_query.min_interval` 当前 30s，连续点击会提示「过于频繁」（前端频控锁 + 后端 429 双保险）；daemon 直连查价也按同一配置在每个真实请求前排队，同一轮缓存复用不重复等待。官方 429、5xx、其他 HTTP 错误和网络异常在运行日志中分开记录。
  - **基础事实自动固化（第 13 轮）**：web_api、daemon、自扫成功后调用 `scripts/sedimentation/apply_observations.py`；只更新已有底表航班的 dep/arr time、origin/dest terminal、stop，未知航班不自动新增，价格/tiers/cabins/seats 不入底表。
  - **HNA666 底表同步（第 14 轮）**：`update.py --hna-only` 拉取 `HNA666-flight-map` 后按日期覆盖重建；新 HNA 日期覆盖旧日期交集，未覆盖历史日期保留，`schedule_variants` 解决同航班分批日期对应不同起降时刻的问题；重建后用 `apply_observations.py --no-version` 回填稳定观测，再追加一次同步版本记录。
- **未入库文档（用户放置/上一轮产出，未 git add）**：`交接恢复稿_2026-09-05.md`（一次性恢复稿，内容已过期，以 AGENT_HANDOFF 为准）、`疑似失效航线.md`（自扫疑似失效航线分析）。需要入库或删除由用户决定。
- **待用户拍板（GitHub）**：已建仓并推送（origin=shrekcg/hnair-fare-hawk），本地与远端同步；后续迭代记得 `git push`。

---

## 8. 接手提示词

> 完整可复制的接手提示词在独立文件 **`handoff_prompt.md`**（含【粘贴开始】…【粘贴结束】标记，直接整段粘贴给新 agent 即可）。
> 用法：让新 agent 先读 `handoff_prompt.md` 并按其执行；本文件与它保持同步，改动时两边一起改。
