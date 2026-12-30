import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app import modulos
from app.db import Base, get_db

modulos.ATIVOS = list(modulos.MODULOS)  # os testes cobrem todos, seja qual for o modulos.txt; precisa vir antes do main
from app.main import app  # noqa: E402
from app.seed.carregar import carregar  # noqa: E402


@pytest.fixture()
def db():
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        yield s
    eng.dispose()


@pytest.fixture()
def client(db):
    carregar(db)
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()
