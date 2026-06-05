FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .
COPY caddy_auth.py .

# Main API on 8000, Caddy auth helper on 9000
CMD ["sh", "-c", \
  "uvicorn main:app --host 0.0.0.0 --port 8000 & \
   uvicorn caddy_auth:auth --host 0.0.0.0 --port 9000"]
