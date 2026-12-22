"""Regras da conferência de recibos. Pessoas e valores INVENTADOS (o repositório é público); os esperados
foram calculados à parte com as mesmas fórmulas que bateram com os recibos reais."""
import copy

from app.conferencia_folha import (calc_fgts, calc_inss, calc_irrf, calendario, conferir, conferir_recibo,
                                   texto_contadora)
from app.seed.carregar import PARAMETROS_FOLHA_PADRAO

P = copy.deepcopy(PARAMETROS_FOLHA_PADRAO)
F = P["inss_faixas"]
NOV = {"dias_uteis": 23, "dom_fer": 7, "feriados": []}
S = 3000.0  # salário padrão dos testes


def rec(eventos, codigo="000999", nome="FULANO DE TESTE", departamento="OFICINA", salario_base=S,
        contrib=None, base_fgts=None, fgts=None, base_irrf=0.0, ferias=False, liquido=None):
    """eventos: [(cod, desc, ref, valor, V|D)]"""
    ev = [{"codigo": c, "descricao": d, "referencia": r, "valor": v, "tipo": t} for c, d, r, v, t in eventos]
    tv = round(sum(e["valor"] for e in ev if e["tipo"] == "V"), 2)
    td = round(sum(e["valor"] for e in ev if e["tipo"] == "D"), 2)
    contrib = tv if contrib is None else contrib
    base_fgts = contrib if base_fgts is None else base_fgts
    return {"pagina": 0, "codigo": codigo, "nome": nome, "cargo": "Cargo", "departamento": departamento, "eventos": ev,
            "total_vencimentos": tv, "total_descontos": td, "liquido": round(tv - td, 2) if liquido is None else liquido,
            "salario_base": salario_base, "contrib_inss": contrib, "base_fgts": base_fgts,
            "fgts": calc_fgts(base_fgts, 0.08) if fgts is None else fgts, "base_irrf": base_irrf, "faixa_irrf": 0,
            "ferias": ferias, "obs": ""}


def func(**kw):
    f = {"id": 1, "nome": "Fulano de Teste", "salario": S, "insalubridade": False, "periculosidade": False,
         "quebra_caixa": False, "tem_passagem": False, "aprendiz": False, "plano_odonto": 0, "plano_saude": 0}
    f.update(kw)
    return f


def check(checagens, item_ou_codigo):
    return next(c for c in checagens if c["codigo"] == item_ou_codigo or c["item"] == item_ou_codigo)


def sal(h="220:00", s=S):
    hh, mm = h.split(":")
    horas = int(hh) + int(mm) / 60
    return ("001", "Salário Base", horas, round(s * horas / 220, 2), "V")


# ---------- cálculos ----------
def test_inss_trunca_cada_faixa():
    # pela fórmula "× alíquota − parcela" daria 248,60 e 368,60
    assert [calc_inss(x, F) for x in (3000.0, 2000.0, 200.0, 4000.0)] == [248.58, 155.68, 15.0, 368.58]


def test_fgts_trunca():
    assert calc_fgts(2222.22, 0.08) == 177.77 and calc_fgts(812.34, 0.02) == 16.24


def test_irrf_2026():
    assert calc_irrf(3500.0, P["irrf_faixas"], P["irrf_redutor"]) == 0
    assert calc_irrf(5000.0, P["irrf_faixas"], P["irrf_redutor"]) == 0
    assert calc_irrf(10000.0, P["irrf_faixas"], P["irrf_redutor"]) == 1854.0


def test_calendario_novembro_2026():
    c = calendario("11/2026", [])
    assert (c["dias_uteis"], c["dom_fer"]) == (23, 7)


def test_calendario_feriado_extra():
    c = calendario("11/2026", ["2026-11-24"])
    assert (c["dias_uteis"], c["dom_fer"]) == (22, 8)


