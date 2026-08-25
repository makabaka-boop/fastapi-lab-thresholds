"""端到端验证脚本：配置项目 -> 录入判定 -> 复核异常 -> 查询。"""
import os
import sys

# 允许直接 `python3 scripts/e2e_check.py` 运行：把项目根目录加入模块搜索路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["LAB_DB_PATH"] = "/tmp/lab_e2e.db"
if os.path.exists("/tmp/lab_e2e.db"):
    os.remove("/tmp/lab_e2e.db")

from fastapi.testclient import TestClient
from app.main import app

def show(title, r):
    print(f"\n== {title} == [{r.status_code}]")
    print(r.json())

# 使用上下文管理器以触发 startup 事件（建表）
_client_cm = TestClient(app)
c = _client_cm.__enter__()

# 1. 配置检测项目
r = c.post("/items", json={"name": "血清浓度", "unit": "mg/L",
    "normal_low": 10, "normal_high": 40, "warning_low": 5, "warning_high": 60})
show("create 血清浓度", r)
item_id = r.json()["id"]

c.post("/items", json={"name": "环境菌落数", "unit": "CFU",
    "normal_high": 100, "warning_high": 300})

# 校验
assert c.post("/items", json={"name": "血清浓度"}).status_code == 409, "dup name should 409"
assert c.post("/items", json={"name": "坏范围", "normal_low": 50, "normal_high": 10}).status_code == 422, "bad range should 422"

# 2. 调整规则
r = c.patch(f"/items/{item_id}", json={"warning_high": 65})
show("patch rule warning_high=65", r)

# PATCH 也要守住“警戒带包含正常带”：把警戒上界收到正常上界以下应被拒
assert c.patch(f"/items/{item_id}", json={"warning_high": 30}).status_code == 422, \
    "patch breaking containment should 422"
assert c.patch(f"/items/{item_id}", json={"warning_low": 15}).status_code == 422, \
    "patch breaking containment (low) should 422"

# 3. 录入样本并自动判定（三种结论）
for v, expect in [(25, "normal"), (45, "warning"), (100, "critical")]:
    r = c.post("/samples", json={"item_id": item_id, "value": v,
        "sample_no": f"S-{v}", "device": "分析仪A"})
    show(f"sample value={v} expect={expect}", r)
    assert r.json()["auto_conclusion"] == expect, r.json()
    if v == 100:
        critical_id = r.json()["id"]

# 4. 复核：把 critical 改成 warning，必须带原因
assert c.post(f"/samples/{critical_id}/review",
    json={"reviewer": "张三", "final_conclusion": "warning"}).status_code == 422, "review without reason should 422"
r = c.post(f"/samples/{critical_id}/review",
    json={"reviewer": "张三", "final_conclusion": "warning", "reason": "设备当日校准偏高，人工判定为警戒"})
show("review critical -> warning", r)
assert r.json()["reviewed"] is True and r.json()["final_conclusion"] == "warning"

# 5. 查询异常结果 & 单样本历史
show("abnormal samples of item", c.get(f"/items/{item_id}/samples", params={"abnormal_only": True}))
show("single sample history", c.get(f"/samples/{critical_id}"))

# 6. 停用项目后录入应被拒
c.patch(f"/items/{item_id}", json={"enabled": False})
assert c.post("/samples", json={"item_id": item_id, "value": 25}).status_code == 400, "disabled item should reject"

print("\nALL CHECKS PASSED")
