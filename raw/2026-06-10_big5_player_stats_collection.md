# 2026-06-10 Big5 球员近四季公开统计采集记录

## 采集目标

继续推进“尽可能收集大部分球员近4年比赛数据”的目标。本轮优先采用可规模化的公开 CSV/RDS 数据源，而不是逐个网页手工摘录。

## 来源

- worldfootballR_data FBref/Transfermarkt mapping：https://github.com/JaseZiv/worldfootballR_data
- Kaggle 2024/25 Big5 player stats：https://www.kaggle.com/datasets/hubertsidorowicz/football-players-stats-2024-2025
- Kaggle 2025/26 Big5 player stats：https://www.kaggle.com/datasets/hubertsidorowicz/football-players-stats-2025-2026
- Kaggle 2017-2025 Top5 player stats：https://www.kaggle.com/datasets/emrey3lmaz/top-5-league-football-player-stats-2017-2025

## 生成文件

- `data/world_cup_2026_player_public_search_index.csv`
- `data/world_cup_2026_player_fbref_transfermarkt_mapping_candidates.csv`
- `data/public_big5_fbref_kaggle_last4_core_all_players.csv`
- `data/world_cup_2026_players_big5_fbref_kaggle_last4_core.csv`
- `data/world_cup_2026_players_big5_fbref_kaggle_last4_aggregate.csv`
- `data/world_cup_2026_player_data_coverage_status.csv`

## 覆盖结果

- 全员搜索入口：1248人。
- FBref/Transfermarkt候选映射：605条候选，覆盖578人。
- Big5近四季公开赛季统计底表：11434条球员赛季记录。
- 世界杯名单Big5匹配明细：1879条球员赛季记录。
- 世界杯名单Big5聚合覆盖：602人。
- 仅剩搜索入口、尚无映射或Big5统计：518人。

## 使用边界

- Big5指英超、西甲、意甲、德甲、法甲。
- 本轮数据是赛季汇总，不是逐场事件。
- 对非Big5联赛球员、国家队比赛、杯赛、伤病、训练负荷和天气逐场适应，仍需后续滚动补。
- 姓名匹配采用去重音规范化和出生年份过滤；仍需要在关键比赛前人工复核高影响球员。
