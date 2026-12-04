# 微信云托管 Python 容器镜像
FROM python:3.11-slim

WORKDIR /app

# 先装依赖（利用镜像缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 再拷贝代码与示例数据
COPY gaokao_app ./gaokao_app
COPY builtin_data.json .
COPY main.py .
COPY start.sh .

RUN chmod +x start.sh

EXPOSE 8080

CMD ["./start.sh"]
