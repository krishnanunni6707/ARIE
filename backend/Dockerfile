FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir --timeout 600 --retries 5 \
    --index-url https://download.pytorch.org/whl/cpu torch==2.9.1

COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 600 --retries 5 -r requirements.txt

COPY app ./app
COPY alembic.ini .
COPY migrations ./migrations
COPY scripts ./scripts

EXPOSE 8000

CMD ["sh", "-c", "alembic -c alembic.ini upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"]
