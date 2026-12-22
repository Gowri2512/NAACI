FROM python:3.11-slim

WORKDIR /app

COPY worker/requirements.txt ./worker/requirements.txt

RUN pip install --no-cache-dir -r ./worker/requirements.txt

COPY worker/ ./worker/
COPY database/ ./database/

CMD ["python", "-u", "worker/quote_poller.py"]
