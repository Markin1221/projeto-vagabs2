"""Planilha de pagamento. Pessoas e dados INVENTADOS."""
import io

from openpyxl import load_workbook

from app.folha_pagamento_xlsx import gerar_planilha


def f(id, nome, forma, **kw):
    d = {"id": id, "nome": nome, "cargo": "Cargo " + nome.split()[0], "forma_pagamento": forma, "conta": "", "cpf": "",
         "chave_pix": "", "agencia": "", "banco_obs": "", "fora_da_folha": False, "valor_fixo": None, "ordem": 1000}
    d.update(kw)
    return d


FUNCS = [f(1, "Fulano de Teste", "conta", conta="12345-6", cpf="000.000.000-00", ordem=2),
         f(2, "Beltrana Exemplo", "pix", chave_pix="00000000000"),
         f(3, "Ciclano Rocha", "transferencia", agencia="0001", conta="99-9", cpf="111.111.111-11", banco_obs="104 POUPANÇA"),
         f(4, "Diretor Inventado", "transferencia", fora_da_folha=True, valor_fixo=3000.0, agencia="0002", conta="77-7", cpf="22.222.222/0001-22"),
         f(5, "Aninha Conta", "conta", conta="555-5", cpf="333.333.333-33", ordem=1)]


def conf(tipo="mensal", competencia="11/2026"):
    def fu(codigo, fid, liq, situacao="ATIVO", nome="X"):
        return {"codigo": codigo, "nome": nome, "situacao": situacao, "funcionario_id": fid,
                "recibo": {"liquido": liq, "cargo": "Cargo do PDF", "nome": nome.upper()}}
    return {"tipo": tipo, "competencia": competencia, "funcionarios": [
        fu("000001", 1, 1000.0), fu("000002", 2, 1500.0), fu("000003", 3, 800.0, "FÉRIAS"), fu("000005", 5, 100.0),
        fu("000009", None, 50.0, nome="Novato Sem Cadastro")]}


def abrir(b):
    return load_workbook(io.BytesIO(b)).active


def linhas(ws):
    return [[c.value for c in r] for r in ws.iter_rows()]


def achar(ws, texto):
    return next(r[0].row for r in ws.iter_rows() if r[0].value == texto)


def test_bloco_conta():
    ws = abrir(gerar_planilha(conf(), FUNCS, []))
    assert ws.title == "NOVEMBRO" and ws["A1"].value == "2º QUINZENA DE NOVEMBRO/2026"
    assert [c.value for c in ws[2][:6]] == ["NOME", "STATUS", "CARGO", "SALÁRIO", "CONTA", "CPF"]
    assert [c.value for c in ws[3][:6]] == ["Aninha Conta", "ATIVO", "Cargo Aninha", 100.0, "555-5", "333.333.333-33"]  # ordem 1
    assert [c.value for c in ws[4][:4]] == ["Fulano de Teste", "ATIVO", "Cargo Fulano", 1000.0]
    assert ws["A5"].value == "Novato Sem Cadastro" and ws["C5"].value == "Cargo do PDF"
    assert ws["E5"].fill.fgColor.rgb.endswith("FFFF00")
    assert ws["A6"].value == "TOTAL" and ws["D6"].value == "=SUM(D3:D5)"
    assert isinstance(ws["F3"].value, str)
    assert "INSS" not in [c for l in linhas(ws) for c in l]


def test_blocos_pix_e_transferencias():
    ws = abrir(gerar_planilha(conf(), FUNCS, []))
    r = achar(ws, "PIX")
    assert [c.value for c in ws[r + 1][:5]] == ["NOME", "STATUS", "CARGO", "SALÁRIO", "CHAVE PIX"]
    assert [c.value for c in ws[r + 2][:5]] == ["Beltrana Exemplo", "ATIVO", "Cargo Beltrana", 1500.0, "00000000000"]
    t = achar(ws, "TRANSFERÊNCIAS")
    assert [c.value for c in ws[t + 1][:6]] == ["DIRETORIA E ASSESSORIAS", "CARGO", "VALOR", "AG", "CONTA", "CPF"]
    assert [c.value for c in ws[t + 2][:7]] == ["Ciclano Rocha", "Cargo Ciclano", 800.0, "0001", "99-9", "111.111.111-11", "104 POUPANÇA"]
    assert ws.cell(t + 3, 1).value == "Diretor Inventado" and ws.cell(t + 3, 3).value == 3000.0
    assert ws.cell(t + 4, 1).value == "TOTAL" and ws.cell(t + 4, 3).value == f"=SUM(C{t + 2}:C{t + 3})"


def test_blocos_vazios_nao_aparecem():
    ws = abrir(gerar_planilha(conf(), FUNCS, []))
    col_a = [l[0] for l in linhas(ws)]
    assert "CHEQUE" not in col_a and "EM DINHEIRO" not in col_a


def test_extras():
    extras = [{"nome": "Fulano de Teste", "status": "ATIVO", "cargo": "Cargo Fulano", "valor": 500.0, "forma": "dinheiro", "obs": "cobriu férias"}]
    ws = abrir(gerar_planilha(conf(), FUNCS, extras))
    r = achar(ws, "EM DINHEIRO")
    assert [c.value for c in ws[r + 2][:5]] == ["Fulano de Teste", "ATIVO", "Cargo Fulano", 500.0, "EM DINHEIRO"]
    assert ws.cell(r + 2, 7).value == "cobriu férias"


def test_13_sem_fora_da_folha():
    ws = abrir(gerar_planilha(conf("13_2", "12/2026"), FUNCS, []))
    assert ws["A1"].value == "2º PARCELA 13º / 2026" and ws.title == "DEZEMBRO"
    assert "Diretor Inventado" not in [l[0] for l in linhas(ws)]
