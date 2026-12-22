"""Rotas da conferência de recibos. Pessoas e dados INVENTADOS."""
import io

from openpyxl import Workbook, load_workbook

from tests.recibos_falsos import gerar_pdf, pdf_texto_qualquer, recibo

FULANO = recibo(codigo="000001", nome="FULANO DE TESTE", eventos=[("001", "Salário Base", "220:00", 3000.0, "V")],
                rodape=[3000.0, 3000.0, 0, 3000.0, 240.0, 0, 0])
BELTRANA = recibo(codigo="000002", nome="BELTRANA EXEMPLO DA ROCHA", departamento="ADMINISTRATIVO",
                  eventos=[("001", "Salário Base", "220:00", 2000.0, "V")], rodape=[2000.0, 2000.0, 0, 2000.0, 160.0, 0, 0])


def pdf(tmp_path, recibos, nome="r.pdf"):
    p = tmp_path / nome
    gerar_pdf(recibos, p)
    return p.read_bytes()


def cadastrar(client, **kw):
    d = {"nome": "Fulano de Teste", "salario": 3000.0, "forma_pagamento": "conta", "conta": "123-4", "cpf": "000.000.000-00"}
    d.update(kw)
    r = client.post("/conferencia-folha/funcionarios", json=d)
    assert r.status_code == 200, r.text
    return r.json()


def test_conferir_casa_por_nome_e_grava_codigo(client, tmp_path):
    f = cadastrar(client)
    r = client.post("/conferencia-folha/conferir", files=[("arquivos", ("r.pdf", pdf(tmp_path, [FULANO, BELTRANA]), "application/pdf"))])
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["tipo"] == "mensal" and j["competencia"] == "11/2026" and j["calendario"]["dias_uteis"] == 23
    st = {x["codigo"]: x["status"] for x in j["funcionarios"]}
    assert st == {"000001": "ok", "000002": "sem_cadastro"}
    lista = client.get("/conferencia-folha/funcionarios").json()
    assert next(x for x in lista if x["id"] == f["id"])["codigo_folha"] == "000001"


def test_correcao_substitui(client, tmp_path):
    cadastrar(client)
    errado = dict(FULANO, eventos=[("001", "Salário Base", "220:00", 2900.0, "V")], totais=(2900.0, 0), liquido=2900.0)
    r = client.post("/conferencia-folha/conferir", files=[("arquivos", ("a.pdf", pdf(tmp_path, [errado], "a.pdf"), "application/pdf"))])
    assert r.json()["totais"]["erro"] == 1 and "Fulano de Teste: Salário Base está R$ 2.900,00" in r.json()["texto_contadora"]
    r = client.post("/conferencia-folha/conferir", files=[("arquivos", ("a.pdf", pdf(tmp_path, [errado], "a.pdf"), "application/pdf")),
                                                          ("arquivos", ("b.pdf", pdf(tmp_path, [FULANO], "b.pdf"), "application/pdf"))])
    assert r.json()["totais"]["erro"] == 0 and r.json()["funcionarios"][0]["recibo"]["arquivo"] == 1


def test_calendario_informado(client, tmp_path):
    r = client.post("/conferencia-folha/conferir", data={"dias_uteis": "22", "dom_fer": "8"},
                    files=[("arquivos", ("r.pdf", pdf(tmp_path, [FULANO]), "application/pdf"))])
    assert (r.json()["calendario"]["dias_uteis"], r.json()["calendario"]["dom_fer"]) == (22, 8)


def test_pdf_invalido(client, tmp_path):
    p = tmp_path / "x.pdf"
    pdf_texto_qualquer(p)
    r = client.post("/conferencia-folha/conferir", files=[("arquivos", ("x.pdf", p.read_bytes(), "application/pdf"))])
    assert r.status_code == 422 and r.json()["detail"] == "Esse PDF não parece ser de recibos."


