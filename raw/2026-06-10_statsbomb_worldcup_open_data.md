# 2026-06-10 StatsBomb 世界杯公开事件数据采集记录

## 采集范围

- 数据源：StatsBomb Open Data
- 仓库：https://github.com/statsbomb/open-data
- 赛事：FIFA World Cup
- 赛季：
  - 2018：competition_id=43，season_id=3
  - 2022：competition_id=43，season_id=106

## 生成文件

- `data/worldcup_2018_2022_match_index_statsbomb.csv`
- `data/worldcup_2018_2022_team_match_summary_statsbomb.csv`
- `data/worldcup_2018_2022_team_tournament_summary_statsbomb.csv`
- `data/worldcup_2018_2022_player_match_summary_statsbomb.csv`

## 采集结果

- 比赛索引：128场。
- 球队单场汇总：256条。
- 球队赛事汇总：64条。
- 球员单场事件汇总：3783条。

## 提取字段

比赛层：

- season
- match_id
- match_date
- kick_off
- stage
- home_team
- away_team
- home_score
- away_score
- stadium
- referee

球队单场层：

- goals
- opponent_goals
- shots
- shots_on_target
- goals_from_shots
- xg
- open_play_xg
- set_piece_xg
- penalty_xg
- avg_shot_distance
- passes
- successful_passes
- crosses
- through_balls
- shot_assist_passes
- goal_assist_passes
- carries
- dribbles
- dribbles_completed
- pressures
- counterpressures
- tackles
- interceptions
- blocks
- clearances
- ball_recoveries
- fouls
- yellow_cards
- red_cards

球员单场层：

- player_id
- player
- primary_position
- events
- shots
- xg
- goals
- passes
- shot_assist_passes
- goal_assist_passes
- pressures
- tackles
- interceptions
- ball_recoveries
- fouls
- cards

## 使用边界

- 这是过去两届世界杯的公开事件数据基线，适合评估世界杯环境中的球队和球员表现。
- 这不是当前2026参赛球员近4年所有俱乐部和国家队比赛的全量逐场数据库。
- 报告中使用该数据时应注明 StatsBomb Open Data 来源。
