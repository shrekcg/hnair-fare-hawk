# 海航监控 · 项目说明与开发约定

> 本文件是本项目（`/Users/Wcg/Desktop/Project_local/海航监控`）的常驻说明，任何 agent 接手前先读我。
> 更新时间：2026-10-14

## 当前迭代（2026-10-14，第 22 轮）

- [x] **查价错误分类与 daemon 逐请求节流**：官方接口返回 HTTP 429 记为 `rate_limited`，500/502/503/504 记为 `gateway`，其他非 200 记为 `http_error`，网络异常仍记为 `network`；daemon 每次真实请求（含签名回退）按当前 `price_query.min_interval=30s` 排队，同一轮查询缓存复用不重复等待；自扫统计同步保留独立失败类别，避免把限流误计为空航班。验证：`.venv/bin/python -m pytest tests/ -q` → 191 passed；服务重载与 `/api/state` 冒烟通过。

- [x] **失败任务复核与底表补全**：对上一轮 20 个无目标任务按 31 秒频控重新查价，4 条首轮重试命中，2 条残留网络状态再重试后又命中 1 条，最终确认 `8L9517`、`8L9568`、`8L9988`、`9H6018`、`9H8398` 五个航班号；`8L9831` 网络恢复后仍为空，另外 14 条为接口正常但无目标/返回其他航班。补齐 `8L9517` 冬春经停变体时刻、`8L9568` 10-25～12-31 冬春变体、`9H6018` 经停变体时刻，已有正确记录不重复改动；重试明细见 `data/sediment/reports/excel_official_validation_20261013_retry.json`。
- [x] **本轮运行验收**：底表仍为 2574 条；web_api / daemon 已重载；`8L9517`、`8L9568`、`8L9988`、`9H6018`、`9H8398` 指定日期查询均返回正确的直飞/经停和时刻；`.venv/bin/python -m pytest tests/ -q` → 189 passed。

- [x] **Excel 全量差异的官方交叉核验与底表校正**：以附加冬春 Excel 的 90 个差异键 / 83 条航线为审计范围，按 31 秒间隔完成 84 个新官方查价任务，复用 2 条已有官方观测，并补查 3 个上海机场代码差异；64 个新任务有目标命中，20 个无目标任务（其中 7 个含网络失败）保留为未证实，不据此删除航线。共获得 69 个目标航段、59 个航班号的官方稳定事实，写回已有记录的时刻 / 航站楼 / 经停和冬春变体；新增 `9H6009 西安→哈尔滨` 2026-10-25～12-31 两档记录。核验明细见 `data/sediment/reports/excel_official_validation_20261013.json`。
- [x] **底表校正后状态**：`flights_normalized.json` 2574 条，整体有效日期 `2026-09-01`～`2026-12-31`，来源 `both=1470` / `hna=1053` / `csv=50` / `official=1`，产品分布 `666/2666=1796`、`2666=778`，产品冲突 0。Excel 的 666/2666 归属差异没有机械覆盖到底表，继续遵守“666 包含 2666、2666 可单独存在”的档位语义；价格 / 余票 / 会员档位仍只在观测快照中保存。
- [x] **机场标签差异收口**：官方接口确认 `8L9665` 的目的地代码为 `JRJ`，Excel 的“瑞金”和底表已有“赣州”是同一机场标签；`8L9837` / `8L9887` 的上海查询分别验证了 `SHA` 与 `PVG` 机场口径，未把同城机场差异误改成两条重复航线。

- [x] **官方实时航班核验与底表修正（前一批）**：按 30 秒频控完成 4 条有效样本核验。8L9567 昆明→兰州在 2026-10-27 官方返回两档、20:00–22:20、直飞，补入 10-27～12-31；8L9606 重庆→西双版纳在 2026-10-25 官方返回两档、21:15–23:30，修正 10-25 后的 `schedule_variants`；9H8331 的官方 10-28 结果为 2666，底表已有对应变体；8L9665 的官方目的地 IATA 为 JRJ，Excel 的“瑞金”和底表“赣州”是同一机场标签差异。无价格结果的 8L9515 未据此判定为不存在。
- [x] **冬春放票窗口补齐（前一批）**：重建管线对已有 10-25 冬春窗口、但上游暂截到 12-17/18 的变体固定补齐到 2026-12-31；前一批底表 2573 条、整体有效日期 `2026-09-01`～`2026-12-31`，有 967 条记录因当批日期/官方变体修正发生变化，产品冲突仍为 0。
- [x] **更新后运行时验收**：本轮数据写回后已按规范重启 web_api / daemon；`/api/state.bottom_table` 返回 2574 条、最晚 2026-12-31；`8L9681`、新增 `9H6009`、`8L9837` 与 `8L9515` 指定日期查询均返回预期底表记录；`.venv/bin/python -m pytest tests/ -q` → 189 passed。

