FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/shared:/app/backend

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY shared /app/shared
COPY backend /app/backend
COPY data/artifacts/metadata.json /app/data/artifacts/metadata.json
COPY data/artifacts-encoded /app/data/artifacts-encoded
RUN python - <<'PY'
import base64
from pathlib import Path
for encoded in Path('/app/data/artifacts-encoded').glob('*.b64'):
    target = Path('/app/data/artifacts') / encoded.name.removesuffix('.b64')
    target.write_bytes(base64.b64decode(encoded.read_text()))
PY

EXPOSE 8000
CMD ["sh", "-c", "cd /app/backend && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
