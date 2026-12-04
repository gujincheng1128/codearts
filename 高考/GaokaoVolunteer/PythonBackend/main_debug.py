# -*- coding: utf-8 -*-
"""
高考志愿填报系统 - Python 后端（调试版本）
"""

import os
import sys
import tempfile
import logging
from typing import Optional, List

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    filename='app_debug.log'
)

logger = logging.getLogger(__name__)

try:
    logger.info("Step 1: Importing modules...")
    
    from fastapi import FastAPI, UploadFile, File, HTTPException, Query
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse
    
    logger.info("Step 1.1: FastAPI imported")
    
    from excel_importer import ExcelImporter, get_base_dir
    
    logger.info("Step 1.2: excel_importer imported")
    
    from pdf_ocr_parser import OCRParser, check_tesseract_installed, OCR_AVAILABLE
    
    logger.info("Step 1.3: pdf_ocr_parser imported")
    
    from api_service import app as api_app
    
    logger.info("Step 1.4: api_service imported")
    
    def configure_tesseract() -> None:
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
                    logger.info(f"Tesseract path set to: {path}")
                    break
        except ImportError:
            logger.warning("pytesseract not available")
            pass

    configure_tesseract()
    
    logger.info("Step 2: Creating app...")
    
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
    
    logger.info("Step 3: Configuring paths...")
    
    BASE_DIR = get_base_dir()
    logger.info(f"BASE_DIR: {BASE_DIR}")
    
    DB_PATH = os.path.join(BASE_DIR, 'Database', 'gaokao.db')
    logger.info(f"DB_PATH: {DB_PATH}")
    
    def get_db_path() -> str:
        db_dir = os.path.dirname(DB_PATH)
        os.makedirs(db_dir, exist_ok=True)
        return DB_PATH

    @app.get("/")
    def root():
        return {
            "name": "高考志愿填报系统 API",
            "version": "1.0.0",
            "endpoints": {
                "stats": "/stats - 数据库统计",
                "excel": "/excel/* - Excel 导入相关",
                "ocr": "/ocr/* - OCR 解析相关",
                "api": "/api/* - 推荐服务相关"
            }
        }

    @app.get("/stats", response_model=dict)
    def get_stats():
        try:
            importer = ExcelImporter(get_db_path())
            return importer.get_statistics()
        except Exception as e:
            logger.error(f"get_stats error: {e}")
            raise HTTPException(status_code=500, detail=f"获取统计信息失败: {str(e)}")

    @app.post("/excel/upload")
    async def upload_excel(file: UploadFile = File(...)):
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
            logger.error(f"upload_excel error: {e}")
            raise HTTPException(status_code=500, detail=f"导入失败: {str(e)}")
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    @app.get("/excel/sheets")
    def list_sheets(path: str):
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
            logger.error(f"list_sheets error: {e}")
            raise HTTPException(status_code=500, detail=f"获取工作表失败: {str(e)}")

    @app.get("/ocr/status", response_model=dict)
    def ocr_status():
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
            logger.error(f"parse_pdf_ocr error: {e}")
            raise HTTPException(status_code=500, detail=f"解析失败: {str(e)}")
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    @app.exception_handler(Exception)
    async def global_exception_handler(request, exc):
        logger.error(f"Global exception: {exc}")
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": str(exc),
                "error_type": type(exc).__name__,
                "message": "服务器内部错误，请联系管理员"
            }
        )

    logger.info("Step 4: Starting server...")

    if __name__ == '__main__':
        import uvicorn
        
        logger.info("Starting uvicorn server...")
        
        uvicorn.run(
            app,
            host="127.0.0.1",
            port=8000,
            reload=False,
            log_level="info"
        )
        
        logger.info("Server stopped")

except Exception as e:
    logger.error(f"Startup error: {e}", exc_info=True)
    print(f"Startup error: {e}")
    raise