def test_meses_diferentes(client, tmp_path):
    out = dict(FULANO, periodo="01/10/2026 a 31/10/2026")
    r = client.post("/conferencia-folha/conferir", files=[("arquivos", ("a.pdf", pdf(tmp_path, [FULANO], "a.pdf"), "application/pdf")),
                                                          ("arquivos", ("b.pdf", pdf(tmp_path, [out], "b.pdf"), "application/pdf"))])
    assert r.status_code == 422 and "meses diferentes" in r.json()["detail"]


def test_planilha_bloqueia_com_erro_e_libera_com_forcar(client, tmp_path):
    cadastrar(client, salario=3100.0)
    arq = [("arquivos", ("r.pdf", pdf(tmp_path, [FULANO]), "application/pdf"))]
    r = client.post("/conferencia-folha/planilha", files=arq)
    assert r.status_code == 409 and "ainda tem erros" in r.json()["detail"]
    r = client.post("/conferencia-folha/planilha", data={"forcar": "true", "extras": "[]"}, files=arq)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws["A1"].value == "2º QUINZENA DE NOVEMBRO/2026" and ws["A3"].value == "Fulano de Teste" and ws["E3"].value == "123-4"


def test_planilha_com_fora_da_folha_e_extras(client, tmp_path):
    cadastrar(client)
    d = cadastrar(client, nome="Diretor Inventado", forma_pagamento="transferencia", fora_da_folha=True, valor_fixo=1000.0)
    r = client.post("/conferencia-folha/planilha",
                    data={"extras": '[{"nome": "Avulso Teste", "valor": 50, "forma": "dinheiro", "obs": "ajuda"}]',
                          "fora": '{"%d": 1200}' % d["id"]},
                    files=[("arquivos", ("r.pdf", pdf(tmp_path, [FULANO]), "application/pdf"))])
    assert r.status_code == 200, r.text
    col = {row[0].value: row for row in load_workbook(io.BytesIO(r.content)).active.iter_rows()}
    assert col["Diretor Inventado"][2].value == 1200 and col["Avulso Teste"][3].value == 50


def test_texto(client):
    r = client.post("/conferencia-folha/texto", json={"tipo": "mensal", "competencia": "11/2026",
                                                     "itens": [{"nome": "Fulano", "item": "INSS", "no_pdf": 1.0, "esperado": 2.0}]})
    assert r.json()["texto"].startswith("Oi! Conferi a folha de 11/2026")


def test_crud_e_parametros(client):
    f = cadastrar(client)
    r = client.put(f"/conferencia-folha/funcionarios/{f['id']}", json={**f, "plano_odonto": 30})
    assert r.status_code == 200 and r.json()["plano_odonto"] == 30
    assert client.delete(f"/conferencia-folha/funcionarios/{f['id']}").status_code == 200
    assert client.get("/conferencia-folha/funcionarios").json() == []
    p = client.get("/conferencia-folha/parametros").json()
    assert p["quebra_caixa_valor"] == 140.94
    assert client.put("/conferencia-folha/parametros", json={"quebra_caixa_valor": 150.0}).json()["quebra_caixa_valor"] == 150.0
    assert client.put("/conferencia-folha/parametros", json={"nao_existe": 1}).status_code == 422


def test_vincular_e_atualizar_salarios(client, tmp_path):
    f = cadastrar(client, nome="Nome Bem Diferente", salario=3000.0)
    r = client.post("/conferencia-folha/vincular", json={"codigo_folha": "000001", "nome_pdf": "FULANO DE TESTE", "funcionario_id": f["id"]})
    assert r.status_code == 200
    r = client.post("/conferencia-folha/funcionarios/atualizar-salarios", json={"itens": [{"codigo_folha": "000001", "salario": 3000.0}]})
    assert r.json() == {"atualizados": 1}
    j = client.post("/conferencia-folha/conferir", files=[("arquivos", ("r.pdf", pdf(tmp_path, [FULANO]), "application/pdf"))]).json()
    assert j["funcionarios"][0]["status"] == "ok" and j["funcionarios"][0]["nome"] == "Nome Bem Diferente"
    r = client.post("/conferencia-folha/vincular", json={"codigo_folha": "000002", "nome_pdf": "BELTRANA EXEMPLO DA ROCHA",
                                                         "funcionario_id": None, "salario": 2000.0, "cargo": "Assistente"})
    assert r.json()["nome"] == "Beltrana Exemplo da Rocha" and r.json()["codigo_folha"] == "000002"


