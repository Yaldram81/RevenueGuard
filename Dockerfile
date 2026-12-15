FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Explicit copies preserve Python package and data paths.
COPY serve.py .
COPY revenueguard ./revenueguard
COPY enterprise ./enterprise
COPY static ./static
COPY sql ./sql
COPY outputs ./outputs
ENV RG_OUTPUT=/app/outputs
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "serve:app", "--host", "0.0.0.0", "--port", "8000"]
