# Pin by digest in production: docker pull python:3.11-slim && docker inspect --format '{{index .RepoDigests 0}}' python:3.11-slim
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HOME=/models

WORKDIR /srv
RUN useradd --create-home appuser

# 1) Install heavy wheels in separate cached layers with a 300s timeout & 10 retries
RUN pip install --no-cache-dir --default-timeout=300 --retries 10 \
    --index-url https://download.pytorch.org/whl/cpu torch

RUN pip install --no-cache-dir --default-timeout=300 --retries 10 \
    numpy scipy scikit-learn sentence-transformers

COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=300 --retries 10 \
    --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

# 2) Application code + prepared data
COPY . .
RUN mkdir -p /models /srv/data/processed /srv/data/cache && chown -R appuser /models /srv/data
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health/live')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]