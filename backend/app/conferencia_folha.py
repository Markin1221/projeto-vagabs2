"""Conferência dos recibos: recalcula cada evento pelas regras da planilha CONFERENCIA DE FOLHA e compara com o PDF.

Status de cada checagem: ok | erro | conferir (olhar à mão) | info (só para ver: médias, empréstimo...) | sem_regra. Só `erro` vai para o texto da contadora
(e os `conferir` que a pessoa marcar como erro na tela)."""
import calendar as cal_mod
import math
from collections import Counter
from datetime import date, timedelta

from .nomes import nome_pessoa

NOMES = {"salario": "Salário Base", "decimo_salario": "2ª parcela do 13º", "insalubridade": "Insalubridade",
         "periculosidade": "Periculosidade", "quebra_caixa": "Quebra de Caixa", "feriado": "Feriado Remunerado",
         "passagem": "Vale-transporte", "plano_odonto": "Plano Odontológico", "plano_saude": "Plano de Saúde",
         "inss": "INSS", "repouso": "Repouso Remunerado"}
CODIGO_DA_REGRA = {"feriado": "460", "passagem": "105", "plano_odonto": "630", "plano_saude": "629",
                   "insalubridade": "106", "periculosidade": "020", "quebra_caixa": "108"}
FERIADOS_FIXOS = ["01-01", "04-21", "05-01", "09-07", "10-12", "11-02", "11-15", "11-20", "12-25"]


# ---------- cálculos ----------
def _trunc(x: float) -> float:
    return math.floor(round(x * 100, 6)) / 100


def calc_inss(contrib: float, faixas: list) -> float:
    """Progressivo, truncando cada faixa para centavos (é assim que o sistema da contadora calcula)."""
    total, anterior = 0.0, 0.0
    for teto, aliq in faixas:
        if contrib > anterior:
            total += _trunc((min(contrib, teto) - anterior) * aliq)
        anterior = teto
    return round(total, 2)


def calc_fgts(base: float, pct: float) -> float:
    return _trunc(base * pct)


def calc_irrf(base: float, faixas: list, redutor: dict) -> float:
    imposto = 0.0
    for teto, aliq, deduzir in faixas:
        if teto is None or base <= teto:
            imposto = base * aliq - deduzir
            break
    if base <= redutor["isento_ate"]:
        return 0.0
    if base <= redutor["parcial_ate"]:
        imposto -= redutor["a"] - redutor["b"] * base
    return round(max(imposto, 0.0), 2)


def _pascoa(ano: int) -> date:
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    return date(ano, mes, (h + l - 7 * m + 114) % 31 + 1)


def calendario(competencia: str, feriados_extras: list[str]) -> dict:
    """Dias úteis (seg a sáb) e domingos + feriados do mês, para o repouso remunerado."""
    mes, ano = (int(x) for x in competencia.split("/"))
    feriados = {date(ano, int(f[:2]), int(f[3:])) for f in FERIADOS_FIXOS}
    feriados.add(_pascoa(ano) - timedelta(days=2))  # Sexta-feira Santa
    for f in feriados_extras:
        partes = f.split("-")
        feriados.add(date(int(partes[0]), int(partes[1]), int(partes[2])) if len(partes) == 3 else date(ano, int(partes[0]), int(partes[1])))
    dias = cal_mod.monthrange(ano, mes)[1]
    domingos = feriados_semana = 0
    lista = []
    for d in range(1, dias + 1):
        dia = date(ano, mes, d)
        if dia.weekday() == 6:
            domingos += 1
        elif dia in feriados:
            feriados_semana += 1
        if dia in feriados:
            lista.append(dia.isoformat())
    return {"dias_uteis": dias - domingos - feriados_semana, "dom_fer": domingos + feriados_semana, "feriados": lista}


# ---------- checagens ----------
def _f(x) -> float:
    return float(x or 0)


def _chk(codigo, item, no_pdf, esperado, como, tol, se_diferente="erro", sugestao=None, campo=None, valor_pdf_cadastro=None):
    """campo/valor_pdf_cadastro: quando o esperado vem do cadastro, a tela pode oferecer "o PDF está certo, atualizar"."""
    esperado = None if esperado is None else round(esperado, 2)
    if esperado is None:
        status = se_diferente
    else:
        status = "ok" if no_pdf is not None and abs(no_pdf - esperado) <= tol + 1e-9 else se_diferente
    return {"codigo": codigo, "item": item, "no_pdf": no_pdf, "esperado": esperado,
            "sugestao": esperado if sugestao is None and status != "ok" else sugestao, "status": status, "como": como,
            "campo": campo, "valor_pdf_cadastro": valor_pdf_cadastro}


