FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models \
    SENTENCE_TRANSFORMERS_HOME=/models

WORKDIR /app

COPY requirements.txt requirements-nemo.txt requirements-local-embeddings.txt ./
RUN pip install -r requirements.txt

# Optional NeMo Guardrails (extra LLM-based checks). Build with --build-arg INSTALL_NEMO=false to leave it out;
# the app then runs without it and logs one line saying the NeMo rails are skipped.
# Build tools are installed only for this step in case a dependency has to compile.
ARG INSTALL_NEMO=true
RUN if [ "$INSTALL_NEMO" = "true" ]; then \
      apt-get update && apt-get install -y --no-install-recommends build-essential \
      && pip install -r requirements-nemo.txt \
      && apt-get purge -y build-essential && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*; \
    fi

# Local embeddings are only needed with EMBED_PROVIDER=local. The default (OpenAI) needs no model in the
# image. Build with --build-arg EMBED_PROVIDER=local --build-arg EMBED_MODEL=... to bake one in.
ARG EMBED_PROVIDER=openai
ARG EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2
RUN if [ "$EMBED_PROVIDER" = "local" ]; then \
      pip install torch --index-url https://download.pytorch.org/whl/cpu \
      && pip install -r requirements-local-embeddings.txt \
      && python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${EMBED_MODEL}')"; \
    fi

COPY app ./app
COPY scripts ./scripts

RUN useradd --system --uid 10001 --create-home helloq && chown -R helloq /app /models
USER helloq

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"

# With OpenAI embeddings a worker is light (about 150 MB plus NeMo, if installed). With local embeddings each
# worker loads its own copy of the model (~300 MB).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-1} --proxy-headers"]