- [x] **底表可用范围卡片**：总览新增底表覆盖起止日期、有效航班记录数、最近更新、最近一次 HNA666 同步和来源策略；通过 `/api/state.bottom_table` 下发，不把最早/最晚日期误当成每条航线都可查。
- [x] **系统健康卡片收敛**：监控设置顶部只展示「监控链路」「查价票据」「微信 / 飞书通知」三项依赖；每项只给正常、待验证、异常或未配置状态，不主动触发海航请求，也不在卡片内提供修复操作。
- [x] **通知依赖健康结果**：飞书已配置但长连接失败/停止时标记异常；微信 Server 酱的手动测试和实际低价提醒结果写入忽略的 `runtime_state.json`，健康卡显示最近一次成功/失败，不保存消息正文或凭证。
- [x] **验证**：`.venv/bin/python -m pytest tests/ -q` → 188 passed；后端服务已按规范重启并通过 8501 `/api/state` 验证；前端本轮未改，沿用上一轮构建产物与 Chrome 冒烟结果。

- [x] **HNA666 底表权威同步**：当前上游 `HNA666-flight-map` 为 `b44513e`（提交标题 v1010，数据页 v1009）；新版 `666m.html` / `2666m.html` 已接入，旧 `*fms.html` 仅兼容回退。
- [x] **按日期覆盖合并**：新 HNA666 数据只覆盖同一业务键的日期交集，未覆盖的旧日期继续保留；CSV 仅补机场/IATA 与审计，历史底表已有的 CSV-only 记录作为回退；`66666.html` 不参与可兑档位推断。
- [x] **多时刻兼容**：同一航班号+城市键的分批时刻写入 `schedule_variants`；后端单日/区间查询按档位和日期选择并展开正确时刻。
- [x] **稳定观测回填**：重建后继续回填已有经停、航站楼、起降时刻、税费观测；价格/档位/舱位/余票仍不进入底表。
- [x] **验证**：本轮同步后 `.venv/bin/python -m pytest tests/ -q` → 188 passed；8501 HTTP 冒烟通过，深圳→上海 2026-12-18 返回 3 条；前端本轮未改，未重复 build。

## 历史迭代（2026-09-06，第 13 轮）

- [x] **基础航班事实自动固化**：实时查价、daemon 监控和官方自扫成功后，自动把观测中的起降时刻、出发/到达航站楼、经停类型与经停明细更新到底表；只匹配已有底表航班，不自动新增观测到但底表不存在的航班。
- [x] **动态字段隔离**：价格、会员档位、舱位和余票继续只保留在 `observations.json` 的 `price_snapshot`，不写入 `flights_normalized.json`；税费沿用既有阶段稳定规则。
- [x] **历史观测回填**：已将现有观测回填 1424 条底表记录，生成底表快照 `data/sediment/snapshots/flights_normalized_20260906T163223.json`；全量匹配记录的基础字段差异复核为 0。
- [x] **深圳→上海核对**：Y87565、Y87578、Y87587 三班均已有底表基础信息；9 月 10 日价格是否存在仍由实时 PLUS/普通接口返回决定，不由底表补造。

## 一、这是什么

海航低价机票监控 + 航班数据校正工具（最初基于上游 `hna-low-fare-monitor` Skill 包，
GitHub: huiMiluMilu/hna-hna-low-fare-monitor-skill-shihui，现已大幅自研迭代）。

- 前端：React 18 + AntD 5（`web/`，Vite 构建），由 `web_api.py`（标准库 HTTP API，
  绑定 127.0.0.1:8501）托管页面 + API。
- 后端：`daemon.py` 常驻循环——定时抓价、命中阈值推微信（Server酱）/ 飞书。
- 数据：`data/sediment/flights_normalized.json` 正式底表（航线/班期/档位以
  海航随心飞基线为准），第三方校正与全量自扫只更新时刻/航站楼/经停等基础事实。
- 只读查询与提醒，**不**自动购票/锁票/付款。

## 二、目录与关键文件

```
海航监控/
├── web/                    # React + AntD 前端源码（pnpm，构建产物 web/dist）
├── web_api.py              # 轻量 Web API（127.0.0.1:8501，托管页面+API）
├── daemon.py               # 后端常驻抓价循环
├── app.py                  # Streamlit 旧前端（保留读写逻辑供 web_api 复用，非主入口）
├── backend/
│   ├── fetcher.py          # 官方查价（_make_hnair_sign 签名逆向后已对齐线上）
│   ├── notifier.py         # 微信 Server酱 + 飞书推送
│   ├── channels.py         # 多通道通知（企业微信/钉钉/Bark/ntfy/飞书 + 加急 + 通知历史）
│   ├── feishu_ws.py        # 飞书长连接事件接收（卡片回调确认闭环）
│   ├── observations.py     # 观测库（record_fares）
│   ├── sediment.py         # 底表加载（load_records）
│   ├── third_party.py      # 第三方校正（校验/匹配/diff/应用）
│   └── adapters/           # 外部平台请求骨架（juhe.py 待 key 校准）
├── scripts/sedimentation/
│   ├── sync_third_party.py       # 第三方校正预览/合入（--preview/--apply + 快照）
│   ├── sync_from_price_api.py    # 免费全量自扫（60s 间隔、断点续传、--supervised）
│   └── apply_observations.py     # 观测固化进底表
├── data/sediment/
│   ├── flights_normalized.json    # 正式底表
│   ├── tier_block_rules.json      # 档位×日期屏蔽规则（666/2666 条款，单一事实源，meta 下发前端）
│   ├── observations.json          # 自扫观测（dict，key=航班号|城市|城市）
│   ├── sync_from_price_api_progress.json  # 自扫进度（done/failed/total）
│   ├── third_party/               # 第三方校正数据 + README
│   └── snapshots/ versions.json   # 合入快照与版本记录
├── tests/                  # pytest（当前 181 个）
├── city_codes.py           # 城市→三字码
├── start_all.sh / stop_all.sh
├── requirements.txt
├── .gitignore              # 已排除 config.json / tasks.json / runtime_state.json / run_log.txt / .venv / notification_history.jsonl
├── README.md               # 项目简介与快速使用
└── docs/notify_channels_guide.md   # 消息通知配置指南（企微/飞书/钉钉/Bark/ntfy）
```

