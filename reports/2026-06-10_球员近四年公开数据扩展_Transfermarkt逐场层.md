# 2026-06-10 球员近四年公开数据扩展：Transfermarkt 逐场层

## 本轮新增

本轮使用 Kaggle `davidcariboo/player-scores` 数据集，补上大范围非Big5球员的近4年逐场出场层。

## 覆盖结果

- 1107名世界杯球员高置信匹配到 Transfermarkt player_id。
- 860名世界杯球员有 2022-06-10 至 2026-06-10 的逐场出场记录。
- 逐场出场记录共 80068 条，涉及 15745 场比赛。
- 1074名世界杯球员有近4年首发/替补名单记录。
- 阵容名单记录共 105044 条。
- 1048名世界杯球员有近4年事件记录。
- 事件角色行共 82727 条。
- Transfermarkt逐场/阵容/事件或Big5任一结构化层覆盖 1089 人，占 1248 人的 87.3%。

## 新增文件

| 文件 | 覆盖 |
| --- | --- |
| `data/world_cup_2026_player_scores_transfermarkt_player_id_matches.csv` | 1107人 |
| `data/world_cup_2026_players_transfermarkt_appearances_last4_matches.csv` | 80068条逐场出场 |
| `data/world_cup_2026_players_transfermarkt_appearances_last4_aggregate.csv` | 860人 |
| `data/world_cup_2026_players_transfermarkt_lineups_last4.csv` | 105044条阵容名单 |
| `data/world_cup_2026_players_transfermarkt_lineups_last4_aggregate.csv` | 1074人 |
| `data/world_cup_2026_players_transfermarkt_events_last4.csv` | 82727条事件角色行 |
| `data/world_cup_2026_players_transfermarkt_events_last4_aggregate.csv` | 1048人 |
| `data/world_cup_2026_player_data_coverage_status.csv` | 更新后的1248人覆盖状态 |

## 对预测的用法

1. 先用逐场出场聚合判断近4年稳定性、出场量、总分钟、进球、助攻和纪律风险。
2. 用阵容名单聚合判断首发/替补身份、队长记录和位置变化。
3. 再用事件聚合补充进球、换人、卡牌、助攻等事件解释。
4. 对 Big5 球员继续叠加 FBref/Kaggle xG、xAG、传球、防守等高级赛季统计。
5. 对仍无逐场出场记录的球员，按首发概率继续人工搜索补齐。

## 边界

这比 Big5 赛季汇总更接近“近4年比赛数据”，但仍不是授权事件级数据库。它缺少完整 xG/xA、压迫、传球、对抗、跑动、训练负荷和伤病逐场映射。
