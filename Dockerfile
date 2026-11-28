
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Create Python package
RUN mkdir -p /app/app/static

# Copy backend files
COPY __init__.py config.py database.py models.py schemas.py security.py ./app/

# Copy FastAPI application
COPY main.py ./app/main.py

# Copy frontend files
COPY index.html style.css app.js admin.html ./app/static/

# Expose Render port
EXPOSE 10000

# Start FastAPI
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
