FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/invites.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py .
COPY invite_tracker ./invite_tracker

# SQLite database lives on a volume so counts survive restarts
RUN useradd --create-home bot && mkdir -p /data && chown bot /data
USER bot
VOLUME ["/data"]

# Long-polling bot: no port needs to be exposed
CMD ["python", "bot.py"]
