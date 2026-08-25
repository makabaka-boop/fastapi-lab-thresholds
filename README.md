# fastapi-lab-thresholds

实验指标阈值校验服务：统一管理检测项目、阈值规则与样本结果判定。录入样本结果时，服务按项目当前规则自动判定 `normal` / `warning` / `critical` 并保存判定依据；支持人工复核改判（必须填写原因），所有自动判定与复核操作均留有历史记录。

技术栈：FastAPI + SQLite（标准库 sqlite3），监听端口 **18121**。

## 目录结构

```
fastapi-lab-thresholds/
├── app/
│   ├── main.py       # FastAPI 路由与业务接口
│   ├── judge.py      # 阈值判定逻辑与规则校验
│   ├── schemas.py    # Pydantic 请求/响应模型
│   └── db.py         # SQLite 连接、建表脚本
├── data/
│   └── lab.db        # SQLite 数据库文件（首次启动自动创建）
├── requirements.txt
└── README.md
```

## 启动方式

```bash
# 1. 安装依赖（Python 3.9+）
pip3 install -r requirements.txt

# 2. 启动服务（监听 18121 端口）
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 18121
```

- 服务地址：`http://127.0.0.1:18121`
- 交互式接口文档（Swagger UI）：`http://127.0.0.1:18121/docs`
- 健康检查：`GET /health`

## 数据库位置

- 默认路径：项目根目录下 `data/lab.db`，服务首次启动时自动建库建表，无需手动初始化。
- 可通过环境变量覆盖：
  - `LAB_DB_PATH`：数据库文件完整路径（如 `LAB_DB_PATH=/var/lib/lab/lab.db`）
  - `LAB_DATA_DIR`：数据目录（默认 `./data`，仅在未指定 `LAB_DB_PATH` 时生效）

数据表：

| 表 | 说明 |
| --- | --- |
| `test_items` | 检测项目：编码、名称、单位、正常范围、警戒范围、是否启用 |
| `samples` | 样本结果：测量值、自动结论、判定依据（JSON）、最终结论、复核人、复核原因 |
| `judgment_history` | 判定历史：每次自动判定与每次复核各一条记录，含结论、依据、操作人、时间 |

判定规则：测量值落在正常范围内为 `normal`；超出正常范围但仍在警戒范围内为 `warning`；超出警戒范围为 `critical`。范围边界传 `null` 表示该侧不设限（例如菌落数只设上限、拉伸强度只设下限）。

## 核心接口

### 检测项目维护

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/items` | 新建检测项目（编码唯一；校验正常范围必须包含在警戒范围内） |
| GET | `/api/items` | 项目列表，可选 `?enabled=true/false` 过滤 |
| GET | `/api/items/{item_id}` | 项目详情 |
| PUT | `/api/items/{item_id}` | 全量更新项目（名称、单位、阈值、启用状态） |
| PATCH | `/api/items/{item_id}/rules` | 仅调整阈值规则，未传的边界保持原值 |

### 样本结果与自动判定

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/samples` | 录入样本结果（`item_id` 或 `item_code` 二选一；同时传入时校验两者必须指向同一项目，不一致返回 400），自动完成判定并保存依据 |
| GET | `/api/samples` | 样本列表，支持 `item_id` / `item_code` / `auto_conclusion` / `final_conclusion` / `review_status` 过滤 |
| GET | `/api/samples/{sample_id}` | 样本详情（含自动结论、判定依据、复核信息） |

### 复核与查询

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/samples/{sample_id}/review` | 人工复核：`reviewer`、`final_conclusion`、`reason` 均必填（纯空格视为空，返回 422） |
| GET | `/api/items/{item_id}/abnormal` | 按项目查询异常结果，按**生效结论**（已复核取最终结论、未复核取自动结论）为 warning/critical 过滤；可选 `?conclusion=critical&review_status=pending` |
| GET | `/api/samples/{sample_id}/history` | 查看单个样本的完整判定历史（自动判定 + 历次复核） |

## 验证流程：从配置项目到复核异常结果

以下命令演示一条完整链路：配置「血清葡萄糖浓度」项目 → 录入正常/警戒/危急样本 → 查询异常 → 人工复核改判 → 查看判定历史。

```bash
B=http://127.0.0.1:18121

# 1. 配置检测项目：正常范围 3.9~6.1 mmol/L，警戒范围 3.0~11.1 mmol/L
curl -s -X POST $B/api/items -H 'Content-Type: application/json' -d '{
  "code": "SERUM_GLUCOSE",
  "name": "血清葡萄糖浓度",
  "unit": "mmol/L",
  "normal_min": 3.9, "normal_max": 6.1,
  "warning_min": 3.0, "warning_max": 11.1,
  "is_enabled": true
}'

# 2. 录入正常样本（期望 normal）
curl -s -X POST $B/api/samples -H 'Content-Type: application/json' -d '{
  "item_code": "SERUM_GLUCOSE", "sample_no": "S001",
  "device_id": "DEV-A01", "value": 5.2
}'

# 3. 录入警戒样本（期望 warning）
curl -s -X POST $B/api/samples -H 'Content-Type: application/json' -d '{
  "item_code": "SERUM_GLUCOSE", "sample_no": "S002",
  "device_id": "DEV-A01", "value": 8.6
}'

# 4. 录入危急样本（期望 critical，value 超过警戒上限 11.1）
curl -s -X POST $B/api/samples -H 'Content-Type: application/json' -d '{
  "item_code": "SERUM_GLUCOSE", "sample_no": "S003",
  "device_id": "DEV-A02", "value": 14.3
}'

# 5. 按项目查询异常结果（只返回 warning / critical）
curl -s "$B/api/items/1/abnormal"

# 6. 人工复核：将 S003 从 critical 改判为 warning，必须填写原因
curl -s -X POST $B/api/samples/3/review -H 'Content-Type: application/json' -d '{
  "reviewer": "李复核",
  "final_conclusion": "warning",
  "reason": "复测值为9.8，初次采样疑似受输液影响，降级为warning并通知科室重采"
}'

# 7. 查看该样本的判定历史（含 1 条 auto + 1 条 review 记录）
curl -s $B/api/samples/3/history
```

预期结果：

- 步骤 2/3/4 返回的 `auto_conclusion` 分别为 `normal`、`warning`、`critical`，`auto_basis` 中保存了判定描述和判定时使用的规则快照；
- 步骤 5 返回 S002（warning）和 S003（critical）两条异常样本；
- 步骤 6 后 S003 的 `final_conclusion=warning`、`review_status=reviewed`，并记录复核人与原因；若不传 `reason` 接口返回 422；
- 步骤 7 返回两条历史记录：`event_type=auto`（system 操作）和 `event_type=review`（李复核操作）。
