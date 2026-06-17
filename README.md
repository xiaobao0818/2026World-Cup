# 世界杯 AI 预测任务系统（Codex 运行版）

本目录不是软件项目，而是一套在 Codex 中每天执行的世界杯赛事研究、采集、预测、复盘体系。目标是让每场预测都基于可追溯数据、固定方法论和赛后反馈更新，而不是临场主观猜测。

## 核心原则

1. 数据先于判断：先采集赛程、阵容、球员状态、赔率、天气、场地、舆情、伤病、历史表现，再生成分析。
2. 概率先于结论：先输出胜平负概率、比分分布、总进球概率、爆冷概率，再写自然语言结论。
3. 大模型负责综合解释，不直接替代统计模型：Codex 用于检索、归档、提炼证据、解释变量、发现异常和生成报告。
4. 每场比赛必须复盘：预测命中与否不重要，重要的是记录偏差来源，让后续比赛权重更准。
5. 弱变量有上限：政治、经济、网络热度、媒体压力等因素可以进入报告，但不能无证据地大幅改变预测。

## 每天怎么运行

**当前版本：v2 统计模型**。方法论文档：`13_统计预测模型_v2.md`。参数存储在 `data/model/`。

每天在 Codex 中直接发送（复制 `prompts/每日任务启动提示.md` 中的完整提示）：

```text
运行世界杯每日预测任务，日期=YYYY-MM-DD。

请按 13_统计预测模型_v2.md 执行：
1. 采集昨日已赛比赛完整数据并复盘；
2. 按 v2 自进化公式更新球队 α/δ 参数和市场融合权重；
3. 对今日/未来比赛按 v2 公式计算：λ = 1.35 × exp(本队α + 对手δ + 主场因子 + Σfactor_log) → Dixon-Coles → 情景加权 → 市场贝叶斯融合 → Conformal 预测集合；
4. 把结论写入 reports/，同步用 AI 图片模型直接生成竖屏预测海报，追加结构化记录到 data/。
```

赛前首发公布后，再发送：

```text
运行世界杯首发后修正任务，比赛=球队A vs 球队B。
请读取首发、替补、伤病、赔率临场变化，重新输出胜平负概率、比分预测和风险变化。
```

赛后发送：

```text
运行世界杯赛后复盘任务，比赛=球队A vs 球队B。
请采集完整赛果、技术统计、xG、红黄牌、换人、伤病、赛后新闻，并复盘预测偏差。
```

## 目录说明

