# API image. The web app is a separate Next.js build (see docs/DEPLOY.md).
# Secrets and DATABASE_URL come from the host environment. Nothing here is a credential.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY backend/requirements.txt /srv/requirements.txt
RUN pip install --no-cache-dir -r /srv/requirements.txt

COPY backend /srv
ENV PYTHONUNBUFFERED=1
EXPOSE 8421

# DATABASE_URL (or KAAMSETU_DATABASE_URL) is read at process start.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8421"]
