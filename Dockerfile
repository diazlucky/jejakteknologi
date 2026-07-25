FROM python:3.12-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Cloud Run injects PORT at runtime (default 8080) and expects the
# container to listen on it. Using shell form (not exec/array form)
# so $PORT is actually expanded — array-form CMD would send the
# literal string "$PORT" to gunicorn and the container would fail
# to bind, which Cloud Run reports as a failed health check.
ENV PORT=8080
EXPOSE 8080

CMD gunicorn --bind 0.0.0.0:$PORT --timeout 300 --workers 1 app:app
