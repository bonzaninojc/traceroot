FROM python:3.12.12-slim
WORKDIR /app
COPY backend/requirements.lock ./requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY executor/app.py .
RUN mkdir -p /data
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8090"]
