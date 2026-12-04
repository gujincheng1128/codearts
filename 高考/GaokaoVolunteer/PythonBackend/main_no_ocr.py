# -*- coding: utf-8 -*-
"""
高考志愿填报系统 - Python 后端（不含OCR版本）
"""

import os
import sys
import sqlite3
from typing import Optional, List

from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI(title="高考志愿填报系统 API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

BASE_DIR = get_base_dir()
DB_PATH = os.path.join(BASE_DIR, 'Database', 'gaokao.db')

def get_db_connection():
    return sqlite3.connect(DB_PATH)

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
    
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        levels = [
            ("冲", chong_min, chong_max, 0.30, 0.50, 8),
            ("稳", wen_min, wen_max, 0.60, 0.80, 22),
            ("保", bao_min, bao_max, 0.80, 1.10, 20),
            ("垫", dian_min, dian_max, 1.10, 1.30, 5)
        ]
        
        all_recommendations = []
        total_collected = 0
        
        for level_name, rank_min, rank_max, prob_min, prob_max, target_count in levels:
            cursor.execute('''
                SELECT code, name, city, MIN(last_year_rank) as min_rank, MAX(last_year_rank) as max_rank
                FROM universities
                WHERE last_year_rank BETWEEN ? AND ?
                ORDER BY ABS(last_year_rank - ?)
                LIMIT ?
            ''', (rank_min, rank_max, own_rank, target_count))
            
            results = cursor.fetchall()
            
            for row in results:
                if total_collected >= 55:
                    break
                code, name, city, min_rank, max_rank = row
                avg_rank = (min_rank + max_rank) / 2 if min_rank and max_rank else own_rank
                probability = 1.0 - (avg_rank - own_rank) / (own_rank * 0.5) if avg_rank >= own_rank else 1.0 - (own_rank - avg_rank) / (own_rank * 0.5)
                probability = max(prob_min, min(prob_max, probability))
                
                all_recommendations.append({
                    "level": level_name,
                    "university_code": code,
                    "university_name": name,
                    "city": city,
                    "last_year_rank": int(avg_rank),
                    "probability": round(probability * 100, 2)
                })
                total_collected += 1
            
            if total_collected >= 55:
                break
        
        return {
            "status": "success",
            "rank": own_rank,
            "total": len(all_recommendations),
            "recommendations": all_recommendations
        }
    finally:
        conn.close()

@app.get("/api/universities/count")
def get_university_count():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM universities')
        count = cursor.fetchone()[0]
        return {"count": count}
    finally:
        conn.close()

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=False)