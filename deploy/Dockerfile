FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer libreoffice-calc libreoffice-impress ffmpeg calibre fonts-dejavu fonts-liberation \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements/requirements.txt /tmp/forma-requirements.txt
RUN pip install --no-cache-dir -r /tmp/forma-requirements.txt
COPY src ./src
RUN useradd --create-home forma && mkdir -p /app/storage/jobs && chown forma:forma /app/storage/jobs
WORKDIR /app/src/backend
USER forma
EXPOSE 8765
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
