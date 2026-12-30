FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-fra tesseract-ocr-ara fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-ml.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# docker compose build --build-arg ML=true   adds the real models (CPU build of PyTorch)
ARG ML=false
RUN if [ "$ML" = "true" ]; then \
      pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
      pip install --no-cache-dir -r requirements-ml.txt; fi
COPY . .
RUN useradd --create-home app && mkdir -p /models && chown app /models
USER app
ENV HF_HOME=/models
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]