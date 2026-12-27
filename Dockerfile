FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY server.py service.py control.py index.html app.js style.css ./
USER 10001:10001
HEALTHCHECK --interval=20s --timeout=5s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://localhost:8000/ready',timeout=3)"]
CMD ["uvicorn","service:app","--host","0.0.0.0","--port","8000","--no-proxy-headers","--limit-concurrency","64","--no-access-log"]

