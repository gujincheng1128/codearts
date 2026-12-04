# -*- coding: utf-8 -*-
"""
高考志愿填报系统 - 推荐服务 API
提供分数查询、志愿推荐等核心业务功能
"""

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import sqlite3
import pandas as pd
import os
import sys
import tempfile
import random

app = FastAPI(title="高考志愿填报系统推荐 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_base_dir() -> str:
    """获取应用程序基础目录（支持 PyInstaller 打包）"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()
DB_PATH = os.path.join(BASE_DIR, 'Database', 'gaokao.db')


def get_db_connection():
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


class ScoreQuery(BaseModel):
    score: int
    province: str
    subject_type: str


class RecommendationRequest(BaseModel):
    score: int
    rank: int
    subject_type: str
    province: str
    preferred_region: Optional[str] = None
    preferred_major: Optional[str] = None


class RecommendationV2Request(BaseModel):
    score: int
    rank: int
    subject_type: str
    province: str
    plan_type: str = "稳妥型"
    batch: str = "本科批"


@app.get("/")
def root():
    """API 根路径"""
    return {"message": "高考志愿填报系统推荐 API", "version": "1.0.0"}


@app.post("/api/score/rank")
def get_rank_by_score(query: ScoreQuery):
    """根据分数查询位次"""
    if not query.score or query.score < 0 or query.score > 750:
        raise HTTPException(status_code=400, detail="分数必须在 0-750 之间")
    if not query.province:
        raise HTTPException(status_code=400, detail="省份不能为空")
    if query.subject_type not in ["物理类", "历史类"]:
        raise HTTPException(status_code=400, detail="选考类型必须为 物理类 或 历史类")
    
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT Score, SegmentCount, CumulativeRank
            FROM ScoreSegments
            WHERE Year = 2025 AND Province = ? AND SubjectType = ? AND Score = ?
        """, (query.province, query.subject_type, query.score))
        
        row = cursor.fetchone()
        
        if row:
            return {
                "score": row["Score"],
                "segment_count": row["SegmentCount"],
                "cumulative_rank": row["CumulativeRank"]
            }
        return {"error": "未找到该分数对应的数据"}
    finally:
        conn.close()


@app.post("/api/recommendation/generate")
def generate_recommendation(request: RecommendationRequest):
    """生成志愿推荐（基础版）"""
    _validate_recommendation_request(request)
    
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        results = []
        
        own_rank = request.rank
        
        chong_min = int(own_rank * 0.60)  
        chong_max = int(own_rank * 0.80)
        wen_min = int(own_rank * 0.80)
        wen_max = int(own_rank * 1.05)
        bao_min = int(own_rank * 1.05)
        bao_max = int(own_rank * 1.15)
        dian_min = int(own_rank * 1.15)
        dian_max = int(own_rank * 1.40)
        
        levels = [
            ("冲", chong_min, chong_max, 0.30, 0.50, 8),
            ("稳", wen_min, wen_max, 0.60, 0.80, 22),
            ("保", bao_min, bao_max, 0.80, 1.10, 20),
            ("垫", dian_min, dian_max, 1.10, 1.30, 5)
        ]
        
        for level, min_rank, max_rank, prob_min, prob_max, limit in levels:
            cursor.execute("""
                SELECT CollegeCode, CollegeName, MajorCode, MajorName,
                       AdmissionScore, MinRank, PlanCount, SubjectRequirement
                FROM AdmissionLines
                WHERE Year = 2025 AND Province = ? AND MinRank BETWEEN ? AND ?
                ORDER BY MinRank ASC
                LIMIT ?
            """, (request.province, min_rank, max_rank, limit))

            count = 0
            for row in cursor.fetchall():
                if count >= limit:
                    break
                probability = random.uniform(prob_min, prob_max)
                results.append({
                    "level": level,
                    "university_code": row["CollegeCode"],
                    "university_name": row["CollegeName"],
                    "major_code": row["MajorCode"],
                    "major_name": row["MajorName"],
                    "admission_score": row["AdmissionScore"],
                    "admission_rank": row["MinRank"],
                    "probability": round(probability, 2),
                    "plan_count": row["PlanCount"],
                    "subject_requirement": row["SubjectRequirement"],
                    "rank_gap_percent": round((row["MinRank"] - own_rank) / own_rank * 100, 1)
                })
                count += 1
        
        level_order = {"冲": 0, "稳": 1, "保": 2, "垫": 3}
        results.sort(key=lambda x: (level_order[x["level"]], x["rank_gap_percent"]))
        
        return {"recommendations": results, "total": len(results), "own_rank": own_rank}
    finally:
        conn.close()