**敏感文件（不入 git）**：`config.json`（含 cURL 凭证模板、SendKey、飞书 App Secret）、`tasks.json`、`runtime_state.json`、`run_log.txt`、`.env`。

## 三、git 约定（多 agent 协作）

- 仓库已 `git init`，全局身份：`晨光 <chenguang_wu@lebo.cn>`。
- 提交纪律：
  1. **绝不提交** `config.json`、`tasks.json`、`runtime_state.json`、`run_log.txt`、`.env`、任何含 Cookie/token/SendKey 的文件（.gitignore 已兜底）。
  2. 每个功能/修复一个提交，信息写清楚「改了什么、为什么」。
  3. 改代码前先 `git status` / `git log` 看别人是否已动过；改完跑 `pytest` 再提交。
- 其他 agent 在本目录开发时同样遵守上述纪律。

## 四、日常启动方式

```bash
cd /Users/Wcg/Desktop/Project_local/海航监控
# 一键启动双进程（Web 已绑定 127.0.0.1，仅本机可访问；前端产物缺失会自动构建）
./start_all.sh
# 停止
./stop_all.sh
```

手动启动（通常不需要）：
```bash
# Web 控制台（React 页面 + API，绑定 127.0.0.1:8501）
env -u ELECTRON_RUN_AS_NODE .venv/bin/python web_api.py
# 后端抓价
env -u ELECTRON_RUN_AS_NODE .venv/bin/python daemon.py
```

- 页面：http://127.0.0.1:8501（**仅本机可访问**，局域网已不可见）
- 由 PenguinHarness 托管时用 run_in_background 双进程常驻（daemon + web_api），
  不使用 nohup 脚本；重启 web_api 前先 `lsof -nP -i :8501` 确认端口释放。
- 注意：exec_command 环境带 `ELECTRON_RUN_AS_NODE` 会破坏 Electron 相关进程，
  长驻启动一律 `env -u` 去掉。

## 五、当前进度（2026-09-02）

