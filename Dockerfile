# syntax=docker/dockerfile:1
FROM python:3.12-slim AS build
ARG WITH_VERIFIER=0
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 HF_HUB_DISABLE_TELEMETRY=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY src ./src
COPY scripts ./scripts
RUN pip install --prefix=/install .
# Sieć potrzebna tylko tutaj (build): wagi z przypiętą rewizją i weryfikacją SHA-256.
RUN PYTHONPATH=/install/lib/python3.12/site-packages python scripts/fetch_models.py /models/herbert-pii herbert
# Opcjonalny weryfikator (drugi model NER, +310 MB): docker build --build-arg WITH_VERIFIER=1
RUN if [ "$WITH_VERIFIER" = "1" ]; then PYTHONPATH=/install/lib/python3.12/site-packages python scripts/fetch_models.py /models/piitier piitier; fi

FROM python:3.12-slim
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin pg
COPY --from=build /install /usr/local
COPY --from=build /models /models
COPY NOTICE LICENSE /usr/share/doc/privacy-gateway/
ENV PG_NER=on PG_MODEL_DIR=/models/herbert-pii PG_VERIFIER_DIR=/models/piitier PG_TTL=3600 PG_MAX_CHARS=200000 \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
USER 10001
EXPOSE 8088
ENTRYPOINT ["uvicorn", "privacy_gateway.api:app", "--host", "0.0.0.0", "--port", "8088", "--no-access-log"]
