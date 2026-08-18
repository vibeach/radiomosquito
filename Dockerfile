FROM python:3.12-slim

# System deps: rubberband + ffmpeg + yt-dlp deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    rubberband-cli \
    ca-certificates \
    curl \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY public/ ./public/

ENV PORT=10000
EXPOSE 10000

CMD ["gunicorn", "-w", "2", "-k", "gthread", "--threads", "4", "-t", "300", "-b", "0.0.0.0:10000", "app:app"]
