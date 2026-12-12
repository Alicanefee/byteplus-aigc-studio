# One small image, no GPU: the API, the workers and the lookbook. The models run on BytePlus ModelArk.
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home app && mkdir /data && chown app /data
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 AIGC_JSON_LOGS=1
WORKDIR /app
# the invisible-watermark package imports torch; the CPU build keeps the image small
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[api,queue,governance]"
COPY configs ./configs
USER app
# runs/, outputs/ and certs/ are created here: mount a volume
WORKDIR /data
EXPOSE 8000
CMD ["uvicorn", "aigc.api:app", "--host", "0.0.0.0", "--port", "8000"]