- [x] 安装到本目录（venv、依赖、7/7 测试）
- [x] git 初始化 + 首次提交
- [x] 双进程启动验证（页面 200、daemon 存活）
- [x] 审阅记录落盘（当时存 REVISION_NOTES.md，2026-09-03 文档清理时已删）
- [x] 用户提供 PLUS 抓包 cURL 并导入（`.private/requests/hna-plus.txt`，config.json plus_curl）
- [x] 绑定 Server酱 SendKey（用户已收到测试消息）
- [x] **端到端验收通过**：PLUS 端点修正后 daemon 抓到 JD5290/HU7397 各 199 元 → 命中阈值 → 微信已推送（15:20，2 条低价提醒 + 1 条链路验证）
- [x] **优化批次1 已上线（提交 67086af）**：安全绑定 127.0.0.1、日志/历史轮转、任务级错峰、凭证失败退避、结果分类、价格历史、自适应轮询、可选代理、页面任务启停开关（12/12 测试）
- [ ] （可选）用户补抓「普通票价」cURL 并导入，开通普通票价监控（代码路径已完整：URL 两个入口、任务页「普通票价」选项、fare_type 分发都在；但无 normal_curl 时走静态模板+本地重签，实测 E00001 验签错误，见下方关键结论 4）
- [x] **签名算法逆向完成（未提交 → 已提交）**：官方 `_makeSign` = HMAC-SHA1(hna 头 + query 值 + payload 标量值 + certificateHash, hardCode)，本地 `_make_hnair_sign` 已对齐；离线复刻逐字符一致，在线双跑同航班同价格；`sign_refresh` 开关默认关闭，失败自动回退原签名（16/16 测试）
- [x] **控制台 UI 重构**：Streamlit → React+AntD（`web/` + `web_api.py` 8501），日期区间监控、票据管理、通知渠道（微信/飞书）、任务启停、历史日志（2026-09-02）
- [x] **防风控三层机制（2026-09-03）**：实时查价开关 `price_query`（enabled + min_interval 默认 8s）；HTTP 429 节流退避；前端频控锁。config.json 当前 `price_query={enabled: true, min_interval: 8}`
- [x] **第三方校正管线（2026-09-03）**：`backend/third_party.py` + `scripts/sedimentation/sync_third_party.py`（--preview/--apply + 快照）+ `tests/test_third_party.py`；只校正 dep/arr_time、terminal、stops；已调研渠道结论见下方「第三方渠道调研」
- [x] **免费全量自扫脚本（2026-09-03，两轮迭代完成并验证）**：`scripts/sedimentation/sync_from_price_api.py` 用官方查价接口按「航线+日期」整批免费扫表；默认 60s 保守间隔（拒绝 <10s）；失败任务（network/parse/error）**不标记 done**，进入 failed 集合后续轮自动重试；每条任务完成立即落盘；`--supervised` 无人值守（一轮跑完等待 60s 自动下一轮，连续 3 轮零进展通知并退出防凭证过期空转）；`--max-fail` 单轮连续失败暂停阈值（默认 6）；完成/暂停/中断三路径都会推微信+飞书通知（--no-notify 关闭）。底表 1733 条 → 1298 个查询任务；进度文件 `data/sediment/sync_from_price_api_progress.json` 结构 `{done, failed, total, updated_at}`；实测 normal 档覆盖最全（plus 只含会员价会 miss）；当前已完成 5 个任务，观测库 7 条（验证：133 测试通过 + dry-run + 真实 limit 1 成功写入观测）
- [x] **文档清理（2026-09-03）**：删除过时交接/历史文档（START_HERE、CHANGES_AND_USAGE、REVISION_NOTES、docs/QUICK_START_WITH_AI、WECHAT_NOTIFICATION_SETUP、ui_design_spec、消息通知渠道调研、docs/images、docs/feishu_notify_guide.md、ddg_auth.html、*.bak）；通知配置统一收拢到 `docs/notify_channels_guide.md`；README 重写为 React 现状；本文件同步目录与进度
- [x] **多通道通知 + 飞书闭环（2026-09-03）**：`backend/channels.py` 统一企业微信/钉钉/Bark/ntfy/飞书 + 加急路由（important 加急默认开，critical 强制全渠道并写 `notification_history.jsonl`）；`backend/feishu_ws.py` 飞书长连接事件接收（lark-oapi ws.Client，卡片回调确认闭环，状态机记录卡片/确认到 runtime_state.json）；前端「通知设置」重构为渠道卡片 + 全局加急开关 + 飞书配置/长连接状态/测试/确认卡片 + 通知历史 + 飞书回执表；API：`/api/notify/save`、`/api/notify/test`、`/api/feishu/callback`。真实自测：飞书卡片发送成功、模拟回调后卡片更新、长连接真实连上；**遗留（已解决 2026-09-04）**：加急权限 `im:message.urgent` 已由用户在开放平台开通并发布版本，加急现可正常发送（此前失败 code=99991672 消息可发、不阻断）
- [x] **余票/舱位监控（2026-09-03）**：fetcher `_extract_seat_info` 按 bookingClass 去重取最大 qty（status "A"→qty>=10）；任务转监控/新增支持 `min_seats`（至少 N 张才触发，默认 1=旧行为）与 `cabins` 舱位白名单；daemon `_task_seat_ok` 按白名单舱位 qty 和或总余票判断；「实时查询」返回 `seats:{normal:{}, plus:{}}`；前端余票/舱位列（plus 优先）、批转弹窗「至少 N 张」+舱位白名单、任务表「余票条件」列；测试 169 通过
- [x] **第 6 轮迭代 + UI 对齐（2026-09-03 深夜，测试 170）**：
  - 批转任务合并语义改「**航线+航班号+起降时刻**」分组——同日多个起飞时间的航班各自成独立任务，仅同航班号且起降时刻相同才合并日期；daemon 加 queried 查询缓存 + flight_no 过滤 + history_seen 去重。
  - 通知渠道六卡**等高同构**（ChannelCard：状态行 `.channel-status` + 操作区 + 测试结果占位 `.channel-result`，无提示也占位）；标题简化（飞书/企业微信/钉钉）；去掉外层「重要/阻断告警默认加急」Tag（加急固定开启）；测试结果 per-card 不串扰（告别全局 testMsg）；通知历史与飞书回执独立成块可滚动；历史日志去掉价格查询历史；每卡标题旁「?」教学（hover 可关闭）。
  - 监控任务**多日期行收敛**：日期行最多显示前 3 个日期 + 「+N」（真实任务 HU7851 52 天 / Y87569 50 天），鼠标悬停 Tooltip 查看全部日期；航线列固定 width 320——原实现日期 Tag 平铺会让 flex-wrap 的 max-content 把列撑到整行一字排开的宽度，横向滚很久。
  - 航线查询卡片去掉右上角「底表 N 条 · 航季…」底标（同时移除 flightMeta 请求）。
  - 前端 UI 关键坑备忘：ChannelCard 无条件 `fields.some()`，微信/飞书卡无 fields → 全站白屏（`Cannot read properties of undefined (reading 'some')`），已给 `fields = []` 默认值。