def _xlsx(wb) -> bytes:
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_importar_planilha_folha(client):
    wb = Workbook()
    ws = wb.active
    ws.append(["2º QUINZENA DE NOVEMBRO/2026"])
    ws.append(["NOME", "STATUS", "CARGO", "SALÁRIO", "CONTA", "CPF"])
    ws.append(["Fulano de Teste", "ATIVO", "Mecânico", 100, "123-4", "000.000.000-00"])
    ws.append(["Afastado Teste", "AFASTADO", "Mecânico", 0, "9-9", "999.999.999-99"])
    ws.append(["TOTAL", None, None, "=SUM(D3:D4)"])
    ws.append([])
    ws.append(["NOME", "STATUS", "CARGO", "SALÁRIO"])
    ws.append(["Fulano de Teste", "ATIVO", "Mecânico", 50, "EM DINHEIRO"])  # avulso repetido: ignorado
    ws.append(["NOME", "STATUS", "CARGO", "SALÁRIO", "CHAVE PIX"])
    ws.append(["Beltrana Exemplo", "ATIVO", "Assistente", 10, 81985000000])
    ws.append(["PIX"])
    ws.append(["NOME", "STATUS", "CARGO", "R$", "CHAVE PIX"])
    ws.append(["Assessora Inventada", None, "Assessora", 1621, "000.111.222-33"])
    ws.append(["CHEQUE"])
    ws.append(["NOME", "STATUS", "CARGO", "R$", "CPF"])
    ws.append(["Conselheiro Inventado", "ATIVO", "conselho fiscal", 1000.0, "444.555.666-77"])
    ws.append(["TRANSFERÊNCIAS"])
    ws.append(["DIRETORIA E ASSESSORIAS", "CARGO", "VALOR", "AG", "CONTA", "CPF", "SALÁRIO"])
    ws.append(["Diretor Inventado", "Diretor", 4000, "0009", 12345, "00.000.000/0001-00", 8000])
    ws.append(["TOTAL", None, 4000])
    r = client.post("/conferencia-folha/funcionarios/importar", files={"arquivo": ("f.xlsx", _xlsx(wb), "application/octet-stream")})
    assert r.status_code == 200, r.text
    assert r.json()["criados"] == 6 and r.json()["atualizados"] == 0
    f = {x["nome"]: x for x in client.get("/conferencia-folha/funcionarios").json()}
    assert f["Fulano de Teste"]["forma_pagamento"] == "conta" and f["Fulano de Teste"]["conta"] == "123-4"
    assert f["Afastado Teste"]["status"] == "AFASTADO"
    assert f["Beltrana Exemplo"]["forma_pagamento"] == "pix" and f["Beltrana Exemplo"]["chave_pix"] == "81985000000"
    assert f["Assessora Inventada"]["fora_da_folha"] and f["Assessora Inventada"]["valor_fixo"] == 1621
    assert f["Conselheiro Inventado"]["forma_pagamento"] == "cheque" and f["Conselheiro Inventado"]["cpf"] == "444.555.666-77"
    d = f["Diretor Inventado"]
    assert (d["forma_pagamento"], d["agencia"], d["conta"], d["valor_fixo"], d["fora_da_folha"]) == ("transferencia", "0009", "12345", 4000, True)


