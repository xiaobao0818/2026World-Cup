# 赛后自进化更新步骤

## 每场比赛后执行

### 1. 更新 Elo / 球队强度
新强度估计（指数移动平均）：
  α_new = α_old + 0.15 × (log(实际进球+0.5) − log(预期进球+0.5))
  δ_new = δ_old + 0.15 × (log(对手进球+0.5) − log(对手预期进球+0.5))

其中预期进球 λ 来自赛前模型。δ 的定义是 log(对手进球/xGA融合失球 ÷ baseline)，
δ 上升表示防守变差，δ 下降表示防守变好。

### 2. 更新市场融合权重
每 4 场比赛后：
  - 计算这 4 场的 Brier_model 和 Brier_market
  - w_model = exp(−Brier_model) / (exp(−Brier_model) + exp(−Brier_market))
  - w_market = 1 − w_model
  - 写入 calibration_updates.csv

### 3. 更新 Conformal 区间
每 8 场比赛后：
  - 重新计算 nonconformity scores = 1 − p(实际结果)
  - 取 80/90/95 分位数更新 conformal_band.csv
  - 输出为预测集合阈值，不再写成普通概率置信区间

### 4. 记录偏差类型
每场比赛后，在 calibration_updates.csv 记录：
  - 预测概率 vs 实际结果
  - 偏差幅度
  - 可能的偏差原因（早进球/红牌/阵容变化/战术克制/随机性）

### 5. 衰减旧数据
超过 20 场比赛的历史数据权重衰减为 0.5。
