import pytest

from app.recibos import ReciboInvalido, juntar, ler_recibos
from tests.recibos_falsos import gerar_pdf, pdf_texto_qualquer, recibo

MENSAL = recibo(eventos=[("001", "Salário Base", "102:40", 1026.67, "V"), ("106", "Insalubridade 10%", None, 75.65, "V"),
                         ("107", "Adicional Noturno 20%", 50.5, 155.84, "V"), ("420", "Repouso Remunerado", None, 47.43, "V"),
                         ("105", "Vale Transporte", None, 61.60, "D"), ("903", "INSS Folha", None, 95.00, "D")],
                rodape=[2200.0, 1305.59, 7.50, 1305.59, 104.44, 600.0, 0])
OUTRA = recibo(codigo="000888", nome="BELTRANA EXEMPLO DA ROCHA", cargo="Assistente administrativo", departamento="ADMINISTRATIVO",
               eventos=[("001", "Salário Base", "220:00", 2000.0, "V"), ("606", "Adiantamento", None, 800.0, "D"),
                        ("903", "INSS Folha", None, 155.68, "D")], rodape=[2000.0, 2000.0, 7.78, 2000.0, 160.0, 0, 0])


def gerar(tmp_path, recibos, nome="r.pdf"):
    p = tmp_path / nome
    gerar_pdf(recibos, p)
    return p


def test_mensal(tmp_path):
    r = ler_recibos(gerar(tmp_path, [MENSAL]))
    assert r["tipo"] == "mensal" and r["competencia"] == "11/2026"
    rec = r["recibos"][0]
    assert (rec["codigo"], rec["nome"], rec["cargo"], rec["departamento"]) == ("000999", "FULANO DE TESTE", "Borracheiro II", "OFICINA")
    e = rec["eventos"]
    assert [x["codigo"] for x in e] == ["001", "106", "107", "420", "105", "903"]  # só a 1ª via
    assert round(e[0]["referencia"], 3) == 102.667 and e[0]["valor"] == 1026.67 and e[0]["tipo"] == "V"
    assert e[2]["referencia"] == 50.5 and e[1]["referencia"] is None
    assert e[4]["tipo"] == "D" and e[4]["descricao"] == "Vale Transporte"
    assert rec["total_vencimentos"] == 1305.59 and rec["total_descontos"] == 156.60 and rec["liquido"] == 1148.99
    assert (rec["salario_base"], rec["contrib_inss"], rec["base_fgts"], rec["fgts"], rec["base_irrf"]) == (2200.0, 1305.59, 1305.59, 104.44, 600.0)
    assert rec["pagina"] == 0 and rec["ferias"] is False


def test_13(tmp_path):
    r13 = recibo(periodo="01/12/2026 a 31/12/2026", eventos=[("005", "2a. Parcela Décimo Terceiro Salário", 12.0, 3000.0, "V"),
                                                              ("608", "1a. Parcela de Décimo Terceiro", None, 1500.0, "D")])
    r = ler_recibos(gerar(tmp_path, [r13]))
    assert r["tipo"] == "13_2" and r["competencia"] == "12/2026"
    assert r["recibos"][0]["eventos"][0]["referencia"] == 12.0


def test_ferias(tmp_path):
    rf = recibo(eventos=[("001", "Salário Base", "014:40", 150.0, "V")], obs="Férias de 03/11/2026 até 02/12/2026 Dia(s) 28 (205:20)")
    rec = ler_recibos(gerar(tmp_path, [rf]))["recibos"][0]
    assert rec["ferias"] is True and rec["obs"].startswith("Férias de 03/11/2026")
    assert [x["codigo"] for x in rec["eventos"]] == ["001"]


def test_afastado_sem_eventos(tmp_path):
    rec = ler_recibos(gerar(tmp_path, [recibo(eventos=[], liquido=0.0)]))["recibos"][0]
    assert rec["eventos"] == [] and rec["liquido"] == 0.0


def test_varias_paginas(tmp_path):
    r = ler_recibos(gerar(tmp_path, [MENSAL, OUTRA]))
    assert [x["codigo"] for x in r["recibos"]] == ["000999", "000888"] and r["recibos"][1]["pagina"] == 1


