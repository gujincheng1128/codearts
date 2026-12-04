# -*- coding: utf-8 -*-
"""
测试只包含 FastAPI（不包含 uvicorn）
"""

from fastapi import FastAPI

app = FastAPI(title="Test API")

@app.get("/")
def root():
    return {"message": "Hello World"}

if __name__ == '__main__':
    print("FastAPI test successful!")