- [x] **第 7 轮迭代 + 档位×日期真实规则底表化（2026-09-04，测试 180，提交 96844a9）**：
  - 前端第 5 批 6 项：去批转弹窗 Alert；航线查询「冻结查询列」默认关；任务列表航线列 320→520、日期行单行最多 4 个 Tag +「+N」悬停看全部；操作列 250→190（Switch 改小 Button + icon-only 编辑/删除）；监控频率卡去掉「实时查价」对比说明。
  - 日夜间隔确认（用户已确认）：config.json `polling`（day 90-240s / night 300-600s）+ scheduler.py 按时段随机取整秒（07-23 日间、23-07 夜间）；daemon 自适应（有价→减半保底 min，无价→×1.5 封顶 night_max*2）。
  - **档位×日期真实规则**（搜狗公众号「666元海航随心飞」条款 × 参考资料/sxfroute 交叉验证，推翻旧中秋猜测）：666 元版屏蔽**春运/五一/暑运/十一**，2666 元版仅屏蔽**春运/暑运**；区间定义：春节=农历腊月十五~正月廿五、五一=法定假期及前后各一天、暑运=7/1~8/31、十一=国庆法定假期及前后各一天（2026 换算 09-30~10-09，与 sxfroute 常量一致）；**中秋 9/25~9/27 不在真实规则内**；2026 秋航季（9/1~10/24）内 666 生效区间只有十一。
  - **底表实装**：新建 `data/sediment/tier_block_rules.json`（单一事实源：source/notes/tiers，含 label 与 blocks）；`backend/sediment.py` 新增 `tier_block_rules()`（懒加载缓存）/`tier_blocks()`/`product_tiers()`/`date_in_blocks()`/`range_fully_in_blocks()`/`blocked_by_tier()`；`meta()` 下发 `tier_block_rules`；`query()` 指定档位 + 日期/区间落在屏蔽区间内**直接返回空**（666 国庆区间 0 条、2666 不受影响；区间部分重叠保留原始语义由前端收窄）。
  - 前端：常量改名 `DEFAULT_TIER_BLOCK_RULES`（镜像同份规则兜底，build 时嵌入）；App 根拉 `/api/flights/meta` 归一后传给 Tasks/FlightQuery；批转/编辑弹窗日期池随「档位条件」Select 联动收窄、已选被禁日期自动剔除（666 档选不到 09-30~10-09）。
  - **验收锚点调整**：原锚点 `海口+666+2026-10-03` 落在国庆屏蔽区间内（按真实规则该档该日不可兑），移到屏蔽区间外的周六 **2026-10-10**（双向 102 条，仍 100~120）；`test_query_from_to_direction` 同步换日。
  - 其他：`notification_history.jsonl` 运行数据入 .gitignore；git 一次性提交 `96844a9`（17 文件 1684 insertions），工作区干净。
  - 验证：pytest 180 passed、pnpm build OK（dist/index-B52nWOjl.js）、web_api 重启后 meta 下发规则 + 查询屏蔽 + 页面 200 全过。
- [x] **第 8 轮迭代（2026-09-04，纯前端，测试 180）**：
  - 排查「产品档位多了一个 3666」：航线查询搜索表单档位 Select 内联 options 有手误残留 `{label:'3666', value:'3666'}`（真实可兑档位只有 666/2666），已删除。
  - **日期限制「只能查/显示当天及以后」**（今天的日期不允许选早于今天）：航线查询单日/区间选择器加 `disabledDate` 禁过去；班期日历新增「已过期」状态——过去日期灰底 + not-allowed、无 ✓、tooltip「已过期（仅可查看当天及以后）」，图例新增灰点（`.cal-cell-past` / `.cal-dot-past`，含暗色主题）；批转弹窗日期池（openBatch 生成 + 档位条件 onChange 重算）与编辑弹窗日期池（dateOptions + 联动 useEffect + editRow 兜底池）统一按 `todayStr` 过滤过去日期。后端 `query()` 不加强制，避免测试随真实日期推移挂掉（限制全在前端入口）。
  - 去掉监控任务列表头部说明文字「15 秒自动刷新 · 同一航班多个监控日期已合并；不同航班分别成条」，「去航线查询添加」按钮保留。
  - 验证：pnpm build OK（dist/index-BunzIT-l.js，产物中 3666 出现 0 次、含「已过期」文案）、pytest 180 passed（后端未动）、运行中 web_api 直接服务新产物无需重启。git 提交见提交记录。
- [x] **第 9 轮迭代（2026-09-04，航线雷达台视觉优化）**：
  - 顶部双层白色导航合并为紧凑 command bar，保留六个 tab 常驻挂载与原有导航行为；新增「航线雷达台」品牌副标与运行状态。
  - 总览新增深海墨监控状态带，统计卡和低价命中区块重排；任务/总览航线字段复用航段状态线；统一面板、表格、控件、标签和日志的颜色/边框/间距层级。
  - 新增航线雷达台浅色/暗色 token，主题默认跟随系统偏好并支持顶栏手动切换；暗色同步 AntD darkAlgorithm；补齐键盘 focus、reduced-motion、移动端导航/表格横向滚动/表单堆叠。
  - 未改 API、业务规则、查价频控、通知/票据脱敏、日期/档位/余票逻辑；未新增依赖，运行中 web_api 直接服务新前端产物，无需重启。
  - 验证：pnpm build OK（dist/index-DEzNlizm.js / index-B3yj8J2O.css）；git diff --check OK；既有 Playwright 冒烟全部通过；主题切换与暗色空表格/状态带专项检查通过。提交见 Git 历史。
