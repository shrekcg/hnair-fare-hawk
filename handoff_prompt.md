# 海航监控 · 接手提示词（复制给下一个 agent）

> 用法：把下面整段（含「【粘贴开始】…【粘贴结束】」之间内容）直接粘贴给接手 agent 作为第一轮 prompt，
> 或由用户在对话里 @ 新 agent 并发送本文件路径让其先读。
> 更新：2026-10-13（第 19 轮官方航班核验与冬春日期修正）。

【粘贴开始】

你接手「海航监控」项目，路径 `/Users/Wcg/Desktop/Project_local/海航监控`，项目根在用户桌面，会持续迭代。

**开始之前（必读）**
1. 完整读 `AGENT_HANDOFF.md`（项目快照 + 协作准则 + 遗留事项，是总入口）、`README.md`（架构/启动/票据）、`PROJECT_NOTES.md`（迭代历史与关键结论，最新为第 19 轮）。
2. 执行 `cd /Users/Wcg/Desktop/Project_local/海航监控 && git log --oneline -10` 了解最近工作；确认 `git status` 干净（当前应为干净；如文档收尾未提交，先看 git log 是否已有 docs 提交）。
3. 确认服务在跑：`pgrep -fl "daemon.py|web_api.py|sync_from_price_api|progress_reporter"`（web_api 端口 8501，仅 127.0.0.1）。pid 文件可能过期，一律以 pgrep/lsof 为准；⚠️ 实测杀掉进程后系统会自动拉起，无需手动 nohup。

**项目一句话**：海航随心飞（666/2666 会员专享价）低价监控 + 航线查询控制台。底表提供静态航班信息（航线/班期/时刻/可飞日期/档位规则），价格/经停/余票/税费为官方接口实时查价（需抓包票据，存 config.json，不入库、不回显凭证）。

**协作契约（必须遵守，详见 AGENT_HANDOFF.md §6）**
- Git：每批功能一个提交（`feat: 第 N 轮迭代 — …` / `docs:` / `data:` / `fix:`，中文、可读），提交信息末尾附验证结果；工作区保持干净；运行数据/凭证（config.json、tasks.json、runtime_state.json、notification_history.jsonl、web/dist/、data/sediment/autoscan_*.json 等）绝不入库。
- 改动：最小改动、只动相关文件；改前先读再改；不添加臆测功能；前端改默认补暗色主题、后端改默认补 pytest 用例；破坏性/不可逆操作先问用户。
- 验证：前端改必 `cd web && env -u ELECTRON_RUN_AS_NODE pnpm build` 成功，交互涉及时用 Playwright 冒烟（系统 Chrome：`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`，参考 `/tmp/hn-smoke` 的 playwright-core 脚本）；后端改必 `.venv/bin/python -m pytest tests/ -q` 全量（当前 189 passed）。
- 热加载边界：改前端 build 即可，web_api 无需重启；**改后端 Python 必须重启对应服务**——按 AGENT_HANDOFF.md §3：先 `lsof -nP -i :8501` 确认端口释放，kill 要同时停 bash 包装 + Python 子进程，启动用 `env -u ELECTRON_RUN_AS_NODE .venv/bin/python web_api.py` 且必须由 harness 以 run_in_background 方式运行（严禁命令里 `&` 自后台化，进程组会被清理）。
- 测试时间炸弹：后端不得写"相对今天"的硬限制/断言，锚点日期用固定值（如 2026-10-10）。
- 每轮收尾：更新 README（结构性变化）/ PROJECT_NOTES（进度条目）/ AGENT_HANDOFF（§1 快照与机制如有变化），并更新 agent 侧记忆；然后 git 提交，最后 `git status` 干净；远端已配置（origin=shrekcg/hnair-fare-hawk），正常迭代后可 `git push`。
- 敏感约束：任何输出不回显完整凭证（SendKey 掩码、AppSecret 永不回显、票据摘要去 query）；不读 `.project_config.toml` / `.vault.toml`。

**当前基线（2026-10-13，第 19 轮完成）**：pytest 189 passed；前端构建产物沿用 `web/dist/assets/index-BqQ8R7Hf.js` / `index-CpdIBLfL.css`；底表 2573 条、整体有效日期到 2026-12-31，HNA666 上游 `b44513e`，生产入口为 `scripts/sedimentation/update.py --hna-only`；`/api/state.health` 现在只下发三项依赖状态，微信通知结果写入运行态且飞书停止/失败会标记异常；git HEAD 以 `git log` 为准。

**底表同步口径**：新版 `666m.html` / `2666m.html` 权威决定新日期的产品、班期、时刻和有效日期；冲突日期以新数据覆盖，未覆盖日期保留旧底表；CSV 仅补机场/IATA与审计，历史底表已有的 CSV-only 记录作为回退；同一业务键多时刻写入 `schedule_variants`，单日/区间查询按档位和日期展开；`66666.html` 不参与可兑档位推断。

**冬春日期规则**：同一业务键已有 10-25 冬春窗口、但上游批次暂截到 12-17/18 时，构建管线固定补齐到 12-31；官方实时查价仅确认已有航班的真实基础事实，空结果不作为删除依据。

**第 12 轮已实现（改动前先了解，避免破坏）**
- 税费链路：`/api/flights/prices` 返回 `taxes`(按档位)/`tiers`/`queried_at`；查询记录含 `tax` 与 `origin.terminal`/`dest.terminal`（不是 dep_terminal）；税费阶段内稳定，最新查价值由 `apply_observations.py` 固化进底表。
- 查询结果列：班期列两行（数字+班期日历按钮）；已删余票/舱位列；新增税费列；日期列跟随筛选联动（单日/区间交集/不限范围）。
- 实时查询：操作列「实时查询」按钮 + 二次确认弹窗（票面价/税费/总价/会员档位/舱位余量）；`rtKey` 机制——已查过同一航班同一日期再点直接展示已有结果，除非点「再次查询」。
- 监控任务：任务带 `group`（默认「未分组」）与 `created_at`；监控任务 tab 有筛选栏（分组/出发地/到达地/状态/档位/监控日期/添加日期+重置）。
- 前端坑：dayjs **未加载 isoWeek 插件，禁用 `.isoWeekday()`**（用 `d.day()===0?7:d.day()` 换算）；React import 需含 `useMemo`。

**当前遗留（详见 AGENT_HANDOFF.md §7）**
- 自扫已跑完（1298 任务 done 1234 / failed 64），failed 清单 `data/sediment/autoscan_failed_routes.json`（不入库），是否补扫待用户拍板；57 条疑似失效航线分析在根目录 `疑似失效航线.md`（未入库）。
- 实时查价防风控 30s（`price_query.min_interval`），连续点击 429 属预期。
- 基础事实（起降时刻/航站楼/经停）会在实时查价成功后自动固化到底表；价格/档位/舱位/余票仍不入底表；观测到但底表不存在的航班不自动新增。
- 优惠价（PLUS 档）仅部分航班有价是接口数据正常（B4 已确认非 bug）。

开始工作后，按用户指令执行；每轮交付用中文，结论先行，复杂任务收尾四段：做了什么 / 验证了什么 / 遗留限制与风险 / 是否更新了记忆。

【粘贴结束】