# ---------- mensal ----------
def test_mes_incompleto_por_horas_ok():
    ch = conferir_recibo(rec([sal("102:40", 2200.0), ("106", "Insalubridade 10%", None, 75.65, "V")], salario_base=2200.0),
                         func(salario=2200.0, insalubridade=True), "mensal", P, NOV, [])
    assert check(ch, "001")["no_pdf"] == 1026.67 and check(ch, "001")["status"] == "ok" and check(ch, "106")["status"] == "ok"


def test_salario_errado():
    ch = conferir_recibo(rec([("001", "Salário Base", 220.0, 2900.00, "V")]), func(), "mensal", P, NOV, [])
    c = check(ch, "001")
    assert c["status"] == "erro" and c["esperado"] == S and c["no_pdf"] == 2900.0


def test_salario_diferente_do_cadastro_erro_uma_vez_so():
    ch = conferir_recibo(rec([sal()]), func(salario=3100.0), "mensal", P, NOV, [])
    c = check(ch, "001")
    assert c["status"] == "erro" and c["esperado"] == 3100.0 and c["campo"] == "salario" and c["valor_pdf_cadastro"] == S
    assert not [x for x in ch if x["item"] == "Salário base"]


def test_afastado_confere_salario_do_rodape():
    ch = conferir_recibo(rec([], salario_base=4000.0, liquido=0.0, contrib=0, base_fgts=0, fgts=0), func(salario=3900.0), "mensal", P, NOV, [])
    c = check(ch, "Salário base")
    assert c["status"] == "erro" and c["campo"] == "salario"


def test_cadastro_sem_salario_pede_para_conferir():
    ch = conferir_recibo(rec([sal()]), func(salario=None), "mensal", P, NOV, [])
    c = check(ch, "Salário base")
    assert c["status"] == "conferir" and c["sugestao"] == S and c["campo"] == "salario"
    assert check(ch, "001")["status"] == "ok"


def test_noturno_e_repouso():
    ch = conferir_recibo(rec([sal(), ("107", "Adicional Noturno 20%", 50.0, 155.84, "V"), ("420", "Repouso Remunerado", None, 47.43, "V")]),
                         func(), "mensal", P, NOV, [])
    assert check(ch, "107")["status"] == "ok" and check(ch, "420")["status"] == "ok"


def test_repouso_errado():
    ch = conferir_recibo(rec([sal(), ("107", "Adicional Noturno 20%", 50.0, 155.84, "V"), ("420", "Repouso Remunerado", None, 40.00, "V")]),
                         func(), "mensal", P, NOV, [])
    assert check(ch, "420")["status"] == "erro" and check(ch, "420")["esperado"] == 47.43


def test_horas_extras():
    ch = conferir_recibo(rec([sal(s=2500.0), ("147", "Hora extra Noturna", 26 + 58 / 60, 551.59, "V"),
                              ("401", "Hora Extra 50%", 13.05, 200.00, "V")], salario_base=2500.0),
                         func(salario=2500.0), "mensal", P, NOV, [])
    assert check(ch, "147")["status"] == "ok"
    assert check(ch, "401")["status"] == "erro" and check(ch, "401")["esperado"] == 222.44


def test_periculosidade_e_quebra_de_caixa():
    ch = conferir_recibo(rec([sal(s=1800.0), ("020", "Periculosidade 30%", None, 540.00, "V"), ("108", "Quebra de Caixa", None, 134.52, "V")],
                             salario_base=1800.0), func(salario=1800.0, periculosidade=True, quebra_caixa=True), "mensal", P, NOV, [])
    assert check(ch, "020")["status"] == "ok"
    assert check(ch, "108")["status"] == "erro" and check(ch, "108")["esperado"] == 140.94


def test_adiantamento():
    ch = conferir_recibo(rec([sal(), ("606", "Adiantamento", None, 1200.00, "D")]), func(), "mensal", P, NOV, [])
    assert check(ch, "606")["status"] == "ok"


