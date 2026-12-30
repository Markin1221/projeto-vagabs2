import pytest

from app import config, raiox
from app.routers import area_restrita as rota


@pytest.fixture()
def rx(client, monkeypatch):
    monkeypatch.setattr(config, "RAIOX_SENHA", "troque-esta-senha")
    token = client.post("/raiox/login", json={"senha": "troque-esta-senha"}).json()["token"]
    return {"X-Raiox-Token": token}


def test_senha_do_raiox(client, monkeypatch):
    monkeypatch.setattr(config, "RAIOX_SENHA", "troque-esta-senha")
    assert client.post("/raiox/login", json={"senha": "errada"}).status_code == 403
    assert client.get("/raiox/meses").status_code == 403
    assert client.get("/raiox/meses", headers={"X-Raiox-Token": "x"}).status_code == 403
    assert client.post("/raiox/login", json={"senha": " troque-esta-senha\n"}).status_code == 200


def test_historico_comeca_com_epoca_boa(client, rx):
    meses = client.get("/raiox/meses", headers=rx).json()
    assert [m["id"] for m in meses] == ["2025-11", "2025-12", "2026-01", "2026-02"]
    assert all(m["formato"] == "antigo" for m in meses)


def test_planilha_errada(client, rx):
    r = client.post("/raiox/analisar", files={"arquivo": ("x.xlsx", b"nao e planilha")}, headers=rx)
    assert r.status_code == 422


def _mes(mid, rot, fin, passagem, rec=None, resultado=0.0):
    return {"id": mid, "rotulo": rot, "formato": "novo", "receita": 300000, "despesas": -300000, "fixas": 250000,
            "passagem": sum(p["liq"] for p in passagem), "resultado": resultado, "financiamento": sum(g["in"] + g["out"] for g in fin),
            "finG": fin, "pass": passagem, "receitaDet": rec or [], "receitaLinhas": {}, "flags": [], "anomalias": []}


def test_completa_compensa_emprestimo_entre_meses():
    jun = _mes("2026-06", "jun/26", [{"g": "Conta do Posto", "in": 0, "out": -100000, "n": 1}],
               [{"n": "FORNECEDORES A PAGAR DDA", "in": 50000, "out": -90000, "liq": -40000}])
    jul = _mes("2026-07", "jul/26", [{"g": "Conta do Posto", "in": 100000, "out": 0, "n": 1}],
               [{"n": "FORNECEDORES A PAGAR DDA", "in": 60000, "out": -20000, "liq": 40000}])
    c = raiox.analise_completa([jun, jul])
    posto = next(x for x in c["contas"] if x["g"] == "Conta do Posto")
    assert posto["aberto"] == 0 and [m["acum"] for m in posto["meses"]] == [-100000, 0]
    assert "completa:posto" not in {f["key"] for f in c["flags"]}
    assert c["passagem"][0]["situacao"] == "compensou"
    assert "completa:compensou" in {f["key"] for f in c["flags"]}


def test_completa_divida_que_nao_volta():
    jun = _mes("2026-06", "jun/26", [{"g": "Conta garantida (crédito do banco)", "in": 300000, "out": 0, "n": 1}],
               [{"n": "REPASSE AO PERMISSIONARIO", "in": 100, "out": -60000, "liq": -59900}])
    jul = _mes("2026-07", "jul/26", [], [{"n": "REPASSE AO PERMISSIONARIO", "in": 0, "out": 0, "liq": 0}])
    c = raiox.analise_completa([jun, jul])
    chaves = {f["key"] for f in c["flags"]}
    assert "completa:garantida" in chaves and "completa:passagem:REPASSE AO PERMISSIONARIO" in chaves
    assert c["dividaEmAberto"] == 300000


def test_completa_quinzena_paga_no_mes_seguinte_nao_falta():
    det = lambda linha, q, lag, v: {"d": "05/07/2026", "linha": linha, "ref": f"{q}ª quinz. x", "lag": lag, "v": v}  # noqa: E731
    jun = _mes("2026-06", "jun/26", [], [], rec=[det(l, q, 1, 1) for l in raiox.LINHAS for q in "12"])  # todo maio
    jul = _mes("2026-07", "jul/26", [], [], rec=[det(l, "1", 1, 1) for l in raiox.LINHAS])  # só 1ª de junho
    c = raiox.analise_completa([jun, jul])
    esperado = {(l, "2ª quinz. jun/26") for l in raiox.LINHAS} | {(l, "1ª quinz. jul/26") for l in raiox.LINHAS[:2]}
    assert {(f["linha"], f["ref"]) for f in c["faltando"]} == esperado


def test_sem_senha_definida_a_aba_fica_fechada(client, monkeypatch):
    monkeypatch.setattr(config, "RAIOX_SENHA", "")
    assert client.post("/raiox/login", json={"senha": ""}).status_code == 403
    assert client.get("/raiox/meses", headers={"X-Raiox-Token": rota._token()}).status_code == 403
