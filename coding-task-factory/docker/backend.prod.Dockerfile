FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends git && \
    rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt "psycopg[binary]>=3.2.0"

COPY backend/ ./

RUN groupadd --gid 10001 ctf && \
    useradd --uid 10001 --gid 10001 --create-home ctf && \
    mkdir -p /data/repositories /generated_challenges && \
    chown -R 10001:10001 /app /data /generated_challenges

USER 10001:10001
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