- `01_每日运行流程.md`：每天、赛前、首发后、赛后的固定执行流程。
- `02_预测方法论与权重.md`：[已替代] 旧版手工权重体系。
- `10_预测因子优化_v2.md`：[已替代] 旧版因子优化。
- `13_统计预测模型_v2.md`：**当前使用**的 v2 统计模型——α/δ 攻击防守分解 + Dixon-Coles + 因子乘数 + 情景分支 + 贝叶斯市场融合 + 自进化。
- `03_数据源与采集规范.md`：优先数据源、证据等级和采集字段。
- `04_比赛报告模板.md`：每场比赛的赛前预测报告模板。
- `05_赛后复盘模板.md`：赛后复盘模板。
- `06_档案字段规范.md`：球队、球员、教练、比赛、赔率、天气等档案字段。
- `07_影响因素全量清单与赛中更新规则.md`：全量变量检查、临场变量和赛后权重更新规则。
- `08_数据缺口与授权清单.md`：公开可采集数据、授权数据缺口和无授权替代方案。
- `09_最初因素覆盖审计.md`：你最初列出的全部因素覆盖状态和真实缺口。
- `10_预测因子优化_v2.md`：预测因子、权重和临场更新优化。
- `11_球员与历史公开数据采集进度.md`：当前已搜索采集的数据资产、覆盖范围和下一步补齐路线。
- `12_智能数据调用架构与首日重算规则.md`：数据调用分层、搜索增强协议、权重和首日重算规则。
- `data/prediction_ledger.csv`：每场预测的结构化台账。
- `data/match_observation_log.csv`：每天采集与观察日志。
- `data/current_opening_day_status.md`：开赛首日当前有效预测和下一步临场任务入口。
- `data/opening_day_predictions_2026-06-10.csv`：首日两场结构化预测。
- `data/opening_day_predictions_full_data_v3_2026-06-10.csv`：首日两场全数据重算v3预测。
- `data/opening_day_model_inputs_recomputed_2026-06-10.csv`：首日v3模型输入、市场概率、Poisson参数和最终修正。
- `data/opening_day_external_search_refresh_2026-06-10.csv`：首日最新搜索刷新结构化记录。
- `data/opening_day_data_call_audit_2026-06-10.csv`：最初因子与新增因子的实际数据调用审计。
- `data/opening_day_full_data_team_summary_2026-06-10.csv`：首日四队球员数据覆盖和聚合强度。
- `data/opening_day_full_data_key_player_summary_2026-06-10.csv`：首日关键球员近4年公开数据摘要。
- `data/opening_day_factor_matrix_2026-06-10.csv`：首日变量矩阵。
- `data/opening_day_key_player_triggers_2026-06-10.csv`：首日关键球员触发规则。
- `data/world_cup_2026_players_public_roster_guardian.csv`：48队1248名球员基础公开事实名单。
- `data/world_cup_2026_player_public_search_index.csv`：1248名球员多源公开搜索入口。
- `data/world_cup_2026_player_scores_transfermarkt_player_id_matches.csv`：世界杯名单到 Transfermarkt player_id 的高置信匹配。
- `data/world_cup_2026_players_transfermarkt_appearances_last4_matches.csv`：世界杯球员近4年 Transfermarkt 逐场出场记录。
- `data/world_cup_2026_players_transfermarkt_appearances_last4_aggregate.csv`：世界杯球员近4年 Transfermarkt 出场聚合。
- `data/world_cup_2026_players_transfermarkt_lineups_last4.csv`：世界杯球员近4年 Transfermarkt 首发/替补名单记录。
- `data/world_cup_2026_players_transfermarkt_lineups_last4_aggregate.csv`：世界杯球员近4年 Transfermarkt 阵容名单聚合。
- `data/world_cup_2026_players_transfermarkt_events_last4.csv`：世界杯球员近4年 Transfermarkt 事件角色记录。
- `data/world_cup_2026_players_transfermarkt_events_last4_aggregate.csv`：世界杯球员近4年 Transfermarkt 事件聚合。
- `data/world_cup_2026_player_fbref_transfermarkt_mapping_candidates.csv`：FBref/Transfermarkt 球员候选映射。
- `data/public_big5_fbref_kaggle_last4_core_all_players.csv`：近四季 Big5 公开球员赛季统计全表。
- `data/world_cup_2026_players_big5_fbref_kaggle_last4_core.csv`：世界杯名单匹配到的 Big5 近四季赛季统计明细。
- `data/world_cup_2026_players_big5_fbref_kaggle_last4_aggregate.csv`：世界杯名单匹配到的 Big5 近四季聚合统计。
- `data/world_cup_2026_player_data_coverage_status.csv`：1248名球员当前数据覆盖状态。
- `data/opening_day_104_players_public_roster.csv`：开赛首日四队104名球员基础名单。
- `data/opening_day_key_player_public_stats_2026-06-10.csv`：开赛首日关键球员公开统计摘要。
- `data/worldcup_2018_2022_match_index_statsbomb.csv`：2018/2022世界杯128场比赛索引。
- `data/worldcup_2018_2022_team_match_summary_statsbomb.csv`：2018/2022世界杯球队单场事件汇总。
- `data/worldcup_2018_2022_team_tournament_summary_statsbomb.csv`：2018/2022世界杯球队赛事汇总。
- `data/worldcup_2018_2022_player_match_summary_statsbomb.csv`：2018/2022世界杯球员单场事件汇总。
- `data/world_cup_2026_country_macro_worldbank_latest.csv`：48队国家经济背景快照，来自 World Bank。
- `profiles/`：球队、球员、教练档案目录。
- `reports/`：每日预测和赛后复盘 Markdown 输出目录。
- `posters/`：每场预测报告对应的竖屏海报输出目录。
- `reports/2026-06-10_流程与预测架构审计.md`：当前流程、数据调用和因子覆盖审计。
- `reports/2026-06-10_首日全数据重算预测_v3.md`：首日两场全数据重算预测。
- `raw/`：每天采集到的原始证据、网页摘要、API 摘要。
- `data/model/`：v2 统计模型参数——α/δ 分解、队名别名、因子乘数、Dixon-Coles ρ、Conformal 预测集合阈值、市场权重、情景跃迁参数和无泄漏验证结果。
- `tools/estimate_model_parameters.py`：重估 v2 参数、验证结果、市场融合权重、Conformal 阈值和队名别名。
- `tools/migrate_prediction_ledger_v2.py`：把旧 `prediction_ledger.csv` 扩展到 v2 审计字段，不删除旧行。
- `tools/bootstrap_calibration_from_ledger.py`：从已完赛台账启动 `calibration_updates.csv`，只回填概率/Brier，不伪造缺失 λ。
- `prompts/每日任务启动提示.md`：可直接复制给 Codex 的任务提示（v2 更新版）。
- `prompts/海报生成提示.md`：每份预测报告生成竖屏收藏海报时使用的固定提示模板。

