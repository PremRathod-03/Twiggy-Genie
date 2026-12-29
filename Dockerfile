FROM python:3.12-slim
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.11.23 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
ENV PATH="/app/.venv/bin:$PATH"
COPY seed.py .
RUN python seed.py && mkdir /store && chown 1000 /store
COPY main.py commerce.py genie.py ./
COPY web web
COPY setup_voice.py .
RUN python setup_voice.py && rm -rf data/voice
ENV DB=/store/twiggy.db PORT=8765
USER 1000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["python","-c","import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/ready', timeout=4).close()"]
CMD ["sh","-c","exec python -m uvicorn main:app --host 0.0.0.0 --port $PORT"]