def _br(x: float) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def conferir_recibo(rec: dict, func: dict | None, tipo: str, p: dict, cal: dict | None, colegas: list[dict]) -> list[dict]:
    # porcentagem escrita no cadastro do funcionário vale no lugar da regra geral
    p = {**p, **{k: float(func[k]) for k in ("passagem_pct", "insalubridade_pct", "periculosidade_pct", "fgts_pct")
                 if func and func.get(k) is not None}}
    if func and func.get("fgts_pct") is not None:
        p["fgts_aprendiz_pct"] = p["fgts_pct"]
    tol = p["tolerancia"]
    cod = p["codigos"]
    S = _f(func.get("salario")) if func and func.get("salario") else rec["salario_base"]
    eventos = rec["eventos"]
    por_cod = {}
    for e in eventos:
        por_cod.setdefault(e["codigo"], []).append(e)
    treze = tipo.startswith("13")
    e001 = por_cod.get("001", [None])[0]
    h = e001["referencia"] if e001 and e001["referencia"] else p["horas_mes"]
    e005 = por_cod.get("005", [None])[0]
    avos = e005["referencia"] if e005 and e005["referencia"] else 12.0
    a = avos / 12 if treze else 1.0
    prop = a if treze else h / p["horas_mes"]
    ferias = rec["ferias"]
    hora = S / p["horas_mes"]
    out = []

    sal_cad = bool(func and func.get("salario"))
    tem_salario_no_recibo = "001" in por_cod or "005" in por_cod
    sal_kw = {"campo": "salario", "valor_pdf_cadastro": rec["salario_base"]} if sal_cad else {}
    if sal_cad and not tem_salario_no_recibo:
        out.append(_chk(None, "Salário base", rec["salario_base"], S, "salário do cadastro", tol, **sal_kw))
    elif func and not sal_cad:
        out.append(_chk(None, "Salário base", rec["salario_base"], None, "cadastro sem salário: usei o do PDF", tol, "conferir",
                        sugestao=rec["salario_base"], campo="salario", valor_pdf_cadastro=rec["salario_base"]))

    def valor(c):
        return round(sum(e["valor"] for e in por_cod.get(c, [])), 2)

    variaveis = sum(valor(c) for c, r in cod.items() if r in ("adicional_noturno", "hora_extra_50", "hora_extra_noturna"))
    for e in eventos:
        regra = cod.get(e["codigo"])
        c, item, v, ref = e["codigo"], e["descricao"], e["valor"], e["referencia"] or 0
        incompleto = ferias or (treze and avos < 12) or (not treze and h < p["horas_mes"])  # admissão, férias, avos
        if regra is None:
            out.append(_chk(c, item, v, None, "código sem regra cadastrada", tol, "sem_regra"))
        elif regra == "salario":
            out.append(_chk(c, item, v, S * h / p["horas_mes"], f"salário {_br(S)} × {h:.2f} h / 220", tol, **sal_kw))
        elif regra == "decimo_salario":
            out.append(_chk(c, item, v, S * a, f"salário {_br(S)} × {avos:g}/12", tol, **sal_kw))
        elif regra == "insalubridade":
            esp = p["salario_minimo"] * p["insalubridade_pct"] * prop
            out.append(_chk(c, item, v, esp, f"{p['insalubridade_pct'] * 100:g}% do mínimo {_br(p['salario_minimo'])}" + (f" × {avos:g}/12" if treze else f" × {h:.2f} h / 220"),
                            tol, "conferir" if incompleto else "erro"))
        elif regra == "periculosidade":
            out.append(_chk(c, item, v, S * p["periculosidade_pct"] * prop, f"{p['periculosidade_pct'] * 100:g}% do salário", tol, "conferir" if incompleto else "erro"))
        elif regra == "quebra_caixa":
            out.append(_chk(c, item, v, p["quebra_caixa_valor"] * a, f"valor fixo {_br(p['quebra_caixa_valor'])}", tol,
                            "conferir" if incompleto else "erro"))
        elif regra == "adicional_noturno":
            esp = ref / p["hora_noturna_min"] * 60 * hora * p["adicional_noturno_pct"] * a
            out.append(_chk(c, item, v, esp, f"{ref:g} h do ponto / 52,5 × 60 × hora {_br(hora)} × 20%", tol))
        elif regra in ("hora_extra_50", "hora_extra_noturna"):
            if treze:
                out.append(_chk(c, item, v, None, "média do ano (calculada pela contadora)", tol, "info"))
            else:
                fator = 1.5 if regra == "hora_extra_50" else (1 + p["adicional_noturno_pct"]) * 1.5
                out.append(_chk(c, item, v, ref * hora * fator, f"{ref:.2f} h × hora {_br(hora)} × {fator:g}", tol))
        elif regra == "repouso":
            if treze:
                out.append(_chk(c, item, v, None, "média do ano (calculada pela contadora)", tol, "info"))
            elif not cal:
                out.append(_chk(c, item, v, None, "sem calendário do mês", tol, "conferir"))
            else:
                esp = variaveis / cal["dias_uteis"] * cal["dom_fer"]
                out.append(_chk(c, item, v, esp, f"variáveis {_br(variaveis)} / {cal['dias_uteis']} dias úteis × {cal['dom_fer']} dom/fer",
                                tol, "conferir" if (incompleto or h < p["horas_mes"]) else "erro"))
        elif regra == "feriado":
            dia = S / 30
            n = round(v / dia)
            out.append(_chk(c, item, v, max(n, 1) * dia, f"{max(n, 1)} dia(s) × {_br(dia)}", tol))
        elif regra == "passagem":
            out.append(_chk(c, item, v, None, "passagem é conferida à mão", tol, "conferir",
                            sugestao=round(S * p["passagem_pct"] * prop, 2)))
        elif regra == "adiantamento":
            out.append(_chk(c, item, v, S * p["adiantamento_pct"], "40% do salário", tol, "conferir" if incompleto else "erro"))
        elif regra in ("plano_odonto", "plano_saude"):
            if func is None:
                out.append(_chk(c, item, v, None, "sem cadastro", tol, "conferir"))
            else:
                out.append(_chk(c, item, v, _f(func.get(regra)), "valor do cadastro", tol, campo=regra, valor_pdf_cadastro=valor(c)))
        elif regra == "inss":
            out.append(_chk(c, item, v, calc_inss(rec["contrib_inss"], p["inss_faixas"]),
                            f"tabela 2026 sobre {_br(rec['contrib_inss'])}", tol, "conferir" if ferias else "erro"))
        else:  # primeira_parcela, pensão, empréstimo, salário-família: só informativo
            out.append(_chk(c, item, v, None, "valor informado pela contadora", tol, "info"))

    trabalhando = e001 is not None and not ferias and h >= p["horas_mes"]
    # o que está faltando
    if func and not treze:
        for regra in ("plano_odonto", "plano_saude"):
            if _f(func.get(regra)) > 0 and CODIGO_DA_REGRA[regra] not in por_cod and e001 is not None and not ferias:
                out.append(_chk(CODIGO_DA_REGRA[regra], NOMES[regra], None, _f(func.get(regra)), "valor do cadastro", tol,
                                "erro" if trabalhando else "conferir", campo=regra, valor_pdf_cadastro=0))
        if func.get("tem_passagem") and "105" not in por_cod and e001 is not None:
            out.append(_chk("105", NOMES["passagem"], None, None, "tem passagem no cadastro", tol, "conferir",
                            sugestao=round(S * p["passagem_pct"] * prop, 2)))
        for regra in ("insalubridade", "periculosidade", "quebra_caixa"):
            c = CODIGO_DA_REGRA[regra]
            if func.get(regra) and c not in por_cod and trabalhando:
                esp = {"insalubridade": p["salario_minimo"] * p["insalubridade_pct"], "periculosidade": S * p["periculosidade_pct"],
                       "quebra_caixa": p["quebra_caixa_valor"]}[regra]
                out.append(_chk(c, NOMES[regra], None, esp, "cadastro diz que tem", tol))
    if not treze and "460" not in por_cod and trabalhando:
        com = [r for r in colegas if any(e["codigo"] == "460" for e in r["eventos"])]
        if com and len(com) * 2 >= len(colegas):
            dias = Counter(round(sum(e["valor"] for e in r["eventos"] if e["codigo"] == "460") / (r["salario_base"] / 30)) for r in com)
            n = dias.most_common(1)[0][0]
            out.append(_chk("460", NOMES["feriado"], None, None, f"{len(com)} de {len(colegas)} colegas do setor receberam", tol,
                            "conferir", sugestao=round(n * S / 30, 2)))

    # rodapé e totais
    aprendiz = bool(func and func.get("aprendiz"))
    pct = p["fgts_aprendiz_pct"] if aprendiz else p["fgts_pct"]
    out.append(_chk(None, "FGTS", rec["fgts"], calc_fgts(rec["base_fgts"], pct), f"{pct * 100:g}% de {_br(rec['base_fgts'])}", tol,
                    "conferir" if ferias else "erro"))
    if tipo == "13_2" and eventos:
        primeira = valor("608")
        out.append(_chk(None, "Base do FGTS", rec["base_fgts"], rec["total_vencimentos"] - primeira, "vencimentos − 1ª parcela", tol))
    irrf = calc_irrf(rec["base_irrf"], p["irrf_faixas"], p["irrf_redutor"])
    if irrf > tol:
        out.append(_chk(None, "IRRF", None, irrf, f"tabela 2026 sobre {_br(rec['base_irrf'])}", tol,
                        "erro" if p.get("irrf_bloqueia") else "conferir"))
    soma_v = round(sum(e["valor"] for e in eventos if e["tipo"] == "V"), 2)
    soma_d = round(sum(e["valor"] for e in eventos if e["tipo"] == "D"), 2)
    if eventos and (abs(soma_v - rec["total_vencimentos"]) > tol or abs(soma_d - rec["total_descontos"]) > tol):
        out.append(_chk(None, "Totais", rec["total_vencimentos"] - rec["total_descontos"], soma_v - soma_d,
                        "soma dos eventos", tol))
    out.append(_chk(None, "Líquido", rec["liquido"], rec["total_vencimentos"] - rec["total_descontos"], "vencimentos − descontos", tol))
    return out


