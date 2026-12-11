# Image dùng chung cho mọi nơi chạy Docker (VPS, Cloud Run, máy có GPU...).
# Trên Modal không cần file này – dùng deploy/modal_app.py.
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ffmpeg libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-mock.txt ./
RUN pip install --no-cache-dir -r requirements.txt
RUN git clone --depth 1 https://github.com/nwpu-zxr/VadCLIP /opt/VadCLIP \
    && cd /opt/VadCLIP/src && python -c "from clip import clip; clip.load('ViT-B/16', device='cpu')"
COPY backend backend
COPY frontend frontend
ENV VADCLIP_ROOT=/opt/VadCLIP CHECKPOINT_DIR=/data/checkpoints SAMPLES_DIR=/data/samples DATA_DIR=/data/cache PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT}"]
