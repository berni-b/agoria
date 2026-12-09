FROM python:3.11-slim

WORKDIR /app

# Install dependencies at build time; source is mounted at runtime via volume,
# so code changes don't require a rebuild.
COPY pyproject.toml README.md LICENSE ./
COPY agoria/ ./agoria/
RUN pip install --no-cache-dir ".[eval]"

ENTRYPOINT ["python", "eval/run.py"]
