# 2026-06-10 Transfermarkt/player-scores 近4年逐场数据采集记录

## 来源

- Kaggle dataset：`davidcariboo/player-scores`
- URL：https://www.kaggle.com/datasets/davidcariboo/player-scores
- 本地缓存路径：`/Users/zhangxiaobao/.cache/kagglehub/datasets/davidcariboo/player-scores/versions/665`

## 使用文件

- `players.csv`
- `appearances.csv`
- `games.csv`
- `competitions.csv`
- `game_events.csv`
- `game_lineups.csv`

## 匹配规则

- 主规则：世界杯名单姓名去重音规范化 + 出生日期精确匹配。
- 保守兜底：姓名规范化 + 当前俱乐部近似一致。
- 生成文件：`data/world_cup_2026_player_scores_transfermarkt_player_id_matches.csv`

## 生成结果

- Transfermarkt player_id 高置信匹配：1107人。
- 近4年逐场出场记录：860人，80068条。
- 逐场出场涉及比赛：15745场。
- 结构化层任一覆盖：1089人，占1248人的87.3%。
- 近4年首发/替补名单记录：1074人，105044条。
- 近4年事件记录：1048人，82727条事件角色行。

## 生成文件

- `data/world_cup_2026_player_scores_transfermarkt_player_id_matches.csv`
- `data/world_cup_2026_players_transfermarkt_appearances_last4_matches.csv`
- `data/world_cup_2026_players_transfermarkt_appearances_last4_aggregate.csv`
- `data/world_cup_2026_players_transfermarkt_lineups_last4.csv`
- `data/world_cup_2026_players_transfermarkt_lineups_last4_aggregate.csv`
- `data/world_cup_2026_players_transfermarkt_events_last4.csv`
- `data/world_cup_2026_players_transfermarkt_events_last4_aggregate.csv`
- 更新：`data/world_cup_2026_player_data_coverage_status.csv`

## 使用边界

- 该层适合读取逐场出场、分钟、进球、助攻、黄红牌、赛事、比分、比赛类型和事件角色。
- 该层不提供完整 xG/xA、压迫、传球、对抗、跑动、训练负荷和伤病逐场数据。
- 对关键比赛的首发球员仍需赛前复核最近5场和伤病状态。
