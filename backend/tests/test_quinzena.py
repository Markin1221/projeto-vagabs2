"""Quinzena: cadastros e regras. Os testes com relatórios reais ficam fora do repositório público."""


def test_seed_remove_linha_de_estorno_antiga(db):
    from app.models import LinhaQuinzena
    from app.seed.carregar import carregar
    carregar(db)
    db.add(LinhaQuinzena(codigo="estorno_acordo", ordem=99, descricao="Estorno", tipo_lancamento="CREDITO", centro="CTPAS", item=580, fonte="*08"))
    db.commit()
    carregar(db)
    assert db.query(LinhaQuinzena).filter_by(codigo="estorno_acordo").count() == 0


def test_criar_regra_que_ja_existe_na_mesma_linha_passa(client):
    corpo = {"padrao": "evento novo de teste", "linha": "salario"}
    a = client.post("/quinzena/regras", json=corpo)
    b = client.post("/quinzena/regras", json=corpo)
    assert a.status_code == 201 and b.status_code == 200
    assert b.json()["id"] == a.json()["id"] and b.json()["ja_existia"] is True
    assert sum(r["padrao"] == "EVENTO NOVO DE TESTE" for r in client.get("/quinzena/regras").json()) == 1


def test_regra_existente_em_outra_linha_explica_onde_esta(client):
    client.post("/quinzena/regras", json={"padrao": "evento novo de teste", "linha": "salario"})
    outra = next(r["linha"] for r in client.get("/quinzena/regras").json() if r["linha"] != "salario")
    r = client.post("/quinzena/regras", json={"padrao": "evento novo de teste", "linha": outra})
    assert r.status_code == 409 and "EVENTO NOVO DE TESTE" in r.json()["detail"] and "linha" in r.json()["detail"]


def test_evento_cortado_no_relatorio_casa_com_regra_mais_longa():
    from types import SimpleNamespace as R
    from app import quinzena as q
    regras = [R(padrao="INVESTIMENTO NO SISTEMA DOS PERMISSIONARIOS", linha="x"), R(padrao="PIX DOS CARROS", linha="y")]
    assert q.regra_do_evento(regras, "43482 - INVESTIMENTO NO SISTEMA").linha == "x"   # nome cortado
    assert q.regra_do_evento(regras, "43482 - INVESTIMENTO NO SISTEMA DOS PERMISSIONARIOS - EXTRA").linha == "x"  # o de sempre
    assert q.regra_do_evento(regras, "43482 - PIX") is None                             # curto demais para adivinhar
    assert q.regra_do_evento(regras, "43482 - OUTRA COISA") is None


def test_seed_corrige_acordo_que_estava_como_debito(db):
    from app.models import LinhaQuinzena
    from app.seed.carregar import carregar
    carregar(db)
    db.query(LinhaQuinzena).filter_by(codigo="acordo").one().tipo_lancamento = "DEBITO"   # como estava no banco antigo
    db.commit()
    carregar(db)
    assert db.query(LinhaQuinzena).filter_by(codigo="acordo").one().tipo_lancamento == "CREDITO"


def test_editar_linha_com_os_proprios_valores_sempre_passa(client):
    for l in client.get("/quinzena/linhas").json()["linhas"]:
        corpo = {k: l[k] for k in ("descricao", "tipo_lancamento", "centro", "item", "fonte")}
        assert client.put(f"/quinzena/linhas/{l['codigo']}", json=corpo).status_code == 200, l["codigo"]


def test_editar_linha_recusa_valores_invalidos(client):
    base = {"descricao": "X", "tipo_lancamento": "CREDITO", "centro": "CTPAS", "item": 580, "fonte": None}
    assert client.put("/quinzena/linhas/acordo", json={**base, "tipo_lancamento": "TALVEZ"}).status_code == 422
    assert client.put("/quinzena/linhas/acordo", json={**base, "centro": "NAOEXISTE"}).status_code == 422
    assert client.put("/quinzena/linhas/acordo", json={**base, "item": 99999}).status_code == 422
    assert client.put("/quinzena/linhas/acordo", json={**base, "descricao": "  "}).status_code == 422
    assert client.put("/quinzena/linhas/naoexiste", json=base).status_code == 404


def _relatorio(*carros) -> bytes:
    from io import BytesIO

    from openpyxl import Workbook
    wb = Workbook(); wb.active.append(["aba sem tabela"])
    ws = wb.create_sheet()
    for l in (["Remuneração"], ["Prefixo", "1 - DIESEL", None, "2 - TAXA ADMINISTRATIVA", "Liquido"], *carros, ["Total", 999, None, 999, 999], ["401", 5, None, 5, 5]):
        ws.append(l)
    b = BytesIO(); wb.save(b)
    return b.getvalue()


def test_le_relatorio_ate_a_linha_total():
    from app import quinzena as q
    r = q.ler_relatorio(_relatorio([401, -10.5, None, 0, 100], [None, 7, 7, 7, 7], [" 0402 ", None, None, "texto", 50.25]))
    assert (r["n_carros"], r["liquido"]) == (2, 150.25)
    assert r["eventos"] == [{"nome": "1 - DIESEL", "total": -10.5, "por_carro": [{"prefixo": "401", "valor": -10.5}]},
                            {"nome": "2 - TAXA ADMINISTRATIVA", "total": 0.0, "por_carro": []}]


def test_meio_centavo_arredonda_para_baixo():
    from app.quinzena import _soma
    assert (_soma([-94.4, -0.075]), _soma([0.475, 94]), _soma([0.1, 0.2]), _soma([])) == (-94.47, 94.47, 0.3, 0.0)


def test_processa_relatorio_pela_api(client):
    r = client.post("/quinzena/processar", files=[("arquivos", ("Interbairros.xlsx", _relatorio([401, -10.5, None, 0, 100])))],
                    data={"data": "2026-03-20", "observacao": "x"}).json()["arquivos"][0]
    assert r["grupo"] == "Interbairros" and r["liquido"] == 100 and r["n_carros"] == 1
