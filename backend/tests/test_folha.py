import pytest


def test_pdf_invalido(client):
    r = client.post("/folha/processar", files={"arquivo": ("x.pdf", b"nao e pdf", "application/pdf")},
                    data={"centro_custo": "ADM04"})
    assert r.status_code == 422


def test_vincular_apelido(client):
    from sqlalchemy import select  # noqa: F401
    eventos = client.get("/eventos", params={"q": "Hora Extra 50%"}).json()
    r = client.post(f"/eventos/{eventos[0]['id']}/apelidos", json={"nome": "Hora Extra 60%"})
    assert r.status_code == 201 and r.json()["apelidos"] == ["Hora Extra 60%"]
    assert client.post(f"/eventos/{eventos[0]['id']}/apelidos", json={"nome": "hora extra 60%"}).status_code == 409


def test_lote_todos_com_erro(client):
    files = [("arquivos", ("x.pdf", b"nada", "application/pdf"))]
    assert client.post("/folha/lote/csv", files=files).status_code == 422


@pytest.mark.parametrize("nome,centro", [
    ("Relatório COOPERNORTE Administrativo 08-2026.pdf", "ADM01"), ("Relatório_COOPERNORTE_Coleta_08-2026.pdf", "ADM02"),
    ("Relat#U00f3rio COOPERNORTE Oficina 08-2026.pdf", "ADM04"), ("folha POSTO agosto.pdf", "ADM03"),
    ("Folha Administração.pdf", "ADM01"), ("almoxarifado.pdf", "ADM05")])
def test_centro_pelo_nome_do_arquivo(db, nome, centro):
    from app.folha import departamentos, sugerir_centro_por_arquivo
    from app.seed.carregar import carregar
    carregar(db)
    assert sugerir_centro_por_arquivo(departamentos(db), nome).codigo == centro


def test_codigo_do_item_tem_3_digitos():
    from app.folha import codigo_item
    assert [codigo_item(c) for c in (70, 75, 9, 501, 520)] == ["*070", "*075", "*009", "501", "520"]


def test_socios_reconhecido_pelo_departamento_ou_nome():
    import pandas as pd
    from app.folha import detectar_grupo
    df = pd.DataFrame(columns=["Tipo", "Código", "Nome", "Ativos", "Total"])  # layout com coluna Ativos
    assert detectar_grupo(df, "DEPARTAMENTO UNICO") == "conselho"
    assert detectar_grupo(df, "XYZ", "Relatório Folha COOPERNORTE Sócios.pdf") == "conselho"
    assert detectar_grupo(df, "OFICINA", "Relatório Oficina.pdf") == "folha"
