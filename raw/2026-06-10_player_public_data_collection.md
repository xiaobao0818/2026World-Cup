# 2026-06-10 球员公开数据采集记录

## 本轮完成

1. 从 Guardian 公开交互数据源提取 48 队、1248 名球员基础事实字段：
   - team
   - group
   - fifa_ranking
   - coach
   - name
   - position
   - number
   - club
   - date_of_birth
   - source

2. 切出开赛首日四队 104 名球员基础名单。

3. 对首日关键球员补公开统计摘要：
   - 最新赛季出场、进球、助攻、分钟、评分、清零、失球等可搜索字段。
   - 国家队角色、近期伤病/状态风险。
   - 对预测的调用方式。

## 生成文件

- `data/world_cup_2026_players_public_roster_guardian.csv`
- `data/world_cup_2026_team_public_roster_index_guardian.csv`
- `data/player_data_source_index_2026.csv`
- `data/opening_day_104_players_public_roster.csv`
- `data/opening_day_key_player_public_stats_2026-06-10.csv`

说明：本轮只长期保留结构化事实表和来源链接；Guardian 原始 JSON/页面文本未作为长期 raw 文件保留。

## 主要公开来源

- Guardian 1248球员指南公开数据源。
- FBref。
- FotMob。
- ESPN。
- RotoWire。
- Transfermarkt。
- FootyStats。
- Bundesliga official。
- Premier League official。
- Saudi Pro League official。
- FIFA。
- Club official pages。
- Opta Analyst。
- Sports Mole。

## 数据原则

- 不把公开媒体长篇球员介绍复制入本地结构化表；只保留事实字段和来源。
- 不把编辑标签、推荐语或媒体长篇球员介绍复制入本地结构化表；只保留事实字段和来源。
- 对来源冲突的字段，用范围或“需复核”标记，不强行精确。
- 对首发后直接影响概率的球员，优先补最新赛季和国家队状态。
- 对全1248名球员，先完成基础事实索引；逐场数据后续按比赛日优先级滚动补。

## 下一轮采集优先级

1. 对首日四队 104 人继续补 FBref/FotMob/ESPN/Transfermarkt 链接。
2. 对次日赛程球队重复同样流程。
3. 建立 `player_id_aliases.csv`，解决同名、重音符号、英文/本地名差异。
4. 为首发公布球员补最近5场比赛状态。
5. 赛后把实际出场分钟写回球员档案。
