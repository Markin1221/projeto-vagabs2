FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python -m compileall -q app
# menos memória reservada por thread (o plano grátis do Render tem 512 MB)
ENV MALLOC_ARENA_MAX=2 SEED_AO_SUBIR=1
EXPOSE 8000
# ao subir, a própria API cria as tabelas e carrega o seed (idempotente)
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
