"""Gera PDFs de recibos no mesmo layout do sistema da contadora, com pessoas INVENTADAS (nada de dado real aqui)."""
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

W, H = A4


def recibo(codigo="000999", nome="FULANO DE TESTE", cargo="Borracheiro II", departamento="OFICINA",
           periodo="01/11/2026 a 30/11/2026", eventos=(), totais=None, liquido=None, rodape=None, obs=""):
    """eventos: [(cod, descricao, referencia|None, valor, "V"|"D")] com valores em float; o resto é calculado."""
    v = round(sum(e[3] for e in eventos if e[4] == "V"), 2)
    d = round(sum(e[3] for e in eventos if e[4] == "D"), 2)
    return {"codigo": codigo, "nome": nome, "cargo": cargo, "departamento": departamento, "periodo": periodo,
            "eventos": list(eventos), "totais": totais or (v, d), "liquido": round(v - d, 2) if liquido is None else liquido,
            "rodape": rodape or [0, v, 0, v, 0, 0, 0], "obs": obs}


def br(x) -> str:
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _via(c, r, y0):
    """Desenha uma via; y0 = deslocamento do topo (0 na 1ª via, ~420 na 2ª)."""
    def txt(x, top, s, direita=False, tam=7):
        y = H - (top + y0) - tam * 0.8
        c.setFont("Helvetica", tam)
        (c.drawRightString if direita else c.drawString)(x, y, s)
    txt(46, 29, "03573 COOPERNORTE"); txt(341, 30, "Demonstrativo de Pagamento de Salário")
    txt(48, 42, "AFONSO OLINDENSE, 420")
    txt(48, 54, r["periodo"]); txt(208, 54, r["departamento"]); txt(443, 54, "00.000.000/0001-00")
    txt(44, 69, f'{r["codigo"]} {r["nome"]}'); txt(538, 69, r["cargo"], direita=True)
    txt(53, 86, "Cód."); txt(159, 86, "Descrição"); txt(288, 86, "Referência"); txt(373, 86, "Vencimentos"); txt(477, 86, "Descontos")
    top = 98
    for cod, desc, ref, val, tipo in r["eventos"]:
        txt(52, top, cod); txt(81, top, desc)
        if ref is not None:
            txt(337, top, ref if isinstance(ref, str) else br(ref).zfill(6), direita=True)
        txt(441 if tipo == "V" else 539, top, br(val), direita=True)
        top += 13.5
    if r["obs"]:
        txt(48, 294, r["obs"])  # mesma altura dos totais, como no PDF real
    txt(441, 294, br(r["totais"][0]), direita=True); txt(538, 294, br(r["totais"][1]), direita=True)
    txt(370, 315, "Valor Líquido"); txt(538, 314, br(r["liquido"]), direita=True)
    txt(83, 329, "Saldo Base"); txt(150, 329, "Sal. Contri. INSS"); txt(250, 329, "Base Cál. FGTS")
    txt(338, 329, "F.G.T.S do mês"); txt(422, 329, "Base Cálc. IRRF"); txt(504, 329, "Faixa IRRF")
    for x, val in zip([114, 196, 233, 294, 380, 466, 535], r["rodape"]):
        txt(x, 338, br(val), direita=True)
    txt(44, 353, "DECLARO TER RECEBIDO A IMPORTÂNCIA LÍQUIDA DISCRIMINADA NESTE RECIBO")
    txt(130, 378, "DATA"); txt(327, 377, "ASSINATURA DO FUNCIONÁRIO")


def gerar_pdf(recibos: list[dict], caminho) -> None:
    c = canvas.Canvas(str(caminho), pagesize=A4)
    for r in recibos:
        _via(c, r, 0)
        _via(c, r, 420)
        c.showPage()
    c.save()


def pdf_texto_qualquer(caminho) -> None:
    c = canvas.Canvas(str(caminho), pagesize=A4)
    c.drawString(50, 800, "Resumo Geral da Folha - nada de recibo aqui")
    c.save()
