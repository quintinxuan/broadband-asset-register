FROM python:3.12-slim

WORKDIR /app
ENV PYTHONPATH=/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic
COPY deploy/entrypoint.sh /app/deploy/entrypoint.sh
RUN sed -i 's/\r$//' /app/deploy/entrypoint.sh && chmod 755 /app/deploy/entrypoint.sh
ENTRYPOINT ["/app/deploy/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=172.28.0.0/24"]
