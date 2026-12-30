from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (registra as tabelas)
from . import acesso, config, licenca, modulos
from .config import CORS_ORIGENS
from .db import SessionLocal, engine, preparar_banco
from .seed.carregar import carregar

@asynccontextmanager
async def ciclo_de_vida(_):
    """Cria as tabelas que ainda não existem (ex.: tabela nova após uma atualização), sem apagar dados."""
    try:
        preparar_banco(engine)
        licenca.registrar_webhook()  # pede à Central para mandar as mensagens direto pro VAGABS
        if config.SEED_AO_SUBIR:
            with SessionLocal() as db:
                carregar(db)
    except Exception as e:  # banco fora do ar: a API sobe mesmo assim e os erros aparecem nas rotas
        print("Aviso: não consegui preparar o banco:", e)
    yield


app = FastAPI(title="VAGABS API", version="0.1.0", lifespan=ciclo_de_vida)
app.middleware("http")(acesso.exigir_token)  # antes do CORS: o CORS precisa ficar por fora para responder 401 com os cabeçalhos
app.middleware("http")(licenca.exigir_licenca)  # licença vencida responde 503; também dentro do CORS
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGENS, allow_methods=["*"], allow_headers=["*"], max_age=7200,  # o navegador não repete o OPTIONS a cada chamada
                   expose_headers=["Content-Disposition"])  # o navegador só deixa ler o nome do arquivo baixado com isso
app.include_router(acesso.router)
app.include_router(licenca.router)
modulos.registrar(app, modulos.ATIVOS)


@app.get("/saude")
async def saude():
    return {"status": "ok", "protegido": bool(config.SENHA_ACESSO), "modulos": modulos.ATIVOS, **licenca.saude()}