def test_juntar_correcao(tmp_path):
    orig = ler_recibos(gerar(tmp_path, [MENSAL, OUTRA], "a.pdf"))
    corr = dict(OUTRA, eventos=OUTRA["eventos"] + [("630", "Plano Odontológico - Mens.", None, 30.0, "D")])
    corr = ler_recibos(gerar(tmp_path, [recibo(**{k: corr[k] for k in ("codigo", "nome", "cargo", "departamento", "eventos", "rodape")})], "b.pdf"))
    j = juntar([orig, corr])
    assert [x["codigo"] for x in j["recibos"]] == ["000999", "000888"]
    assert j["recibos"][0]["arquivo"] == 0 and j["recibos"][1]["arquivo"] == 1
    assert j["recibos"][1]["eventos"][-1]["codigo"] == "630"


def test_juntar_meses_diferentes(tmp_path):
    a = ler_recibos(gerar(tmp_path, [MENSAL], "a.pdf"))
    b = ler_recibos(gerar(tmp_path, [dict(MENSAL, periodo="01/10/2026 a 31/10/2026")], "b.pdf"))
    with pytest.raises(ReciboInvalido, match="meses diferentes"):
        juntar([a, b])


def test_nao_e_recibo(tmp_path):
    p = tmp_path / "x.pdf"
    pdf_texto_qualquer(p)
    with pytest.raises(ReciboInvalido, match="não parece ser de recibos"):
        ler_recibos(p)


def test_aviso_na_linha_dos_totais(tmp_path):
    """O aviso do empréstimo sai na mesma altura da linha de totais; os totais não podem se perder."""
    r = recibo(eventos=[("001", "Salário Base", "220:00", 1800.0, "V"), ("639", "Empréstimo (Crédito Trabalhador) Parc. 1/10", None, 100.0, "D"),
                        ("639", "Empréstimo (Crédito Trabalhador) Parc. 2/10", None, 200.0, "D")],
               obs="Contate a instituição financeira para quitar o valor restante: R$ 50,00.")
    p = tmp_path / "e.pdf"
    gerar_pdf([r], p)
    rec = ler_recibos(p)["recibos"][0]
    assert (rec["total_vencimentos"], rec["total_descontos"]) == (1800.0, 300.0)
    assert rec["obs"].startswith("Contate a instituição") and "1.800,00" not in rec["obs"]
    assert [e["codigo"] for e in rec["eventos"]] == ["001", "639", "639"]


def test_pagina_nao_lida_vira_aviso(tmp_path):
    from reportlab.pdfgen import canvas
    p = tmp_path / "m.pdf"
    gerar_pdf([MENSAL], tmp_path / "a.pdf")
    c = canvas.Canvas(str(p))
    c.drawString(50, 800, "Continuação do recibo sem cabeçalho")
    c.save()
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    for f in (tmp_path / "a.pdf", p):
        for pg in PdfReader(str(f)).pages:
            w.add_page(pg)
    junto = tmp_path / "j.pdf"
    with open(junto, "wb") as fh:
        w.write(fh)
    r = ler_recibos(junto)
    assert len(r["recibos"]) == 1 and r["paginas_ignoradas"] == [2]


def test_juntar_tipos_diferentes(tmp_path):
    mensal = ler_recibos(gerar(tmp_path, [dict(MENSAL, periodo="01/12/2026 a 31/12/2026")], "a.pdf"))
    r13 = recibo(periodo="01/12/2026 a 31/12/2026", eventos=[("005", "2a. Parcela Décimo Terceiro Salário", 12.0, 3000.0, "V")])
    treze = ler_recibos(gerar(tmp_path, [r13], "b.pdf"))
    with pytest.raises(ReciboInvalido, match="tipos diferentes"):
        juntar([mensal, treze])
    afastado = ler_recibos(gerar(tmp_path, [recibo(codigo="000777", periodo="01/12/2026 a 31/12/2026", eventos=[], liquido=0.0)], "c.pdf"))
    assert juntar([treze, afastado])["tipo"] == "13_2"  # correção só com afastado é aceita


def test_juntar_devolve_quem_esta_em_cada_pagina(tmp_path):
    """A tela usa isso para trocar de funcionário quando a pessoa rola o PDF."""
    orig = ler_recibos(gerar(tmp_path, [MENSAL, OUTRA], "a.pdf"))
    corr = ler_recibos(gerar(tmp_path, [OUTRA], "b.pdf"))
    assert juntar([orig, corr])["paginas"] == [["000999", "000888"], ["000888"]]
