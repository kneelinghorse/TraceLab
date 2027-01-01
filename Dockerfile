FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Install production Python dependencies at the versions constraints.txt pins.
# That file is what the dependency watch audits, so every package this project asks
# for is installed at an audited version. pip, setuptools and wheel come with the
# base image; they are not pinned here and the watch does not audit them.
COPY pyproject.toml constraints.txt ./
RUN pip install --no-cache-dir -c constraints.txt .

# Copy application code
COPY . .

# Expose port
EXPOSE 8000

# Run the application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

