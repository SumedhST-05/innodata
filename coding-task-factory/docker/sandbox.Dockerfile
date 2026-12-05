# Isolated execution image for running untrusted candidate solutions and evaluation tests.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir \
    pytest>=8.3.0 \
    pytest-cov>=5.0.0 \
    hypothesis>=6.100.0 \
    fastapi>=0.115.0 \
    pydantic>=2.9.0 \
    sqlalchemy>=2.0.36 \
    httpx>=0.27.0

RUN groupadd --gid 10001 runner && \
    useradd --uid 10001 --gid 10001 --create-home --shell /bin/bash runner

USER 10001:10001
WORKDIR /workspace

CMD ["pytest"]
