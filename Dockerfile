FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py translate_srt.py video_utils.py ./
COPY subforge subforge/
COPY templates templates/
COPY static static/

ENV PYTHONUNBUFFERED=1
ENV HOST=0.0.0.0
ENV PORT=5055
ENV USE_WAITRESS=1

EXPOSE 5055

RUN useradd -m -u 1000 appuser && \
    mkdir -p /app/data && \
    chown -R appuser:appuser /app
USER appuser

CMD ["python", "app.py", "--serve"]
