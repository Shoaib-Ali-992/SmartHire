FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SH_DATABASE=/data/smarthire.sqlite3
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils postgresql-client \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 smarthire \
    && useradd --uid 10001 --gid smarthire --no-create-home smarthire \
    && mkdir /data \
    && chown smarthire:smarthire /data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chmod=0444 prepare_model.py ./
COPY --chmod=0444 model/* ./model/
RUN python prepare_model.py
COPY --chmod=0444 *.py ./
COPY static ./static
RUN chmod -R a+rX /app/static /app/model
USER smarthire
EXPOSE 3000
CMD ["uvicorn", "asgi:app", "--host", "0.0.0.0", "--port", "3000", "--workers", "2", "--no-access-log", "--no-proxy-headers", "--timeout-graceful-shutdown", "15"]
