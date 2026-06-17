# 当前首日预测状态

更新时间：2026-06-12，Asia/Shanghai。

## 当前有效预测

| 比赛 | 当前版本 | 胜平负概率 | 预测比分 | 报告 |
| --- | --- | --- | --- | --- |
| 墨西哥 vs 南非 | 首发后v4 | 64% / 23% / 13% | 1-0 | `reports/2026-06-12_墨西哥_vs_南非_首发后修正.md` |
| 韩国 vs 捷克 | 首发后v4 | 38% / 30% / 32% | 1-1 | `reports/2026-06-12_韩国_vs_捷克_首发后修正.md` |

## 已确认可用数据

- 首日两场官方/主流赛程。
- 四队阵容大名单和预计首发。
- 赔率快照。
- 天气与海拔。
- 基地、旅行与适应信息。
- 裁判组。
- 社会安保与外围压力。
- 四队和四名教练档案。
- 预测台账和观察日志。
- 关键球员影响卡。
- 公开搜索增量采集：Opta Analyst、RotoWire、Sports Mole、ESPN、Guardian球员指南入口。
- 最新搜索刷新：FIFA比赛中心、FIFA基地营、Sky Sports A组指南、Covers赔率/预计首发、Sports Mole、RotoWire、ESPN、Open-Meteo、墨西哥城本地开幕日交通/停课新闻；结构化结果见 `data/opening_day_external_search_refresh_2026-06-10.csv`。
- 首日全数据重算输入：`data/opening_day_full_data_team_summary_2026-06-10.csv`、`data/opening_day_full_data_key_player_summary_2026-06-10.csv`、`data/opening_day_model_inputs_recomputed_2026-06-10.csv`。
- 数据调用架构与因子审计：`12_智能数据调用架构与首日重算规则.md`、`reports/2026-06-10_流程与预测架构审计.md`、`data/opening_day_data_call_audit_2026-06-10.csv`。
- 48队1248名球员基础公开事实名单：`data/world_cup_2026_players_public_roster_guardian.csv`。
- 1248名球员公开搜索入口：`data/world_cup_2026_player_public_search_index.csv`。
- 1248名球员数据覆盖状态：`data/world_cup_2026_player_data_coverage_status.csv`。
- 1107名球员 Transfermarkt player_id 匹配：`data/world_cup_2026_player_scores_transfermarkt_player_id_matches.csv`。
- 860名球员近4年逐场出场聚合：`data/world_cup_2026_players_transfermarkt_appearances_last4_aggregate.csv`。
- 1074名球员近4年阵容名单聚合：`data/world_cup_2026_players_transfermarkt_lineups_last4_aggregate.csv`。
- 1048名球员近4年事件聚合：`data/world_cup_2026_players_transfermarkt_events_last4_aggregate.csv`。
- 602名世界杯球员近四季Big5公开赛季统计：`data/world_cup_2026_players_big5_fbref_kaggle_last4_aggregate.csv`。
- 578名球员FBref/Transfermarkt候选映射：`data/world_cup_2026_player_fbref_transfermarkt_mapping_candidates.csv`。
- 首日四队104名球员基础名单：`data/opening_day_104_players_public_roster.csv`。
- 首日24名关键球员公开统计摘要：`data/opening_day_key_player_public_stats_2026-06-10.csv`。
- 2018/2022两届世界杯历史事件基线：StatsBomb Open Data 派生的比赛索引、球队单场、球队赛事、球员单场汇总。
- 48队国家经济背景快照：`data/world_cup_2026_country_macro_worldbank_latest.csv`。
- 韩国 vs 捷克首发后修正：`data/south_korea_czechia_lineup_update_2026-06-12.csv`、`data/south_korea_czechia_live_prediction_v4_2026-06-12.csv`、`reports/2026-06-12_韩国_vs_捷克_首发后修正.md`。

## 尚需临场更新

1. FIFA 6月11日官方排名更新。
2. 官方首发和替补。
3. 首发公布后赔率变化。
4. 墨西哥城与 Guadalajara 临场降雨。
5. 裁判实际尺度。
6. 赛后xG、定位球质量、球员跑动和体能衰减。
7. 若可获得授权数据源，补齐球员近4年逐场事件数据。
8. 对首日104名球员中未被Big5覆盖的人继续补 FBref/FotMob/ESPN/Transfermarkt 链接与近5场状态。
9. 球员级天气适应仍需扩展：当前已接入比赛小时天气和海拔，但尚未为每名球员建立过去4年逐场天气映射。

## 下一条 Codex 指令

```text
运行世界杯赛后采集任务，比赛=墨西哥 vs 南非；随后运行首发后/赛后滚动修正任务，比赛=韩国 vs 捷克。
请读取 /Users/zhangxiaobao/Desktop/世界杯/data/current_opening_day_status.md、
/Users/zhangxiaobao/Desktop/世界杯/reports/2026-06-10_开赛首日赛前预测.md、
/Users/zhangxiaobao/Desktop/世界杯/reports/2026-06-10_首日全数据重算预测_v3.md、
/Users/zhangxiaobao/Desktop/世界杯/data/opening_day_external_search_refresh_2026-06-10.csv、
/Users/zhangxiaobao/Desktop/世界杯/data/opening_day_full_data_team_summary_2026-06-10.csv、
以及 /Users/zhangxiaobao/Desktop/世界杯/data/opening_day_full_data_key_player_summary_2026-06-10.csv，
联网核验官方首发、赔率临场变化和天气，重新给出胜平负概率和比分。
```
