FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for paramiko (SSH/SFTP) and xdotool for key injection
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libffi-dev \
    xdotool \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create exports directory
RUN mkdir -p /app/exports

# Expose web UI port
EXPOSE 5000

# Environment variables
ENV FLASK_ENV=production
ENV PYTHONUNBUFFERED=1

# Run the application
CMD ["python", "run.py"]
