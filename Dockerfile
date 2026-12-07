FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY micro/requirements.txt ./
RUN pip install --no-cache-dir \
        --index-url https://mirrors.aliyun.com/pypi/simple/ \
        --trusted-host mirrors.aliyun.com \
        -r requirements.txt

COPY micro/ ./

ENV SERVICE_APP=ui \
    SERVICE_PORT=8100

EXPOSE 8100

CMD ["sh", "-c", "uvicorn ${SERVICE_APP}:app --host 0.0.0.0 --port ${SERVICE_PORT}"]

