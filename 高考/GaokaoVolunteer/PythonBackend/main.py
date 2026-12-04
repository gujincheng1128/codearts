# -*- coding: utf-8 -*-
"""
高考志愿填报系统 - Python 后端
整合 Excel 导入 + OCR 解析功能
"""

import os
import sys
import tempfile
from typing import Optional, List

from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from excel_importer import ExcelImporter, get_base_dir
from pdf_ocr_parser import OCRParser, check_tesseract_installed, OCR_AVAILABLE
from api_service import app as api_app


def configure_tesseract() -> None:
    """配置 Tesseract OCR 路径（自动检测）"""
    try:
        import pytesseract
        
        tesseract_paths = [
            r"F:\OCR\tesseract.exe",
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"
        ]
        
        for path in tesseract_paths:
            if os.path.exists(path):
                pytesseract.pytesseract.tesseract_cmd = path
                break
    except ImportError:
        pass

configure_tesseract()

app = FastAPI(
    title="高考志愿填报系统 API",
    description="提供 Excel 导入和 OCR 解析功能",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/api", api_app)

BASE_DIR = get_base_dir()
DB_PATH = os.path.join(BASE_DIR, 'Database', 'gaokao.db')


def get_db_path() -> str:
    """确保数据库目录存在并返回数据库路径"""
    db_dir = os.path.dirname(DB_PATH)
    os.makedirs(db_dir, exist_ok=True)
    return DB_PATH


# ============ 基础接口 ============

@app.get("/")
def root():
    """API 根路径"""
    return {
        "name": "高考志愿填报系统 API",
        "version": "1.0.0",
        "endpoints": {
            "stats": "/stats - 数据库统计",
            "excel": "/excel/* - Excel 导入相关",
            "ocr": "/ocr/* - OCR 解析相关"
        }
    }


@app.get("/stats", response_model=dict)
def get_stats():
    """获取数据库统计信息"""
    try:
        importer = ExcelImporter(get_db_path())
        return importer.get_statistics()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取统计信息失败: {str(e)}")


# ============ Excel 导入接口 ============

@app.post("/excel/upload")
async def upload_excel(file: UploadFile = File(...)):
    """
    上传并导入 Excel 文件
    
    支持 .xlsx 和 .xls 格式
    自动识别列名映射
    """
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="请上传有效的文件")
    
    filename = file.filename.strip()
    if not filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="只支持 Excel 文件 (.xlsx, .xls)")
    
    with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="上传的文件内容为空")
        tmp.write(content)
        tmp_path = tmp.name
    
    try:
        importer = ExcelImporter(get_db_path())
        result = importer.import_from_excel(tmp_path)
        return {"status": "success", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导入失败: {str(e)}")
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@app.get("/excel/sheets")
def list_sheets(path: str):
    """列出 Excel 文件的所有工作表"""
    if not path or not isinstance(path, str):
        raise HTTPException(status_code=400, detail="文件路径不能为空")
    
    path = path.strip()
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"文件不存在: {path}")
    
    try:
        importer = ExcelImporter(get_db_path())
        sheets = importer.get_sheet_names(path)
        return {"sheets": sheets}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取工作表失败: {str(e)}")


@app.get("/excel/preview/{import_id}")
def preview_import(import_id: str, limit: int = Query(100, le=1000)):
    """预览导入的数据"""
    if not import_id or not isinstance(import_id, str):
        raise HTTPException(status_code=400, detail="导入ID不能为空")
    
    try:
        importer = ExcelImporter(get_db_path())
        df = importer.get_import_preview(import_id.strip())
        return {"data": df.head(limit).to_dict(orient='records')}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取预览失败: {str(e)}")


# ============ OCR 解析接口 ============

@app.get("/ocr/status", response_model=dict)
def ocr_status():
    """检查 OCR 状态"""
    installed, message = check_tesseract_installed()
    return {
        "ocr_available": OCR_AVAILABLE,
        "tesseract_installed": installed,
        "message": message
    }


@app.post("/ocr/parse-pdf")
async def parse_pdf_ocr(
    file: UploadFile = File(...),
    start_page: int = Query(0, description="起始页码（0-indexed）", ge=0),
    end_page: Optional[int] = Query(None, description="结束页码（不包含）"),
    dpi: int = Query(300, description="图像分辨率", ge=150, le=600),
    save_to_db: bool = Query(False, description="是否保存到数据库")
):
    """
    使用 OCR 解析 PDF 文件
    
    **前提条件**: 需要先安装 Tesseract OCR
    下载地址: https://github.com/UB-Mannheim/tesseract/wiki
    
    安装步骤:
    1. 下载 tesseract-ocr-w64-setup-5.x.x.exe
    2. 安装时勾选 "Additional language data" -> "Chinese - Simplified"
    3. 将安装路径添加到系统 PATH
    """
    installed, message = check_tesseract_installed()
    if not installed:
        raise HTTPException(status_code=400, detail=message)
    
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
        tmp_path = tmp.name
    
    try:
        parser = OCRParser()
        records = parser.parse_pdf_range(tmp_path, start_page, end_page, dpi)
        
        result = {
            "total_records": len(records),
            "records": [
                {
                    "type": r.record_type,
                    "university_code": r.university_code,
                    "university_name": r.university_name,
                    "group_code": r.group_code,
                    "major_code": r.major_code,
                    "major_name": r.major_name,
                    "duration": r.duration,
                    "plan_count": r.plan_count,
                    "tuition": r.tuition
                }
                for r in records[:100]
            ]
        }
        
        if save_to_db and records:
            db_result = parser.save_to_database(records, get_db_path())
            result["db_save"] = db_result
        
        return {"status": "success", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"解析失败: {str(e)}")
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@app.post("/ocr/batch-parse")
async def batch_parse_pdfs(
    files: List[UploadFile] = File(...),
    dpi: int = Query(300, ge=150, le=600)
):
    """
    批量解析多个 PDF 文件
    
    返回每个文件的解析统计
    """
    installed, message = check_tesseract_installed()
    if not installed:
        raise HTTPException(status_code=400, detail=message)
    
    if not files or len(files) == 0:
        raise HTTPException(status_code=400, detail="请至少上传一个文件")
    
    parser = OCRParser()
    results = []
    
    for file in files:
        if not file or not file.filename:
            results.append({"filename": None, "error": "无效的文件"})
            continue
        
        filename = file.filename.strip()
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name
        
        try:
            records = parser.parse_pdf_range(tmp_path, dpi=dpi)
            results.append({
                "filename": filename,
                "records": len(records),
                "status": "success"
            })
        except Exception as e:
            results.append({
                "filename": filename,
                "error": str(e),
                "status": "failed"
            })
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
    
    return {"results": results}


# ============ 错误处理 ============

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """全局异常处理"""
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "error": str(exc),
            "error_type": type(exc).__name__,
            "message": "服务器内部错误，请联系管理员"
        }
    )


# ============ 启动配置 ============

if __name__ == '__main__':
    import uvicorn
    import logging
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info"
    )
