# 2026-06-10 World Bank 国家经济背景采集记录

## 采集范围

- 数据源：World Bank Indicators API
- API入口：https://api.worldbank.org/v2/
- 队伍：2026世界杯48队。
- 指标：
  - GDP current US$：`NY.GDP.MKTP.CD`
  - GDP per capita current US$：`NY.GDP.PCAP.CD`
  - Population total：`SP.POP.TOTL`

## 生成文件

- `data/world_cup_2026_country_macro_worldbank_latest.csv`

## 采集结果

- 覆盖48队。
- World Bank 国家/地区口径47个。
- 英格兰、苏格兰使用英国 `GBR` 作为代理口径。
- 当前数据均为 World Bank 最新可用值，采集时返回年份为2024。

## 使用边界

- 国家经济背景是弱变量，只能辅助解释后勤、足球投入背景、外部压力和舆情环境。
- 该数据不能直接推导比赛胜负，也不能替代球队实力、球员状态、赔率和首发阵容。
