FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    "fastapi>=0.115.0" \
    "uvicorn[standard]>=0.32.0" \
    "stripe>=11.0.0" \
    "pydantic-settings>=2.6.0" \
    "jinja2>=3.1.0" \
    "python-multipart>=0.0.12" \
    "sqlalchemy[asyncio]>=2.0" \
    "asyncpg>=0.29" \
    "python-dotenv>=1.0"

COPY app/ app/

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
