"""Planilha de pagamento no formato das planilhas "FOLHA" (bloco conta, depois dinheiro, PIX, cheque e transferências)."""
import io

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from .nomes import nome_pessoa

MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
AMARELO = PatternFill("solid", fgColor="FFFF00")
NEGRITO = Font(bold=True)
MOEDA = "#,##0.00"


def titulo(tipo: str, competencia: str) -> str:
    mes, ano = competencia.split("/")
    if tipo == "13_2":
        return f"2º PARCELA 13º / {ano}"
    if tipo == "13_1":
        return f"1º PARCELA 13º / {ano}"
    return f"2º QUINZENA DE {MESES[int(mes) - 1]}/{ano}"


def _pessoas(conf: dict, funcs: list[dict], extras: list[dict]) -> list[dict]:
    """Lista única: quem tem recibo, quem é fora da folha (só no mensal) e as linhas avulsas."""
    por_id = {f["id"]: f for f in funcs}
    out = []
    for fu in conf["funcionarios"]:
        f = por_id.get(fu.get("funcionario_id"))
        r = fu["recibo"]
        out.append({"nome": f["nome"] if f else nome_pessoa(fu.get("nome") or r.get("nome")), "status": fu["situacao"],
                    "cargo": (f or {}).get("cargo") or r.get("cargo", ""), "valor": r["liquido"],
                    "forma": f["forma_pagamento"] if f else "conta", "f": f or {}, "obs": "", "fora": False,
                    "ordem": (f["ordem"] if f else 10**6), "sem_cadastro": f is None})
    if conf["tipo"] == "mensal":
        for f in funcs:
            if f.get("fora_da_folha") and f.get("valor_fixo"):
                out.append({"nome": f["nome"], "status": "ATIVO", "cargo": f.get("cargo", ""), "valor": float(f["valor_fixo"]),
                            "forma": f["forma_pagamento"], "f": f, "obs": "", "fora": True, "ordem": f.get("ordem", 1000),
                            "sem_cadastro": False})
    for e in extras:
        out.append({"nome": e["nome"], "status": e.get("status", "ATIVO"), "cargo": e.get("cargo", ""), "valor": float(e["valor"]),
                    "forma": e.get("forma", "conta"), "f": {}, "obs": e.get("obs", ""), "fora": False, "ordem": 10**7,
                    "sem_cadastro": False})
    out.sort(key=lambda p: (p["ordem"], p["nome"]))
    return out


def gerar_planilha(conf: dict, funcs: list[dict], extras: list[dict]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = MESES[int(conf["competencia"].split("/")[0]) - 1]
    ws["A1"] = titulo(conf["tipo"], conf["competencia"])
    ws["A1"].font = NEGRITO
    pessoas = _pessoas(conf, funcs, extras)
    linha = 2

    def bloco(nome, cab, membros, colunas, col_valor):
        """Escreve um bloco (título opcional, cabeçalho, pessoas, TOTAL) e devolve a linha seguinte + 3 em branco."""
        nonlocal linha
        if nome:
            ws.cell(linha, 1, nome).font = NEGRITO
            linha += 1
        for i, c in enumerate(cab, 1):
            ws.cell(linha, i, c).font = NEGRITO
        inicio = linha + 1
        for p in membros:
            linha += 1
            for i, v in enumerate(colunas(p), 1):
                if v is None or v == "":
                    continue
                cel = ws.cell(linha, i, v)
                if i == col_valor:
                    cel.number_format = MOEDA
            if p["obs"]:
                ws.cell(linha, 7, p["obs"])
            if p["sem_cadastro"]:
                for i in range(1, len(cab) + 1):
                    ws.cell(linha, i).fill = AMARELO
        linha += 1
        ws.cell(linha, 1, "TOTAL").font = NEGRITO
        letra = "ABCDEFG"[col_valor - 1]
        tot = ws.cell(linha, col_valor, f"=SUM({letra}{inicio}:{letra}{linha - 1})")
        tot.number_format, tot.font = MOEDA, NEGRITO
        linha += 4

    def de(forma, fora=None):
        return [p for p in pessoas if p["forma"] == forma and (fora is None or p["fora"] == fora)]

    def txt(v):
        return "" if v is None else str(v)

    bloco(None, ["NOME", "STATUS", "CARGO", "SALÁRIO", "CONTA", "CPF"], de("conta"),
          lambda p: [p["nome"], p["status"], p["cargo"], p["valor"], txt(p["f"].get("conta")), txt(p["f"].get("cpf"))], 4)
    if de("dinheiro"):
        bloco("EM DINHEIRO", ["NOME", "STATUS", "CARGO", "SALÁRIO"], de("dinheiro"),
              lambda p: [p["nome"], p["status"], p["cargo"], p["valor"], "EM DINHEIRO"], 4)
    if de("pix", False):
        bloco("PIX", ["NOME", "STATUS", "CARGO", "SALÁRIO", "CHAVE PIX"], de("pix", False),
              lambda p: [p["nome"], p["status"], p["cargo"], p["valor"], txt(p["f"].get("chave_pix"))], 4)
    if de("pix", True):
        bloco("PIX - FORA DA FOLHA", ["NOME", "STATUS", "CARGO", "R$", "CHAVE PIX"], de("pix", True),
              lambda p: [p["nome"], p["status"], p["cargo"], p["valor"], txt(p["f"].get("chave_pix"))], 4)
    if de("cheque"):
        bloco("CHEQUE", ["NOME", "STATUS", "CARGO", "R$", "CPF"], de("cheque"),
              lambda p: [p["nome"], p["status"], p["cargo"], p["valor"], txt(p["f"].get("cpf"))], 4)
    if de("transferencia"):
        bloco("TRANSFERÊNCIAS", ["DIRETORIA E ASSESSORIAS", "CARGO", "VALOR", "AG", "CONTA", "CPF"], de("transferencia"),
              lambda p: [p["nome"], p["cargo"], p["valor"], txt(p["f"].get("agencia")), txt(p["f"].get("conta")),
                         txt(p["f"].get("cpf")), txt(p["f"].get("banco_obs")) or None], 3)
    for col, larg in zip("ABCDEFG", [38, 12, 28, 14, 18, 20, 30]):
        ws.column_dimensions[col].width = larg
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