def _situacao(rec: dict, func: dict | None) -> str:
    if rec["ferias"]:
        return "FÉRIAS"
    if (not rec["eventos"] and not rec["liquido"]) or (func and func.get("status") == "AFASTADO"):
        return "AFASTADO"
    return "ATIVO"


def conferir(dados: dict, funcs_por_codigo: dict, p: dict, cal: dict | None = None) -> dict:
    tipo = dados["tipo"]
    if cal is None and tipo == "mensal" and dados.get("competencia"):
        cal = calendario(dados["competencia"], p.get("feriados_extras", []))
    funcionarios, erros = [], []
    for rec in dados["recibos"]:
        func = funcs_por_codigo.get(rec["codigo"])
        colegas = [r for r in dados["recibos"] if r["departamento"] == rec["departamento"] and r["codigo"] != rec["codigo"]
                   and any(e["codigo"] == "001" for e in r["eventos"])]
        checagens = conferir_recibo(rec, func, tipo, p, cal, colegas)
        status_lista = [c["status"] for c in checagens]
        if func is None:  # vem antes do erro: a tela precisa do botão de vincular/criar
            status = "sem_cadastro"
        elif "erro" in status_lista:
            status = "erro"
        elif "conferir" in status_lista or "sem_regra" in status_lista:
            status = "conferir"
        else:
            status = "ok"
        nome = func["nome"] if func else nome_pessoa(rec["nome"])
        funcionarios.append({"codigo": rec["codigo"], "nome": nome, "status": status, "situacao": _situacao(rec, func),
                             "funcionario_id": func.get("id") if func else None, "recibo": rec, "checagens": checagens})
        erros += [{"nome": nome, "item": c["item"], "no_pdf": c["no_pdf"], "esperado": c["esperado"]}
                  for c in checagens if c["status"] == "erro"]
    totais = {k: sum(1 for f in funcionarios if f["status"] == k) for k in ("ok", "erro", "conferir", "sem_cadastro")}
    return {"tipo": tipo, "competencia": dados["competencia"], "calendario": cal, "funcionarios": funcionarios,
            "totais": totais, "texto_contadora": texto_contadora(erros, tipo, dados["competencia"])}


def texto_contadora(itens: list[dict], tipo: str, competencia: str) -> str:
    if not itens:
        return ""
    ano = competencia.split("/")[-1]
    qual = {"13_2": f"da 2ª parcela do 13º de {ano}", "13_1": f"da 1ª parcela do 13º de {ano}"}.get(tipo, f"de {competencia}")
    linhas = [f"Oi! Conferi a folha {qual} e encontrei estes pontos:"]
    for i in itens:
        if i["no_pdf"] is None:
            linhas.append(f"• {i['nome']}: {i['item']} está faltando, o certo é R$ {_br(i['esperado'])}.")
        else:
            linhas.append(f"• {i['nome']}: {i['item']} está R$ {_br(i['no_pdf'])}, o certo é R$ {_br(i['esperado'])}.")
    linhas.append("Pode corrigir e me mandar de novo? Obrigada!")
    return "\n".join(linhas)