- [x] **第 10 轮迭代（2026-09-04，观测库价格快照 + 自扫进度飞书汇报）**：
  - **观测库新增价格快照**：`backend/observations.py` 的 `record()`/`record_fares()` 从查价响应中提取价格/会员档位(tiers)/舱位(cabins)/余票(seats)，以 `price_snapshot` 子对象落 `data/sediment/observations.json`，带 `queried_at` 时效值（查询发生时刻），每次新查询有内容即覆盖更新；无价格时保留旧快照不清空。**价格/余票仅作历史参考快照，绝不回写正式底表**（`apply_to_record` 仍只消费时刻/航站楼/经停）。已验证：端到端手动查价→record_fares→观测库出现 `HU7851|深圳|乌鲁木齐` 价格快照（price 2080、tiers [666,2666]、6 舱位、seats 45）。
  - **自扫进度飞书汇报 watchdog**：新增 `scripts/sedimentation/progress_reporter.py`，只读进度文件，跨过每 10% 节点（10%~90%）向飞书「鱼票通知」推送完成百分比/失败数/预计剩余时间；带断点（state 文件）不重复发、total 变化自动归零节点；100% 由自扫自身 notify_done 推送。启动后首条「进度汇报开启」已验证送达。
  - **评估结论（哪些实时字段适合落库）**：价格 ✅（相对稳定、历史参考价值大，核心目的）；会员档位 tiers ✅（666/2666，低价监控目标档位）；舱位 cabins ✅（与价格强关联，附存）；余票 seats ⚠️（**仅作带时效快照参考，无预测价值**，不作为依据）；折扣率/优惠价 ❌（接口当前未提取该字段，如需要后续扩展 fetcher）。
  - 运维：改动 `observations.py` 后按规范重启 web_api/daemon/自扫（自扫以 `--supervised --interval 60` 续扫，进度断点续传）；自扫输出改走 `/tmp/autoscan.log`（`-u` 无缓冲，便于观察）。
  - 验证：pytest 181 passed（新增 `test_record_fares_price_snapshot`）；web_api `/api/state` 冒烟 OK；端到端价格快照落库 OK。提交见 Git 历史。
- [x] **第 9 轮补遗·文字可读性修复（2026-09-04，纯前端 CSS）**：
  - 承接 Graphite Night 主题，修复两处对比度问题：①浅色主题总览深色状态带内正文误用深色 ink（对比约 1.2:1，几乎不可读）——新增 `--color-on-strong` / `--color-on-strong-muted` 语义 token，浅色主题下状态带文字、说明与面板按钮统一用亮色系；②暗色主题 antd `colorTextTertiary` 的 45% 白在 12px 辅助文字上偏暗——暗色下 `.ant-typography-secondary`、`.ant-statistic-title`、`.ant-empty-description` 统一走 `--color-muted`，统计卡/空状态/表内说明达到约 7.5:1。
  - 暗色菜单项由统一 primary 色改回 muted 默认 + 选中/hover primary，导航层级更清晰；浅色主题浅底文字对比恢复（正文约 13:1、次要约 7.5:1）。
  - 仅改 `web/src/styles.css`；未动业务/API/布局；验证：pnpm build OK（index-C3UEApjP.css / index-Bg0buQvw.js）、Playwright 浅色+暗色+移动端（390px）对比度采样与截图通过、移动端无页面横向溢出、console 0 错误；web_api 无需重启。提交见 Git 历史。
- [x] **浏览器评审 6 条反馈收尾（2026-09-04，纯前端）**：
  - ①总览状态带颜色过深：浅色主题 `--color-strong-surface` 调浅（#404B54），眉题改亮薄荷（新增 `--color-on-strong-accent`），暗色主题同步微调（#2A333C）；
  - ②浅色主题「去航线查询添加」等 ghost primary 按钮文字不可见：根因是全局 `.page .ant-btn-primary` 背景覆盖了 ghost 的透明底，改为 `:not(.ant-btn-background-ghost)` 限定实心主按钮 + 显式 ghost 规则；
  - ③抓包票据卡片布局重排：`更新票据` 上移到描述信息右侧同行，状态标签行紧跟其后，提示 Alert 统一 margin-top，内容未变；
  - ④航线查询「未选日期」提示支持关闭（`closable` + `onClose`），下次触发未选日期的查询时重新出现；
  - ⑤总览中间卡语义对齐：「近 24h 低价记录」→「低价命中记录」，描述改为命中目标价提醒条数（档位 666/2666，近 50 条样本）；
  - ⑥总览历史卡描述改为指向运行日志：「运行日志实时查询（最近 200 行），低价记录最近 50 条」。
  - 验证：pnpm build OK（index-CUdIpL5c.js / index-6perWR6R.css）、Playwright 浅色/暗色/移动端检查通过（面板色、ghost 文字、提示关闭后再现、卡片布局、无横向溢出、console 0 错误）。提交见 Git 历史。