def test_feriado_multiplo_de_dias_ok():
    ch = conferir_recibo(rec([sal(), ("460", "Feriado Remunerado", None, 200.00, "V")]), func(), "mensal", P, NOV, [])
    assert check(ch, "460")["status"] == "ok"


def test_feriado_faltando_quando_colegas_receberam():
    colega = rec([sal(s=2400.0), ("460", "Feriado Remunerado", None, 160.00, "V")], codigo="000777", salario_base=2400.0)
    ch = conferir_recibo(rec([sal()]), func(), "mensal", P, NOV, [colega, colega])
    c = check(ch, "460")
    assert c["status"] == "conferir" and c["sugestao"] == 200.00 and c["no_pdf"] is None


def test_feriado_faltando_sem_colegas_nao_aparece():
    ch = conferir_recibo(rec([sal()]), func(), "mensal", P, NOV, [rec([sal()], codigo="000777")])
    assert not [c for c in ch if c["codigo"] == "460"]


def test_plano_faltando_erro():
    ch = conferir_recibo(rec([sal(s=2000.0)], salario_base=2000.0), func(salario=2000.0, plano_odonto=30), "mensal", P, NOV, [])
    c = check(ch, "630")
    assert c["status"] == "erro" and c["esperado"] == 30.0 and c["no_pdf"] is None and c["item"] == "Plano Odontológico"
    assert c["campo"] == "plano_odonto" and c["valor_pdf_cadastro"] == 0


def test_plano_faltando_de_ferias_nao_e_erro():
    r = rec([sal("014:40", 2000.0)], salario_base=2000.0, ferias=True)
    assert not [c for c in conferir_recibo(r, func(salario=2000.0, plano_odonto=60), "mensal", P, NOV, []) if c["codigo"] == "630"]


def test_plano_valor_errado():
    ch = conferir_recibo(rec([sal(), ("629", "Plano De Saúde - Mens.", None, 200.00, "D")]), func(plano_saude=600.0), "mensal", P, NOV, [])
    assert check(ch, "629")["status"] == "erro"


def test_passagem_sempre_conferir_com_sugestao():
    ch = conferir_recibo(rec([sal(s=2000.0)], salario_base=2000.0), func(salario=2000.0, tem_passagem=True), "mensal", P, NOV, [])
    c = check(ch, "105")
    assert c["status"] == "conferir" and c["sugestao"] == 120.00
    ch = conferir_recibo(rec([sal(s=2000.0), ("105", "Vale Transporte", None, 120.00, "D")], salario_base=2000.0),
                         func(salario=2000.0, tem_passagem=True), "mensal", P, NOV, [])
    assert check(ch, "105")["status"] == "conferir"


def test_inss_errado_e_ferias_conferir():
    r = rec([sal(), ("903", "INSS Folha", None, 240.00, "D")], contrib=S)
    c = check(conferir_recibo(r, func(), "mensal", P, NOV, []), "903")
    assert c["status"] == "erro" and c["esperado"] == 248.58
    r = rec([sal("014:40", 2000.0), ("903", "INSS Folha", None, 12.00, "D")], salario_base=2000.0, ferias=True)
    assert check(conferir_recibo(r, func(salario=2000.0), "mensal", P, NOV, []), "903")["status"] == "conferir"


def test_fgts_aprendiz():
    r = rec([("001", "Salário Base", 220.0, 812.34, "V")], salario_base=812.34, fgts=16.24)
    assert check(conferir_recibo(r, func(salario=812.34, aprendiz=True), "mensal", P, NOV, []), "FGTS")["status"] == "ok"
    assert check(conferir_recibo(r, func(salario=812.34), "mensal", P, NOV, []), "FGTS")["status"] == "erro"


def test_fgts_do_funcionario_vale_mais_que_a_regra():
    r = rec([sal()], fgts=150.0)
    for aprendiz in (False, True):
        c = check(conferir_recibo(r, func(fgts_pct=0.05, aprendiz=aprendiz), "mensal", P, NOV, []), "FGTS")
        assert c["status"] == "ok" and c["como"].startswith("5% de")


