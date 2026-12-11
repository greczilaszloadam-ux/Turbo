ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE}
# Tesseract with the Hungarian model (local OCR) + Pango/fonts for WeasyPrint PDF output
RUN apt-get update && apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-hun libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY vendor ./vendor
COPY tests ./tests
ENV ESG_DATA_DIR=/data PYTHONUNBUFFERED=1
RUN useradd -m esg && mkdir -p /data && chown esg /data
USER esg
EXPOSE 8000
CMD ["uvicorn", "app.web.main:app", "--host", "0.0.0.0", "--port", "8000"]
