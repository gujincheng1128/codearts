# -*- coding: utf-8 -*-
"""高考志愿填报小程序后端 API（微信云托管 Python 容器）。

只对外暴露两个接口，与前端页面一一对应：
  POST /api/portrait  考生画像（分数/位次/批次线/画像标签）
  POST /api/plan      冲稳保志愿方案生成

核心算法零改写，直接复用 gaokao_app.GaokaoEngine。
"""

import json
import os
import sys
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ---- 把 server/ 加入模块搜索路径，以包形式导入 gaokao_app（engine 用相对导入）----
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from gaokao_app.engine import GaokaoEngine  # noqa: E402
from gaokao_app.config import DEFAULT_YEAR  # noqa: E402

# ---- 读取示例数据（与 main.py 同目录）----
DATA_PATH = os.path.join(APP_DIR, "builtin_data.json")
with open(DATA_PATH, "r", encoding="utf-8-sig") as _f:
    BUILTIN_DATA = json.load(_f)

ENGINE = GaokaoEngine(BUILTIN_DATA)

app = FastAPI(title="高考志愿填报助手 小程序后端", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==================== 请求/响应模型 ====================

class PortraitRequest(BaseModel):
    province: str = Field(..., description="省份，如 黑龙江")
    score: int = Field(..., description="高考总分")
    category: str = Field(..., description="科类，如 物理 / 历史")
    rank: Optional[int] = Field(None, description="位次（可选，引擎会自动换算）")


class PortraitResponse(BaseModel):
    valid: bool
    province: str
    score: int
    category: str
    rank: Optional[int]
    expected_rank: Optional[int]
    control_score: Optional[int]
    line_diff: Optional[int]
    errors: list
    warnings: list


class PlanRequest(BaseModel):
    province: str = Field(..., description="省份，如 黑龙江")
    score: int = Field(..., description="高考总分")
    category: str = Field(..., description="科类，如 物理 / 历史")
    rank: Optional[int] = Field(None, description="位次（可选）")
    include_private: bool = Field(False, description="是否包含民办院校")


class PlanResponse(BaseModel):
    ok: bool
    mode: str
    province: str
    category: str
    rush: list
    stable: list
    safe: list
    total_available: int
    line_diff: Optional[int]
    risks: list
    error: Optional[str] = None


# ==================== 接口 ====================

@app.get("/health")
def health():
    return {"status": "ok", "service": "gaokao-miniprogram-backend"}


@app.post("/api/portrait", response_model=PortraitResponse)
def portrait(req: PortraitRequest):
    """考生画像：校验输入、换算位次、读取批次线、打标签。"""
    try:
        validation = ENGINE.validate_input(req.province, req.score, req.category, req.rank)

        expected_rank = None
        control_score = None
        line_diff = None
        if validation["valid"]:
            score = validation["score"]
            province = validation["province"]
            category = validation["category"]

            expected_rank = ENGINE.score_to_rank(province, category, score, str(DEFAULT_YEAR))
            control_score = ENGINE.get_control_score(province, category, "本科批", str(DEFAULT_YEAR))
            if control_score is not None and score is not None:
                line_diff = score - control_score

        return PortraitResponse(
            valid=validation["valid"],
            province=validation["province"],
            score=validation["score"],
            category=validation["category"],
            rank=validation["rank"],
            expected_rank=expected_rank,
            control_score=control_score,
            line_diff=line_diff,
            errors=validation["errors"],
            warnings=validation["warnings"],
        )
    except Exception as exc:  # 容器内统一兜底，绝不向前端抛 500 堆栈
        raise HTTPException(status_code=500, detail=f"portrait 内部错误：{exc}")


@app.post("/api/plan", response_model=PlanResponse)
def plan(req: PlanRequest):
    """冲稳保方案生成：复用 GaokaoEngine.generate_plan。"""
    try:
        result = ENGINE.generate_plan(
            province=req.province,
            score=req.score,
            category=req.category,
            rank=req.rank,
            include_private=req.include_private,
        )

        if "error" in result:
            return PlanResponse(
                ok=False,
                mode="",
                province=req.province,
                category=req.category,
                rush=[],
                stable=[],
                safe=[],
                total_available=0,
                line_diff=None,
                risks=[],
                error=result.get("error", "生成失败"),
            )

        return PlanResponse(
            ok=True,
            mode=result.get("mode", "score"),
            province=result.get("province", req.province),
            category=result.get("category", req.category),
            rush=result.get("rush", []),
            stable=result.get("stable", []),
            safe=result.get("safe", []),
            total_available=result.get("total_available", 0),
            line_diff=result.get("line_diff"),
            risks=result.get("risks", []),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"plan 内部错误：{exc}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
