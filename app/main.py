import math
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.database import engine, Base
from app.routers import projects, samples

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="实验室检测阈值管理系统",
    description="统一管理检测项目、阈值规则和结果判定的内部后端服务",
    version="1.0.0"
)

app.include_router(projects.router)
app.include_router(samples.router)


def _sanitize_value(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return str(v)
    if isinstance(v, dict):
        return {k: _sanitize_value(val) for k, val in v.items()}
    if isinstance(v, list):
        return [_sanitize_value(item) for item in v]
    if isinstance(v, tuple):
        return [_sanitize_value(item) for item in v]
    return v


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        sanitized = _sanitize_value(err)
        if "ctx" in sanitized and "error" in sanitized["ctx"]:
            sanitized["ctx"]["error"] = str(sanitized["ctx"]["error"])
        errors.append(sanitized)
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/", tags=["系统"])
def root():
    return {
        "service": "实验室检测阈值管理系统",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/health", tags=["系统"])
def health():
    return {"status": "ok"}
