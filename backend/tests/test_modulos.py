import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import config, modulos


def subir(*ativos):
    app = FastAPI()
    modulos.registrar(app, list(ativos))
    return TestClient(app)


def test_ler_ignora_comentarios_e_recusa_nome_errado():
    assert modulos.ler("# nota\n\nfolha  # Folha\r\n#estoque\n Caixinha \nfolha\n") == ["folha", "caixinha"]
    with pytest.raises(ValueError, match="estoqe"):
        modulos.ler("folha\nestoqe")


def test_todo_modulo_sobe_sozinho():
    for m in modulos.MODULOS:
        assert len(subir(m).get("/openapi.json").json()["paths"]) > 0


def test_modulo_fora_da_lista_nao_tem_rota():
    c = subir("extrato")
    assert set(c.get("/openapi.json").json()["paths"]) == {"/comparador/comparar", "/comparador/xlsx"}
    assert c.get("/estoque/produtos").status_code == 404


def test_resumos_sem_tapa_buraco_mantem_o_login_da_area_restrita(monkeypatch):
    monkeypatch.setattr(config, "RAIOX_SENHA", "segredo")
    c = subir("resumos")
    assert c.post("/raiox/login", json={"senha": "segredo"}).status_code == 200
    assert c.get("/raiox/meses").status_code == 404
    assert c.get("/resumos/custos").status_code == 403  # existe, mas pede o token
