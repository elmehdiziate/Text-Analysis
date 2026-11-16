FROM python:3.12-slim

# Print logs straight away so they show up in Cloud Logging
ENV PYTHONUNBUFFERED=1
WORKDIR /app

# Install dependencies first so Docker can reuse this layer between deploys
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud Run tells the container which port to use through $PORT.
# 1 worker with 8 threads: the threads wait on the analyser, so they are cheap.
# 120 s timeout so big batches with cold starts are not cut off (default is 30 s).
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 120 app:app