- [x] **监控任务航线/起降时间加粗加深（2026-09-04，纯前端）**：
  - 监控任务表航线列：航班号 600→700、城市名加粗（继承 650）、起降时间 mono 400→650 且显式 `--color-ink`，突出数据重点；仅改该列，总览/查询其他表格不动；浅色/暗色同步生效。
  - 验证：pnpm build OK（index-BsaoFcvD.js）、Playwright 浅/暗实测字重 700/650 与颜色正确。提交见 Git 历史。
- [x] **第 12 轮迭代（2026-09-06，查询体验 + 监控任务管理大改造，测试 181）**：
  - **A1 观测库稳定字段固化进底表**：`backend/observations.py` 的 `record()`/`record_fares()` 透传 tax 存 `price_snapshot`；`apply_to_record` 覆盖 stop 并暴露 `tax`；`scripts/sedimentation/apply_observations.py` 固化时把 stop/tax 写回 `flights_normalized.json`（terminal 早已固化）。
  - **A2/A3 税费链路**：`backend/fetcher.py` fare 结果新增 `tax`（itinerary.taxPrice，查不到留空）；`/api/flights/prices` 返回 `taxes`（按档位 normal/plus）+ `tiers`（会员档位）+ `queried_at`；`/api/flights/query` 记录经观测覆盖后含 `tax` 与 `origin/dest.terminal`（注意字段名是 `origin.terminal` 而非 dep_terminal）；税费阶段内视为稳定，最新查价值写回底表，初始为空则赋值。
  - **B1/B3 查询结果列**：「班期」列改两行（第一行班期数字、第二行「班期日历」按钮）；删除「余票/舱位」列；新增「税费」列（优先实时税费 normal 档，否则底表 r.tax）；「日期」列跟随筛选：单日→单日（不在班期范围显示「不在可飞范围」）、区间→交集、不限→完整范围。
  - **B4 优惠价排查结论**：HAK→PEK normal 3-4 航班、plus 仅 1-2 航班有价——接口数据如此（仅部分航班有 PLUS 专享价），**非 bug**。
  - **C1/C2/C3 实时查询**：操作列「实时查询」按钮（单日直接用该日；区间/不限先选日期）+ 二次确认弹窗；详情表显示 档位/票面价/税费/总价/会员档位/舱位余量+舱位明细/查询时间；C3「已查过一次再点直接展示已有结果，除非点『再次查询』」由 `rtKey`（航班号|日期）机制实现，命中即保留 rtResult 否则重置。
  - **D1/D2/D3 监控任务分组**：任务新增 `group`（默认「未分组」，批量转监控 Select mode=tags 可自定义）与 `created_at`（组内最早）；`web_api._build_task_rows` 输出两字段；监控任务 tab 新增筛选栏（分组/出发地/到达地/状态/档位/监控日期/添加日期 + 重置）与「分组」「添加时间」列；`app.py` add_task/add_tasks_batch/update_tasks 支持 group，合并时 group 以本次为准。
  - **前端修复 4 个 bug**（冒烟发现）：`useMemo` 未 import 致全站白屏；`dayjs.isoWeekday()` 未加载插件致单日查询白屏（统一用 `d.day()===0?7:d.day()` 换算，**后续禁用 isoWeekday**）；`openBatch` 缺 async；theme 重复 Card key。
  - **运维变化**：实时查价防风控 `price_query.min_interval` 当前 30s（config.json），连续点击会 429 提示；杀旧进程后系统**自动拉起**新进程（无需手动 nohup 重启）。
  - 验证：pytest 181 passed；pnpm build OK（dist/index-DIj74-ul.js）；playwright-core+系统 Chrome 冒烟全过（表格列/班期两行/单日联动/实时查询详情/C3 已有结果/筛选栏，console 0 错误）。提交见 Git 历史。
- [x] **第 13 轮补丁（2026-09-06，纯前端）**：
  - 修复航线查询在「不限/区间」筛选下经停列和到达地「经」标识为空的问题：无实时查价结果时回退使用底表已固化的 `r.stop`，单日实时结果仍优先覆盖。
  - 未改变价格、税费、余票或实时查价行为；提示文案同步说明区间/不限仍展示底表基础事实。
  - 验证：`pnpm build` 成功；Playwright + 系统 Chrome 以深圳→上海检查「不限/区间」均显示直飞/经停标识，控制台无错误。

### 关键结论（2026-09-02 / 09-03 排查记录）

- [x] **视觉系统对齐「个人工作台 V0.4」（2026-09-04）**：

- [x] **项目开源化（2026-09-05）**：README 改为开源版（统一仓库名 `hnair-fare-hawk`，快速开始指向真实仓库名）、MIT LICENSE、assets/readme/ 截图与 hero/workflow SVG 入库；`config.example.json` 补全为完整开源模板（feishu / notify_channels / price_query / wechat 等，与 app.py DEFAULT_CONFIG 对齐）；源码硬编码凭证排查：票据走 config.json + HNA_* 环境变量兜底，web_api 凭证脱敏，git 历史无凭证提交。验证：pytest 181 passed（16s）。提交 `0b643c9`。**GitHub 已建仓并推送（2026-09-05 完成）**：origin=`https://github.com/shrekcg/hnair-fare-hawk.git`，本地 main 与 origin/main 同步。