@app.post("/api/recommendation/v2/generate")
def generate_recommendation_v2(request: RecommendationV2Request):
    """生成智能志愿推荐（进阶版）- 黑龙江专用位次判定标准"""
    if not request.score or request.score < 0 or request.score > 750:
        raise HTTPException(status_code=400, detail="分数必须在 0-750 之间")
    if not request.rank or request.rank < 0:
        raise HTTPException(status_code=400, detail="位次必须大于 0")
    if request.subject_type not in ["物理类", "历史类"]:
        raise HTTPException(status_code=400, detail="选考类型必须为 物理类 或 历史类")
    if not request.province:
        raise HTTPException(status_code=400, detail="省份不能为空")
    
    own_rank = request.rank
    
    if request.plan_type == "冲刺型":
        rush_count, stable_count, safe_count, cushion_count = 12, 28, 10, 5
    else:
        rush_count, stable_count, safe_count, cushion_count = 8, 22, 20, 5
    
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT ControlScore FROM ProvinceControlLines
            WHERE SubjectType = ? AND BatchType = '本科批'
            ORDER BY Year DESC LIMIT 1
        """, (request.subject_type,))
        row = cursor.fetchone()
        control_line = row["ControlScore"] if row else (360 if "物理" in request.subject_type else 410)

        cursor.execute("""
            SELECT Score, CumulativeRank FROM ScoreSegments
            WHERE SubjectType = ? AND Province LIKE ?
            ORDER BY Score DESC
        """, (request.subject_type, request.province.replace("省", "%")))
        rank_cache = {r["Score"]: r["CumulativeRank"] for r in cursor.fetchall()}

        cursor.execute("""
            SELECT l.UniversityCode, l.UniversityName, l.GroupCode, l.GroupName, l.AdmissionScore,
                   m.major_code, m.major_name, m.plan_count, m.tuition, m.subjects
            FROM AdmissionLines l
            JOIN heilongjiang_majors m ON l.UniversityCode = m.university_code AND l.GroupCode = m.group_code
            WHERE l.Year = (SELECT MAX(Year) FROM AdmissionLines WHERE SubjectType = ?)
              AND l.SubjectType = ? AND l.Province LIKE ?
              AND m.major_name IS NOT NULL AND m.major_name != '' AND m.plan_count != '0'
              AND m.source LIKE ?
        """, (request.subject_type, request.subject_type, request.province.replace("省", "%"),
              "%physics%" if "物理" in request.subject_type else "%history%"))

        candidates = []
        seen_uni_groups = set()
        
        chong_min = own_rank * 0.60
        chong_max = own_rank * 0.80
        wen_min = own_rank * 0.80
        wen_max = own_rank * 1.05
        bao_min = own_rank * 1.05
        bao_max = own_rank * 1.15
        dian_min = own_rank * 1.15
        dian_max = own_rank * 1.40

        for r in cursor.fetchall():
            key = f"{r['UniversityCode']}|{r['GroupCode']}"
            if key in seen_uni_groups:
                continue
            seen_uni_groups.add(key)

            adm_score = r["AdmissionScore"]
            adm_rank = 0
            for s in range(adm_score, 0, -1):
                if s in rank_cache:
                    adm_rank = rank_cache[s]
                    break

            if adm_rank <= 0:
                continue

            rank_ratio = adm_rank / own_rank
            rank_gap_pct = (adm_rank - own_rank) / own_rank * 100

            if chong_min <= adm_rank <= chong_max:
                level = "冲"
                prob = 0.30 + (chong_max - adm_rank) / (chong_max - chong_min) * 0.20
            elif wen_min <= adm_rank <= wen_max:
                level = "稳"
                prob = 0.60 + (wen_max - adm_rank) / (wen_max - wen_min) * 0.20
            elif bao_min <= adm_rank <= bao_max:
                level = "保"
                prob = 0.80 + (adm_rank - bao_min) / (bao_max - bao_min) * 0.30
            elif dian_min <= adm_rank <= dian_max:
                level = "垫"
                prob = 1.10 + (adm_rank - dian_min) / (dian_max - dian_min) * 0.20
            else:
                continue

            candidates.append({
                "university_code": r["UniversityCode"],
                "university_name": r["UniversityName"],
                "group_code": r["GroupCode"],
                "group_name": r["GroupName"],
                "major_code": r["major_code"],
                "major_name": r["major_name"],
                "admission_score": adm_score,
                "admission_rank": adm_rank,
                "probability": round(min(1.30, max(0.30, prob)), 2),
                "level": level,
                "plan_count": r["plan_count"] or "0",
                "tuition": r["tuition"] or "—",
                "subject_requirement": r["subjects"] or "",
                "rank_gap_percent": round(rank_gap_pct, 1),
                "rank_ratio": round(rank_ratio, 3)
            })

        uni_all_majors = {}
        for c in candidates:
            uni = c["university_name"]
            if uni not in uni_all_majors:
                uni_all_majors[uni] = []
            existing = [m for m in uni_all_majors[uni] if m["majorName"] == c["major_name"]]
            if not existing:
                uni_all_majors[uni].append({
                    "majorName": c["major_name"],
                    "planCount": c["plan_count"],
                    "tuition": c["tuition"],
                    "subjectRequirement": c["subject_requirement"]
                })

        taken_unis = set()
        results = []

        def take_level(level, count):
            level_candidates = [c for c in candidates if c["level"] == level and c["university_name"] not in taken_unis]
            level_candidates.sort(key=lambda x: x["admission_rank"])
            taken = []
            for c in level_candidates:
                if c["university_name"] in taken_unis:
                    continue
                taken_unis.add(c["university_name"])
                taken.append(c)
                if len(taken) >= count:
                    break
            return taken

        results.extend(take_level("冲", rush_count))
        results.extend(take_level("稳", stable_count))
        results.extend(take_level("保", safe_count))
        results.extend(take_level("垫", cushion_count))

        for r in results:
            uni = r["university_name"]
            r["availableMajors"] = uni_all_majors.get(uni, [])

        level_counts = {
            "冲": len([r for r in results if r["level"] == "冲"]),
            "稳": len([r for r in results if r["level"] == "稳"]),
            "保": len([r for r in results if r["level"] == "保"]),
            "垫": len([r for r in results if r["level"] == "垫"])
        }

        return {
            "recommendations": results,
            "total": len(results),
            "own_rank": own_rank,
            "plan_type": request.plan_type,
            "level_counts": level_counts,
            "control_line": control_line
        }
    finally:
        conn.close()


@app.post("/api/import/score-segment")
async def import_score_segment(file: UploadFile = File(...)):
    """导入一分一段表（Excel）"""
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="请上传有效的文件")
    
    filename = file.filename.strip()
    if not filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="只支持 Excel 文件")
    
    with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="上传的文件内容为空")
        tmp.write(content)
        temp_path = tmp.name
    
    try:
        df = pd.read_excel(temp_path)
        
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            
            for _, row in df.iterrows():
                cursor.execute("""
                    INSERT INTO ScoreSegments (Year, Province, SubjectType, Score, SegmentCount, CumulativeRank)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (2025, "黑龙江省", "物理类", int(row['分数']), int(row['人数']), int(row['累计人数'])))
            
            conn.commit()
        finally:
            conn.close()
        
        return {"message": f"成功导入 {len(df)} 条数据"}
    
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/api/parse/pdf-plan")
async def parse_pdf_plan(file: UploadFile = File(...)):
    """解析招生计划PDF"""
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="请上传有效的文件")
    
    filename = file.filename.strip()
    if not filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="只支持 PDF 文件")
    
    with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="上传的文件内容为空")
        tmp.write(content)
        temp_path = tmp.name
    
    try:
        import pdfplumber
        
        results = []
        with pdfplumber.open(temp_path) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    for row in table[1:]:
                        if len(row) >= 5:
                            results.append({
                                "college_code": row[0],
                                "college_name": row[1],
                                "major_code": row[2] if len(row) > 2 else "",
                                "major_name": row[3] if len(row) > 3 else "",
                                "plan_count": row[4] if len(row) > 4 else ""
                            })
        
        return {
            "message": f"成功解析 {len(results)} 条记录",
            "data": results
        }
    
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@app.get("/api/statistics/dashboard")
def get_dashboard_statistics():
    """获取仪表盘统计数据"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        stats = {}
        
        cursor.execute("SELECT COUNT(*) FROM Universities")
        stats["university_count"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(DISTINCT MajorCode) FROM AdmissionLines")
        stats["major_count"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM Users")
        stats["user_count"] = cursor.fetchone()[0]
        
        return stats
    finally:
        conn.close()


def _validate_recommendation_request(request: RecommendationRequest):
    """验证推荐请求参数"""
    if not request.score or request.score < 0 or request.score > 750:
        raise HTTPException(status_code=400, detail="分数必须在 0-750 之间")
    if not request.rank or request.rank < 0:
        raise HTTPException(status_code=400, detail="位次必须大于 0")
    if request.subject_type not in ["物理类", "历史类"]:
        raise HTTPException(status_code=400, detail="选考类型必须为 物理类 或 历史类")
    if not request.province:
        raise HTTPException(status_code=400, detail="省份不能为空")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)