## 输出要求

每场比赛至少输出：

- 一份按 `04_比赛报告模板.md` 完整填写的 Markdown 报告，并同步输出一张竖屏预测海报；最终回复中必须给出 Markdown 路径和海报图片路径。
- 胜平负概率。
- 90 分钟比分预测。
- 总进球倾向。
- 双方进球概率。
- 爆冷风险。
- 首发前版本、首发后版本、赛后复盘版本。
- 关键数据证据和来源链接。
- 信心等级：A/B/C/D。
- 最大不确定性。

海报固定要求：9:16 竖屏，最终成图必须全部由 AI 图片模型直接生成，不允许本地叠字、拼版或后期合成。海报应尽量纳入报告核心内容，采用世界杯级体育海报审美，清晰呈现对阵、预测比分、胜平负概率、大小球倾向、双方进球、爆冷风险、信心等级、场地天气、赔率分歧、阵容核心、关键因素和最大风险，画面署名“张小宝”。

## 当前优先级

初期先把以下变量做扎实：

1. 球队强度、近况和过去世界杯表现。
2. 近 4 年核心球员状态、出场时间、伤病和角色。
3. 首发阵容与替补深度。
4. 赔率和盘口变化。
5. 赛程、旅途、休息、场地、天气、海拔。
6. 教练战术履历和临场调整。
7. 已赛比赛带来的实时状态变化。

政治、经济、舆情、媒体热度等变量作为辅助项进入，但初始权重较低，必须有明确来源支撑。

## 当前已完成的数据底座

- 已用公开搜索源建立 48 队 1248 名球员基础事实名单。
- 已为1248名球员建立多源公开搜索入口。
- 已高置信匹配1107名球员到 Transfermarkt player_id。
- 已为860名球员抽取近4年 Transfermarkt 逐场出场记录，共80,068条。
- 已为1074名球员抽取近4年 Transfermarkt 首发/替补名单记录，共105,044条。
- 已为1048名球员抽取近4年 Transfermarkt 事件记录，共82,727条事件角色行。
- Transfermarkt逐场/阵容/事件或Big5任一结构化层当前覆盖1089人，占1248人的87.3%。
- 已匹配578名球员的 FBref/Transfermarkt 候选链接。
- 已为602名球员匹配到 2022-2026 近四季 Big5 公开赛季统计。
- 已切出首日四队 104 名球员名单。
- 已为首日 24 名关键球员建立公开统计摘要和来源记录。
- 已接入 StatsBomb Open Data 的 2018/2022 两届世界杯事件数据，形成比赛、球队和球员三个层级的历史基线。
- 已接入 World Bank 48队国家经济背景快照，作为弱变量和背景解释。
- 仍未完成 1248 名球员近 4 年俱乐部+国家队逐场全量数据；该层需要授权数据源或按赛程滚动搜索补齐。
