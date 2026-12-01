# For local/container runs (not used by the Vercel deploy). FastAPI also serves public/.
# docker build -t ai-brand-assistant .
# docker run --rm -p 8000:8000 --env-file .env ai-brand-assistant
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

RUN useradd -m -u 1000 user
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=user app ./app
COPY --chown=user public ./public

USER user
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
