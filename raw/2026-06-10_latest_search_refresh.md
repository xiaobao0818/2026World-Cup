# 2026-06-10 最新搜索刷新

本次针对“尽可能通过搜索获取更多信息”新增以下来源，结构化结果已写入 `data/opening_day_external_search_refresh_2026-06-10.csv`。

## 新增来源

| 来源 | 链接 | 主要新增信息 |
| --- | --- | --- |
| FIFA Match Centre - Mexico vs South Africa | https://www.fifa.com/en/match-centre/match/17/285023/289273/400021443 | 官方比赛页，用于锁定赛程和场地 |
| FIFA Match Centre - Korea Republic vs Czechia | https://www.fifa.com/en/match-centre/match/17/285023/289273/400021441 | 官方比赛页，用于锁定赛程和场地 |
| FIFA Team Base Camps | https://inside.fifa.com/organisation/media-releases/world-cup-2026-team-base-camps-tbc-48-nations-usa-mexico-canada | 墨西哥、韩国、南非、捷克基地位置 |
| Sky Sports Group A guide | https://www.skysports.com/football/news/12098/13540670/world-cup-2026-group-a-guide-fixtures-schedule-standings-and-odds-for-mexico-south-africa-south-korea-and-czech-republic | A组赛程、名单、排名校验 |
| Covers Mexico vs South Africa | https://www.covers.com/world-cup/mexico-vs-south-africa-prediction-picks-odds-thursday-6-11-2026 | 赔率、预计首发、伤病、天气 |
| Sports Mole Mexico vs South Africa | https://www.sportsmole.co.uk/football/mexico/world-cup-2026/preview/mexico-vs-south-africa-prediction-team-news-lineups_598869.html | 墨西哥/南非预计首发、Modiba、Appollis、Quinones信息 |
| RotoWire South Korea vs Czechia | https://www.rotowire.com/soccer/article/south-korea-vs-czechia-preview-prediction-lineups-odds-2026-world-cup-group-a-117538 | 韩国/捷克赔率、伤病、战术点 |
| Sports Mole South Korea vs Czechia | https://www.sportsmole.co.uk/football/south-korea/world-cup-2026/preview/south-korea-vs-czech-republic-prediction-team-news-lineups_598881.html | 韩国/捷克预计首发、Cho Yu-min伤缺、捷克定位球 |
| ESPN South Korea vs Czechia | https://www.espn.com/soccer/story/_/id/49009977/fifa-world-cup-2026-south-korea-vs-czechia-kickoff-how-watch-stats-team-news | 捷克翼卫传中、高点、Kim Min-jae对位 |
| Times of India | https://timesofindia.indiatimes.com/sports/football/fifa-world-cup/mexico-orders-work-from-home-shuts-schools-for-fifa-world-cup-opener/articleshow/131616602.cms | 墨西哥城开幕日居家办公和停课，作为交通/安保/主场热度低权重变量 |
| Open-Meteo Mexico City | https://api.open-meteo.com/v1/forecast?latitude=19.3029&longitude=-99.1505&hourly=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation_probability,precipitation,weather_code,cloud_cover,wind_speed_10m,wind_gusts_10m&timezone=America%2FMexico_City&forecast_days=3 | 墨西哥城比赛小时天气与海拔 |
| Open-Meteo Guadalajara | https://api.open-meteo.com/v1/forecast?latitude=20.6817&longitude=-103.4626&hourly=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation_probability,precipitation,weather_code,cloud_cover,wind_speed_10m,wind_gusts_10m&timezone=America%2FMexico_City&forecast_days=3 | Guadalajara比赛小时天气与海拔 |

## 对预测的直接变化

1. 墨西哥 vs 南非：最新赔率更偏墨西哥，墨西哥胜率从65%上调到66%，但南非低位防守和揭幕战节奏仍压低大胜概率。
2. 韩国 vs 捷克：最新赔率和捷克完整球员层让韩国优势收窄，韩国从40%下调到39%，捷克从31%上调到32%，主比分仍1-1。

## 仍需临场搜索

1. FIFA官方首发和替补。
2. 赛前2小时赔率。
3. 赛前2小时天气。
4. 伤停和训练突发。
5. 当地交通、安保、球迷冲突或极端天气新闻。