def test_importar_planilha_conferencia(client):
    """Só completa quem já está cadastrado (a FOLHA é quem diz quem existe) e nunca mexe no salário (a aba é de 2025)."""
    cadastrar(client, nome="Fulano de Teste", salario=None)
    cadastrar(client, nome="Beltrana Exemplo", salario=None)
    wb = Workbook()
    s = wb.active
    s.title = "SALARIO"
    s.append([None, "NOME", "FUNÇÃO", "SALARIO 2025", 0.4, "INSALUBRIDADE", "QUEBRA DE CAIXA", "PERICULOSIDADE", "PASSAGEM"])
    s.append([1, "Fulano de Teste", "Mecânico", 2900.0, 1160.0, 162.1, None, None, 174.0])
    s.append([2, "Beltrana Exemplo", "Auxiliar administrativo Aprendiz", 800, 320.0, None, 134.52, 227.7, 0, "sem passagem"])
    s.append([3, "Ex Funcionario Antigo", "Porteiro", 1621])
    pl = wb.create_sheet("PLANOS")
    pl.append(["NOME", "ODONTOLOGICO", "SAÚDE"])
    pl.append(["Fulano Teste", 30, 200.0])
    r = client.post("/conferencia-folha/funcionarios/importar", files={"arquivo": ("c.xlsx", _xlsx(wb), "application/octet-stream")})
    assert r.json()["criados"] == 0 and r.json()["atualizados"] == 2 and r.json()["nao_casados"] == ["Ex Funcionario Antigo"]
    f = {x["nome"]: x for x in client.get("/conferencia-folha/funcionarios").json()}
    a = f["Fulano de Teste"]
    assert (a["salario"], a["insalubridade"], a["tem_passagem"], a["plano_odonto"], a["plano_saude"]) == (None, True, True, 30, 200.0)
    b = f["Beltrana Exemplo"]
    assert (b["aprendiz"], b["quebra_caixa"], b["periculosidade"], b["tem_passagem"]) == (True, True, True, False)
    assert len(f) == 2


def test_importar_folha_marca_aprendiz(client):
    wb = Workbook()
    ws = wb.active
    ws.append(["NOME", "STATUS", "CARGO", "SALÁRIO", "CONTA", "CPF"])
    ws.append(["Jovem Inventado", "ATIVO", "Aprendiz ADM", 300, "1-1", "0"])
    client.post("/conferencia-folha/funcionarios/importar", files={"arquivo": ("f.xlsx", _xlsx(wb), "application/octet-stream")})
    assert client.get("/conferencia-folha/funcionarios").json()[0]["aprendiz"] is True


def test_reimportar_folha_nao_desmarca_aprendiz(client):
    cadastrar(client, nome="Jovem Inventado", aprendiz=True)
    wb = Workbook()
    ws = wb.active
    ws.append(["NOME", "STATUS", "CARGO", "SALÁRIO", "CONTA", "CPF"])
    ws.append(["Jovem Inventado", "ATIVO", "Auxiliar", 300, "1-1", "0"])
    client.post("/conferencia-folha/funcionarios/importar", files={"arquivo": ("f.xlsx", _xlsx(wb), "application/octet-stream")})
    assert client.get("/conferencia-folha/funcionarios").json()[0]["aprendiz"] is True


def test_porcentagens_no_cadastro(client):
    f = cadastrar(client, fgts_pct=0.05, passagem_pct=0.03)
    assert (f["fgts_pct"], f["passagem_pct"], f["periculosidade_pct"], f["insalubridade_pct"]) == (0.05, 0.03, None, None)
    r = client.put(f"/conferencia-folha/funcionarios/{f['id']}", json={**f, "fgts_pct": 8})
    assert r.status_code == 422


def test_vincular_marca_aprendiz_pelo_cargo(client):
    r = client.post("/conferencia-folha/vincular", json={"codigo_folha": "000009", "nome_pdf": "JOVEM INVENTADO",
                                                         "cargo": "Jovem Aprendiz", "salario": 800})
    assert r.json()["aprendiz"] is True


def test_casamento_exato_vem_antes_do_aproximado(client, tmp_path):
    """MARIA (nova, sem cadastro) aparece antes de MARIO no PDF: não pode ficar com o cadastro do Mario."""
    mario = cadastrar(client, nome="Mario Silva Santos", conta="111-1")
    maria = recibo(codigo="000010", nome="MARIA SILVA SANTOS", eventos=[("001", "Salário Base", "220:00", 3000.0, "V")])
    mario_r = recibo(codigo="000011", nome="MARIO SILVA SANTOS", eventos=[("001", "Salário Base", "220:00", 3000.0, "V")])
    j = client.post("/conferencia-folha/conferir", files=[("arquivos", ("r.pdf", pdf(tmp_path, [maria, mario_r]), "application/pdf"))]).json()
    st = {x["codigo"]: (x["status"], x["funcionario_id"]) for x in j["funcionarios"]}
    assert st["000011"][1] == mario["id"] and st["000010"] == ("sem_cadastro", None)