def test_porcentagens_do_funcionario():
    r = rec([sal(), ("020", "Periculosidade", None, 600.0, "V"), ("030", "Insalubridade", None, 324.2, "V")])
    r["eventos"][1]["codigo"] = next(c for c, v in P["codigos"].items() if v == "periculosidade")
    r["eventos"][2]["codigo"] = next(c for c, v in P["codigos"].items() if v == "insalubridade")
    ch = conferir_recibo(r, func(periculosidade_pct=0.20, insalubridade_pct=0.20), "mensal", P, NOV, [])
    assert [check(ch, n)["status"] for n in ("Periculosidade", "Insalubridade")] == ["ok", "ok"]
    ch = conferir_recibo(rec([sal()]), func(tem_passagem=True, passagem_pct=0.03), "mensal", P, NOV, [])
    assert check(ch, "105")["sugestao"] == 90.0


def test_liquido_errado():
    r = rec([sal()], liquido=2500.0)
    assert check(conferir_recibo(r, func(), "mensal", P, NOV, []), "Líquido")["status"] == "erro"


def test_codigo_desconhecido():
    ch = conferir_recibo(rec([sal(), ("777", "Coisa Nova", None, 10.0, "V")]), func(), "mensal", P, NOV, [])
    assert check(ch, "777")["status"] == "sem_regra"


def test_emprestimo_e_so_informativo():
    ch = conferir_recibo(rec([sal(), ("639", "Empréstimo Parc. 1/2", None, 10.0, "D"), ("639", "Empréstimo Parc. 3/9", None, 20.0, "D")]),
                         func(), "mensal", P, NOV, [])
    assert [c["status"] for c in ch if c["codigo"] == "639"] == ["info", "info"]


def test_mes_parcial_vira_conferir():
    r = rec([sal("110:00"), ("108", "Quebra de Caixa", None, 70.47, "V"), ("606", "Adiantamento", None, 600.0, "D")])
    ch = conferir_recibo(r, func(quebra_caixa=True, plano_odonto=30), "mensal", P, NOV, [])
    assert check(ch, "108")["status"] == "conferir" and check(ch, "606")["status"] == "conferir"
    assert check(ch, "630")["status"] == "conferir"


# ---------- 13º ----------
def test_13_noturno_avos():
    r = rec([("005", "2a. Parcela Décimo Terceiro Salário", 5.0, round(S * 5 / 12, 2), "V"),
             ("107", "Adicional Noturno 20%", 50.0, 64.94, "V")])
    ch = conferir_recibo(r, func(), "13_2", P, None, [])
    assert check(ch, "005")["status"] == "ok" and check(ch, "107")["status"] == "ok"


def test_13_medias_sao_informativas_e_funcionario_fica_ok():
    r = rec([("005", "2a. Parcela Décimo Terceiro Salário", 12.0, S, "V"), ("401", "Hora Extra 50%", 800.0, 800.0, "V"),
             ("608", "1a. Parcela de Décimo Terceiro", None, 1500.0, "D")], base_fgts=S + 800.0 - 1500.0)
    out = conferir({"tipo": "13_2", "competencia": "12/2026", "recibos": [r]}, {"000999": func()}, P)
    assert out["funcionarios"][0]["status"] == "ok" and check(out["funcionarios"][0]["checagens"], "401")["status"] == "info"


def test_13_insalubridade_avos_incompletos_conferir():
    r = rec([("005", "2a. Parcela Décimo Terceiro Salário", 1.0, 200.0, "V"), ("106", "Insalubridade 10%", None, 6.75, "V")], salario_base=2400.0)
    c = check(conferir_recibo(r, func(salario=2400.0, insalubridade=True), "13_2", P, None, []), "106")
    assert c["status"] == "conferir" and c["esperado"] == 13.51