1. **PLUS 抓包接口抓错了**：用户抓的是 `airCtLowFareSearch`（普通低价接口），对该接口 PLUS 查询恒返回 `0903 无航班`。
   **正确的 PLUS 端点固定为 `https://app.hnair.com/ticket/lfs/ffl/airLowFareSearch`**（fetcher 模板里原本就有），
   已在 `backend/fetcher.py` 的 `_build_request_profile` 中对 plus 强制使用该 URL（2026-09-02 提交）。
2. **签名算法已对齐线上（2026-09-02 解决）**：逆向 m.hnair.com 前端 bundle `app.ff7f308e1a.js` 拿到官方 `_makeSign`，
   本地重写 `_make_hnair_sign` 后重算签名与抓包逐字符一致；刷新 `common.stime=now` 重签被服务器接受（双跑：原签名 vs 重签均 200，同航班同价格）。
   因此现在可以安全地改 payload 字段（passenger/specialZone 等）再重签；旧结论「不要改动任何字段」仅适用于未开启签名对齐前的旧实现。
   - 算法：`message = 拼接(headers 中 "hna" 前缀值按字典序 + query 值按字典序(排除 hnairSign) + payload common∪data 标量值按字典序 + certificateHash 6093941774D84495A5D15D8F909CAA1E)`；
     `sign = HMAC-SHA1(message, hardCode 21047C596EAD45209346AE29F0350491).hexdigest().upper()`（实现见 `backend/fetcher.py::_make_hnair_sign`）。
3. **签名不覆盖 URL 路径（F3）**：签名验的是 query + headers + payload 要素，不含 path——所以换路径
   `/lfs/ffl/airLowFareSearch` → 200 正常、`/lfs/ffl/airCtLowFareSearch` → 404、`/lfs/airCtLowFareSearch` → 200 但无 PLUS 航班。手动 `"&".join(query)` 拼 URL 会破坏 token 编码，应始终用 `requests.post(params=...)` 自动编码。
4. **普通票价无 normal_curl 时不可用（F4）**：未配置 `normal_curl` 时走「静态模板 + 本地重签」会 `E00001 验签错误`；
   要跑普通票价监控必须由用户抓 `airLowFareSearch`（非 `ffl/`）的 cURL 导入。
5. **第三方渠道调研结论（2026-09-03 实测）**：
   - 高德 / 腾讯位置服务：**无航班相关 API**，不做候选；
   - 聚合数据 juhe.cn「航班动态」（ID 20）：页面标注**维护中**，市场里无其它国内航班接口；个人可注册但要实名 + 场景审核；
   - AviationStack：免费 100 次/月，实时航班状态为主、**国内覆盖弱**，适合验证管线不适合全量；
   - 飞常准（open.variflight.com）：**企业认证门槛高**，个人难申请。
   - 结论：第三方按次计费 + 覆盖差，不适合 1733 条全量校正，改走**官方查价接口免费自扫**（见进度）。
6. 抓包 cURL 含 token/hnairSign/cookie 等凭证，已暴露在聊天记录中；验收完成后建议用户重新抓取覆盖。

## 六、卡点处理约定

- 需要用户本人操作的事（官方登录/验证码/微信扫码/复制 SendKey）**不能由 agent 代办**，agent 负责给出步骤并协助排查。
- 凭证失效后：用户重新抓 cURL 覆盖本地文件 → 让 agent 重新导入并重启 daemon → 再验收。
  - 复制参考系统 token 词汇与组件语言（workbench comp theme.css，参考项目只读未改）：背景 #F6F8FB、白卡片、深蓝主色 #0054A6、次级 #5A6577、辅助 #8B96A8、状态色（绿 #2D9D5F / 琥珀 #B26E00 / 红 #D63939）、圆角 8/12、克制阴影、mono 数据字体、终端块 #0F1419、reduced-motion、强调式布局。
  - styles.css 重建主题变量：新增参考系统规范 token（bg/surface/primary/success/term-bg/radius/shadow 等），既有 color 系列全部改为别名指向参考值，浅/暗双主题同构（暗色为同一系统深色派生，主色 #5B9BD3），移除旧石墨绿 token。
  - 总览深色状态带改为「重点服务强调卡」（浅蓝渐变 + 深蓝雷达图标 + 胶囊眉题 + mono 元数据 127.0.0.1:8501 + 主操作按钮 + 呼吸状态点）；统计卡改「图标块（蓝/绿/灰）+ 大数字 + 标签」；Tag 状态色对齐参考色板；日志终端块改 #0F1419；AntD theme token 同步（主色/圆角 8/表头 #F1F4F9）；新增 Radar/Target 图标。
  - 验证：pnpm build OK（index-EoD038pb.js / index-BGCU1E9S.css）、Playwright 浅/暗实测（背景、强调卡渐变与边框、呼吸动画、统计卡图标色、mono 元数据、终端块、Tag 色、移动端 390px 无溢出、console 0 错误）。提交见 Git 历史。
