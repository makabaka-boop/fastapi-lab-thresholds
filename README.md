# fastapi-lab-thresholds

实验指标阈值校验服务：统一管理检测项目、阈值规则、样本结果与人工复核结论。

技术栈：FastAPI + SQLite（Python 标准库 `sqlite3`，无额外 ORM 依赖）。

## 启动方式

```bash
pip install -r requirements.txt
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 18121
```

- 服务地址：http://localhost:18121
- 接口文档（Swagger UI）：http://localhost:18121/docs

## 数据库位置

SQLite 文件：`data/lab_thresholds.db`（首次启动自动建表，目录不存在会自动创建）。

三张表：

| 表 | 说明 |
| --- | --- |
| `items` | 检测项目：编码、名称、分类、单位、正常范围、警戒范围、是否启用 |
| `samples` | 样本结果：测定值、自动结论、判定依据、判定时规则快照、复核结论/复核人/原因 |
| `judgment_history` | 判定历史：自动判定与每次人工复核的完整记录 |

## 判定规则

录入样本时按项目当前规则自动判定，并保存判定依据与规则快照：

- `normal`：测定值 ∈ [正常下限， 正常上限]
- `warning`：超出正常范围，但 ∈ [警戒下限， 警戒上限]
- `critical`：超出警戒范围

约束：

- 警戒范围必须完全包含正常范围，否则创建/调整规则时返回 422。
- 更新项目时，`name` 和四个阈值字段不允许显式传 `null`（422）；`category`/`unit` 传 `null` 表示置空；不传的字段保持不变。
- 录入样本时 `item_id` 与 `item_code` 二选一；若同时传入必须指向同一项目，否则返回 422。
- 项目编码、项目名称、样本编号、复核人、复核原因不允许为空或纯空格（首尾空格会自动去除）。
- 已停用项目不能录入结果；同一项目下样本编号唯一。查询时有效结论 = 复核结论（若有）否则自动结论。

## 核心接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/items` | 新建检测项目（配置单位、正常/警戒范围） |
| GET | `/api/items?enabled=` | 项目列表 |
| GET | `/api/items/{id}` | 项目详情 |
| PUT | `/api/items/{id}` | 调整项目信息或阈值规则 |
| PATCH | `/api/items/{id}/status` | 启用 / 停用 |
| POST | `/api/samples` | 录入样本结果，自动判定并保存判定依据 |
| GET | `/api/samples?item_id=&conclusion=&status=` | 样本列表（结论按复核结论优先） |
| GET | `/api/samples/{id}` | 单个样本详情 + 完整判定历史 |
| POST | `/api/samples/{id}/review` | 人工复核（`final_conclusion`、`reviewer`、`reason` 必填） |
| GET | `/api/items/{id}/abnormal-samples` | 按项目查询异常结果（warning / critical，critical 优先） |

## 验证流程（从配置项目到复核异常结果）

```bash
# 1. 配置检测项目：血清浓度，正常 [3.5, 5.5]，警戒 [3.0, 6.0]
curl -X POST localhost:18121/api/items -H 'Content-Type: application/json' -d '{
  "code": "SERUM", "name": "血清浓度", "category": "生化", "unit": "mmol/L",
  "normal_min": 3.5, "normal_max": 5.5, "warning_min": 3.0, "warning_max": 6.0
}'

# 2. 录入样本：4.2 → normal，5.8 → warning，6.5 → critical（自动判定并返回判定依据）
curl -X POST localhost:18121/api/samples -H 'Content-Type: application/json' \
  -d '{"item_code": "SERUM", "sample_no": "S001", "value": 6.5}'

# 3. 按项目查询异常结果（warning / critical）
curl localhost:18121/api/items/1/abnormal-samples

# 4. 人工复核异常样本：critical 改为 normal，必须填写原因
curl -X POST localhost:18121/api/samples/1/review -H 'Content-Type: application/json' -d '{
  "final_conclusion": "normal", "reviewer": "张三",
  "reason": "复测两次结果均在正常范围，首次取样受溶血影响"
}'

# 5. 查看单个样本的完整判定历史（自动判定 + 复核记录）
curl localhost:18121/api/samples/1
```

## 目录结构

```
app/
  main.py      # FastAPI 路由
  db.py        # SQLite 建表与数据访问
  judge.py     # 阈值校验与三档判定逻辑
  schemas.py   # Pydantic 请求模型与校验
```
