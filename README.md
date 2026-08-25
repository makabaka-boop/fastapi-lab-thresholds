# fastapi-lab-thresholds

实验指标阈值校验服务：统一管理**检测项目**、**阈值规则**、**样本结果判定**与**人工复核**。

每天从不同检测设备产出的样本指标结果，可通过本服务按项目规则自动判定为 `normal / warning / critical`，
并保存判定依据；异常结果支持人工复核，复核修改结论时必须填写原因，全流程可追溯。

## 技术栈

- FastAPI + Uvicorn，监听端口 **18121**
- 数据存储：SQLite（标准库 `sqlite3`，无 ORM 依赖）
- Pydantic v2 做请求/响应校验

## 目录结构

```
app/
  db.py        # SQLite 连接与建表（items / samples）
  schemas.py   # Pydantic 请求/响应模型
  judge.py     # 自动判定逻辑（normal/warning/critical + 判定依据）
  main.py      # FastAPI 应用与全部接口
scripts/
  e2e_check.py # 端到端验证脚本（TestClient，免起服务）
requirements.txt
```

## 启动方式

```bash
# 安装依赖
python3 -m pip install -r requirements.txt

# 启动服务（监听 18121）
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 18121
```

- Swagger 文档：<http://127.0.0.1:18121/docs>
- 健康检查：`GET http://127.0.0.1:18121/health`

## 数据库位置

- 默认路径：项目下的 `data/lab.db`（首次启动自动建目录与表）。
- 可用环境变量 **`LAB_DB_PATH`** 覆盖，例如：

```bash
LAB_DB_PATH=/tmp/lab.db python3 -m uvicorn app.main:app --host 0.0.0.0 --port 18121
```

## 判定规则

每个检测项目可配置正常带 `[normal_low, normal_high]` 与警戒带 `[warning_low, warning_high]`
（警戒带应包含正常带；任一边界留空表示该侧不设限）。录入样本时按值判定：

| 情况 | 结论 |
| --- | --- |
| 落在正常带内 | `normal` |
| 超出正常带但仍在警戒带内 | `warning` |
| 超出警戒带 | `critical` |

判定同时写入可读的 `auto_basis`（判定依据），例如
`值 100mg/L 超出警戒范围 [5, 65] -> critical`。

## 核心接口

| 方法 & 路径 | 说明 |
| --- | --- |
| `POST /items` | 新建检测项目（名称唯一，配置单位与正常/警戒范围、是否启用） |
| `GET /items` | 查询项目列表，可按 `enabled` 过滤 |
| `GET /items/{id}` | 查询单个项目 |
| `PATCH /items/{id}` | 调整规则/单位/启用状态（部分更新） |
| `POST /samples` | 录入样本结果，自动判定并保存依据（停用项目拒绝录入） |
| `GET /samples/{id}` | 查看单个样本判定历史（自动结论、最终结论、复核信息） |
| `POST /samples/{id}/review` | 人工复核，改最终结论**必须填写原因** |
| `GET /items/{id}/samples` | 按项目查询样本，支持 `abnormal_only=true` 只看异常或 `conclusion=` 精确过滤 |

> 结论取值：`normal` / `warning` / `critical`。

## 一条完整验证流程（配置项目 → 复核异常结果）

以下用 `curl` 演示，服务已启动在 18121。

```bash
B=http://127.0.0.1:18121

# 1) 配置检测项目：血清浓度，正常 [10,40]，警戒 [5,60]
curl -s -X POST $B/items -H 'Content-Type: application/json' \
  -d '{"name":"血清浓度","unit":"mg/L","normal_low":10,"normal_high":40,"warning_low":5,"warning_high":60,"enabled":true}'
# -> 返回 {"id":1, ...}

# 2) 调整规则：把警戒上界放宽到 65
curl -s -X PATCH $B/items/1 -H 'Content-Type: application/json' -d '{"warning_high":65}'

# 3) 录入一个异常样本（值=100，超出警戒带 -> critical）
curl -s -X POST $B/samples -H 'Content-Type: application/json' \
  -d '{"item_id":1,"value":100,"sample_no":"S-100","device":"分析仪A"}'
# -> {"id":3,"auto_conclusion":"critical","auto_basis":"值 100mg/L 超出警戒范围 [5, 65] -> critical", ...}

# 4) 按项目查询异常结果
curl -s "$B/items/1/samples?abnormal_only=true"

# 5) 人工复核：把 critical 改为 warning，必须带原因
curl -s -X POST $B/samples/3/review -H 'Content-Type: application/json' \
  -d '{"reviewer":"张三","final_conclusion":"warning","reason":"设备当日校准偏高，人工判定为警戒"}'
# -> reviewed=true, final_conclusion=warning, review_reason 已记录

# 6) 查看该样本判定历史（自动结论仍为 critical，最终结论为 warning，含复核人与原因）
curl -s $B/samples/3
```

不便起服务时，可直接跑内置端到端脚本（使用 TestClient，覆盖上述全流程与边界校验）：

```bash
PYTHONPATH=. python3 scripts/e2e_check.py
# 结尾打印 ALL CHECKS PASSED
```
