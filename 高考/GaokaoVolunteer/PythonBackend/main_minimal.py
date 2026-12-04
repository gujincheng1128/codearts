# -*- coding: utf-8 -*-
"""
高考志愿填报系统 - Python 后端（最小版本，不含OCR）
"""

import os
import sys
from typing import Optional, List

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="高考志愿填报系统 API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class RecommendationRequest(BaseModel):
    rank: int
    batch: str = "本科批"
    province: str = "黑龙江"
    version: str = "stable"

@app.get("/")
def root():
    return {"message": "高考志愿填报系统 API"}

@app.post("/api/recommendation/generate")
def generate_recommendation(request: RecommendationRequest):
    own_rank = request.rank
    
    chong_min = int(own_rank * 0.60)
    chong_max = int(own_rank * 0.80)
    wen_min = int(own_rank * 0.80)
    wen_max = int(own_rank * 1.05)
    bao_min = int(own_rank * 1.05)
    bao_max = int(own_rank * 1.15)
    dian_min = int(own_rank * 1.15)
    dian_max = int(own_rank * 1.40)
    
    return {
        "status": "success",
        "rank": own_rank,
        "ranges": {
            "冲": {"min": chong_min, "max": chong_max, "count": 8},
            "稳": {"min": wen_min, "max": wen_max, "count": 22},
            "保": {"min": bao_min, "max": bao_max, "count": 20},
            "垫": {"min": dian_min, "max": dian_max, "count": 5}
        },
        "total": 55
    }

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=False)