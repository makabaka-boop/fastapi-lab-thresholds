# 实验室检测阈值管理系统

基于 FastAPI 的内部后端服务，用于统一管理检测项目、阈值规则和结果判定。支持自动判定 normal / warning / critical 三种结论，并提供人工复核和完整的判定历史追踪。

## 技术栈

- FastAPI 0.115
- SQLAlchemy 2.0
- SQLite
- Pydantic 2
- Uvicorn

## 目录结构

```
fastapi-lab-thresholds/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI 应用入口
│   ├── database.py          # 数据库连接配置
│   ├── models.py            # SQLAlchemy 数据模型
│   ├── schemas.py           # Pydantic 请求/响应模型
│   ├── judge.py             # 阈值判定核心逻辑
│   └── routers/
│       ├── __init__.py
│       ├── projects.py      # 检测项目管理接口
│       └── samples.py       # 样本结果管理接口
├── data/                    # SQLite 数据库文件目录（自动创建）
├── requirements.txt
└── README.md
```

## 快速启动

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 启动服务

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 18121
```

服务启动后监听：`http://localhost:18121`

- API 文档（Swagger UI）：http://localhost:18121/docs
- 健康检查：http://localhost:18121/health

### 数据库位置

SQLite 数据库文件自动创建在：

```
./data/lab_thresholds.db
```

首次启动时自动建表，无需手动初始化。

## 判定规则说明

每个检测项目配置两级区间：

| 区间 | 范围 | 判定结论 |
|------|------|----------|
| 正常范围 | `[normal_min, normal_max]` | `normal` |
| 警戒范围（正常外） | `[warning_min, normal_min)` 或 `(normal_max, warning_max]` | `warning` |
| 警戒范围外 | `< warning_min` 或 `> warning_max` | `critical` |

约束条件：`warning_min ≤ normal_min ≤ normal_max ≤ warning_max`

## 核心接口

### 检测项目管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/projects` | 创建检测项目 |
| GET | `/projects` | 查询项目列表（支持启用状态、关键词筛选） |
| GET | `/projects/{id}` | 获取单个项目详情 |
| PUT | `/projects/{id}` | 更新项目（规则调整） |
| DELETE | `/projects/{id}` | 删除项目（有样本数据时禁止删除） |

### 样本结果管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/samples` | 录入样本结果（自动判定） |
| GET | `/samples` | 查询样本列表（分页、按项目/结论/异常筛选） |
| GET | `/samples/abnormal` | 查询异常结果（warning/critical） |
| GET | `/samples/{id}` | 获取样本详情（含判定历史） |
| GET | `/samples/{id}/history` | 查看样本判定历史 |
| POST | `/samples/{id}/review` | 人工复核（修改最终结论，必须填写原因） |

## 完整验证流程

以下是一条从配置项目到复核异常结果的端到端验证流程：

### 步骤 1：创建检测项目

以「血清浓度」为例，单位 mmol/L，正常范围 3.5~5.5，警戒范围 3.0~6.0：

```bash
curl -X POST http://localhost:18121/projects \
  -H "Content-Type: application/json" \
  -d '{
    "name": "血清浓度",
    "unit": "mmol/L",
    "normal_min": 3.5,
    "normal_max": 5.5,
    "warning_min": 3.0,
    "warning_max": 6.0
  }'
```

返回项目 ID（假设为 `1`）。

### 步骤 2：录入正常样本（验证 normal）

```bash
curl -X POST http://localhost:18121/samples \
  -H "Content-Type: application/json" \
  -d '{"project_id": 1, "sample_code": "SAMP-001", "value": 4.2}'
```

自动判定为 `normal`，判定依据为「检测值 4.2 mmol/L 在正常范围 [3.5, 5.5] mmol/L 内」。

### 步骤 3：录入警戒样本（验证 warning）

```bash
curl -X POST http://localhost:18121/samples \
  -H "Content-Type: application/json" \
  -d '{"project_id": 1, "sample_code": "SAMP-002", "value": 5.8}'
```

自动判定为 `warning`，判定依据为「超出正常范围但在警戒范围内」。

### 步骤 4：录入严重异常样本（验证 critical）

```bash
curl -X POST http://localhost:18121/samples \
  -H "Content-Type: application/json" \
  -d '{"project_id": 1, "sample_code": "SAMP-003", "value": 6.8}'
```

自动判定为 `critical`，判定依据为「高于警戒上限 6.0 mmol/L」。

### 步骤 5：查询异常结果

```bash
curl "http://localhost:18121/samples/abnormal?project_id=1"
```

返回 SAMP-002（warning）和 SAMP-003（critical）。

### 步骤 6：人工复核异常样本

对 SAMP-003 进行复核，经复测确认是仪器偏差，将最终结论改为 warning：

```bash
curl -X POST http://localhost:18121/samples/3/review \
  -H "Content-Type: application/json" \
  -d '{
    "final_conclusion": "warning",
    "final_reason": "经复测确认仪器进样量偏差，复测值为 5.9，属警戒范围",
    "reviewer": "张医生"
  }'
```

> 注意：复核必须填写 `final_reason`，否则返回 422 校验错误。

### 步骤 7：查看判定历史

```bash
curl http://localhost:18121/samples/3/history
```

返回两条记录：
1. 系统自动判定：`critical`（operator: system）
2. 人工复核：`warning`（operator: 张医生）

### 步骤 8：调整阈值规则（可选）

如需调整警戒范围：

```bash
curl -X PUT http://localhost:18121/projects/1 \
  -H "Content-Type: application/json" \
  -d '{"warning_max": 7.0}'
```

规则调整后，新录入的样本将按新规则判定；历史样本保留当时的判定依据不变。