def test_quem_recebe_sem_recibo_so_casa_com_nome_igual(client, tmp_path):
    """Nome parecido não captura quem recebe sem recibo; nome igual é a mesma pessoa (ex.: funcionário pago por transferência)."""
    d = cadastrar(client, nome="Fulana de Testes", fora_da_folha=True, valor_fixo=1000.0)
    j = client.post("/conferencia-folha/conferir", files=[("arquivos", ("r.pdf", pdf(tmp_path, [FULANO]), "application/pdf"))]).json()
    assert j["funcionarios"][0]["funcionario_id"] is None
    assert next(x for x in client.get("/conferencia-folha/funcionarios").json() if x["id"] == d["id"])["fora_da_folha"] is True
    e = cadastrar(client, nome="Fulano de Teste", fora_da_folha=True, valor_fixo=800.0, forma_pagamento="transferencia")
    j = client.post("/conferencia-folha/conferir", files=[("arquivos", ("r.pdf", pdf(tmp_path, [FULANO]), "application/pdf"))]).json()
    assert j["funcionarios"][0]["funcionario_id"] == e["id"]
    assert next(x for x in client.get("/conferencia-folha/funcionarios").json() if x["id"] == e["id"])["fora_da_folha"] is False


def test_parametros_validados(client):
    assert client.put("/conferencia-folha/parametros", json={"quebra_caixa_valor": None}).status_code == 422
    assert client.put("/conferencia-folha/parametros", json={"feriados_extras": ["12/03"]}).status_code == 422
    assert client.put("/conferencia-folha/parametros", json={"feriados_extras": ["03-12", "2026-06-24"]}).status_code == 200
    assert client.get("/conferencia-folha/parametros").json()["quebra_caixa_valor"] == 140.94


def test_reimportar_folha_nao_marca_de_novo_quem_tem_recibo(client):
    f = cadastrar(client, nome="Porteiro Inventado", codigo_folha="000050")
    wb = Workbook()
    ws = wb.active
    ws.append(["TRANSFERÊNCIAS"])
    ws.append(["DIRETORIA E ASSESSORIAS", "CARGO", "VALOR", "AG", "CONTA", "CPF"])
    ws.append(["Porteiro Inventado", "Porteiro", 800, "0001", "1-1", "000.000.000-00"])
    client.post("/conferencia-folha/funcionarios/importar", files={"arquivo": ("f.xlsx", _xlsx(wb), "application/octet-stream")})
    x = next(x for x in client.get("/conferencia-folha/funcionarios").json() if x["id"] == f["id"])
    assert x["fora_da_folha"] is False and x["forma_pagamento"] == "transferencia"


def test_conferir_devolve_paginas(client, tmp_path):
    j = client.post("/conferencia-folha/conferir", files=[("arquivos", ("r.pdf", pdf(tmp_path, [FULANO, BELTRANA]), "application/pdf"))]).json()
    assert j["paginas"] == [["000001", "000002"]]


def test_criar_todos_de_uma_vez_e_sem_duplicar(client):
    cadastrar(client, nome="Já Cadastrado", codigo_folha="000001")
    itens = [{"codigo_folha": "000001", "nome_pdf": "JA CADASTRADO"},
             {"codigo_folha": "000002", "nome_pdf": "NOVA INVENTADA", "cargo": "Jovem Aprendiz", "salario": 800}]
    assert client.post("/conferencia-folha/criar-todos", json=itens).json() == {"criados": 1}
    assert client.post("/conferencia-folha/criar-todos", json=itens).json() == {"criados": 0}
    lista = {f["codigo_folha"]: f for f in client.get("/conferencia-folha/funcionarios").json()}
    assert len(lista) == 2 and lista["000002"]["aprendiz"] is True and lista["000002"]["salario"] == 800
