from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (registra as tabelas)
from . import acesso, config, licenca
from .config import CORS_ORIGENS
from .db import SessionLocal, engine, preparar_banco
from .routers import caixinha, centros_custo, conferencia_folha, estoque, orcamento, pagamentos, classificador, comparador, eventos, folha, quinzena, raiox, resumos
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
app.include_router(centros_custo.router)
app.include_router(eventos.router)
app.include_router(folha.router)
app.include_router(classificador.router)
app.include_router(comparador.router)
app.include_router(quinzena.router)
app.include_router(raiox.router)
app.include_router(resumos.router)
app.include_router(caixinha.router)
app.include_router(pagamentos.router)
app.include_router(estoque.router)
app.include_router(orcamento.router)
app.include_router(conferencia_folha.router)


@app.get("/saude")
async def saude():
    return {"status": "ok", "protegido": bool(config.SENHA_ACESSO), **licenca.saude()}
