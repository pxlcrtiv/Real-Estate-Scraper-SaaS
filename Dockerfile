# Use Python 3.9 base image
FROM python:3.9-slim-buster

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    make \
    curl \
    wget \
    && rm -rf /var/lib/apt/lists/*

# Download GeoIP database with checksum verification
RUN mkdir -p /usr/share/GeoIP
RUN wget -O /tmp/GeoLite2-Country.mmdb https://download.maxmind.com/app/geoip_download?edition_id=GeoLite2-Country&license_key=YOUR_LICENSE_KEY&suffix=mmdb \
    && wget -O /tmp/GeoLite2-Country.mmdb.sha256 https://download.maxmind.com/app/geoip_download?edition_id=GeoLite2-Country&license_key=YOUR_LICENSE_KEY&suffix=mmdb.sha256 \
    && cd /tmp && sha256sum -c GeoLite2-Country.mmdb.sha256 \
    && mv /tmp/GeoLite2-Country.mmdb /usr/share/GeoIP/ \
    && rm /tmp/GeoLite2-Country.mmdb.sha256

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE 5000

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PORT=5000
ENV DEBUG=False

# Start the application
CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:5000"]