def test_13_fgts_base_sem_primeira_parcela():
    r = rec([("005", "2a. Parcela Décimo Terceiro Salário", 12.0, S, "V"), ("608", "1a. Parcela de Décimo Terceiro", None, 1500.0, "D")],
            base_fgts=1500.0)
    ch = conferir_recibo(r, func(), "13_2", P, None, [])
    assert check(ch, "FGTS")["status"] == "ok" and check(ch, "608")["status"] == "info"


# ---------- funcionário ----------
def test_sem_cadastro_continua_calculando_com_salario_do_pdf():
    ch = conferir_recibo(rec([("001", "Salário Base", 220.0, 2900.0, "V")]), None, "mensal", P, NOV, [])
    assert check(ch, "001")["status"] == "erro" and check(ch, "001")["esperado"] == S


def test_sem_cadastro_com_erro_continua_sem_cadastro():
    r = rec([("001", "Salário Base", 220.0, 2900.0, "V")])
    out = conferir({"tipo": "mensal", "competencia": "11/2026", "recibos": [r]}, {}, P)
    assert out["funcionarios"][0]["status"] == "sem_cadastro" and out["totais"]["sem_cadastro"] == 1
    assert "Salário Base está R$ 2.900,00" in out["texto_contadora"]


def test_conferir_junta_tudo():
    dados = {"tipo": "mensal", "competencia": "11/2026", "recibos": [
        rec([sal()], codigo="000001", nome="FULANO DE TESTE"),
        rec([sal(s=2000.0)], codigo="000002", nome="BELTRANA EXEMPLO", salario_base=2000.0),
        rec([], codigo="000003", nome="CICLANO AFASTADO", liquido=0.0, contrib=0, base_fgts=0, fgts=0),
        rec([sal()], codigo="000004", nome="NOVATO SEM CADASTRO"),
    ]}
    funcs = {"000001": func(id=1), "000002": func(id=2, nome="Beltrana Exemplo", salario=2000.0, plano_odonto=30),
             "000003": func(id=3, nome="Ciclano Afastado")}
    out = conferir(dados, funcs, P)
    st = {f["codigo"]: (f["status"], f["situacao"]) for f in out["funcionarios"]}
    assert st == {"000001": ("ok", "ATIVO"), "000002": ("erro", "ATIVO"), "000003": ("ok", "AFASTADO"),
                  "000004": ("sem_cadastro", "ATIVO")}
    assert out["totais"] == {"ok": 2, "erro": 1, "conferir": 0, "sem_cadastro": 1}
    assert out["calendario"]["dias_uteis"] == 23
    assert "Beltrana Exemplo: Plano Odontológico está faltando, o certo é R$ 30,00." in out["texto_contadora"]


def test_texto_contadora():
    itens = [{"nome": "Fulano de Teste", "item": "Feriado Remunerado", "no_pdf": None, "esperado": 200.00},
             {"nome": "Beltrana Exemplo", "item": "Plano Odontológico", "no_pdf": None, "esperado": 30.0},
             {"nome": "Beltrana Exemplo", "item": "INSS", "no_pdf": 240.00, "esperado": 248.58}]
    assert texto_contadora(itens, "mensal", "11/2026") == (
        "Oi! Conferi a folha de 11/2026 e encontrei estes pontos:\n"
        "• Fulano de Teste: Feriado Remunerado está faltando, o certo é R$ 200,00.\n"
        "• Beltrana Exemplo: Plano Odontológico está faltando, o certo é R$ 30,00.\n"
        "• Beltrana Exemplo: INSS está R$ 240,00, o certo é R$ 248,58.\n"
        "Pode corrigir e me mandar de novo? Obrigada!")
    assert texto_contadora([], "mensal", "11/2026") == ""
    assert texto_contadora(itens[:1], "13_2", "12/2026").startswith("Oi! Conferi a folha da 2ª parcela do 13º de 2026 e")
