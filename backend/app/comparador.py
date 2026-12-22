"""Compara o extrato do banco com a planilha do DDATA Sol e aponta o que falta lançar (porte do script antigo)."""
import io
import re
from collections import defaultdict
from datetime import datetime

from .planilha import data as ler_data
from .planilha import gravar, primeira_aba

JANELA_DIAS = 15  # "valor em outra data" só vale se a diferença for de até 15 dias
COLS_EXTRATO = ["Data", "Tipo", "Valor", "Histórico", "Documento", "Detalhe"]  # + _chave: valor com sinal
COLS_DDATA = ["Data", "Valor", "Título", "Descrição"]
_RENDE = re.compile("Rende|RF Simples|Invest", re.I)


def _numero(v):
    """'1.234.567,89' -> 1234567.89 ; 1429.42 -> 1429.42 ; vazio -> None"""
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, str):
        return round(float(v.replace(".", "").replace(",", ".")), 2)
    return round(float(v), 2)


def _eh_saldo(historico: str) -> bool:
    return "SALDO" in historico.upper().replace(" ", "")


def _documento(v) -> str:
    try:
        return str(int(float(v)))
    except (ValueError, TypeError):
        return "" if v is None else str(v)


def _lancamento(dt: datetime, debito: bool, valor: float, historico: str, doc: str, detalhe: str) -> dict:
    return {"Data": dt.strftime("%d/%m/%Y"), "Tipo": "Débito" if debito else "Crédito", "Valor": valor, "Histórico": historico,
            "Documento": doc, "Detalhe": detalhe, "_chave": -valor if debito else valor}


def ler_extrato(conteudo: bytes) -> list[dict]:
    """Dois layouts: (B) novo, 1 linha por lançamento com 'Data / Historico / Valor R$'; (A) antigo, 2 linhas por
    lançamento (a segunda traz o detalhe)."""
    linhas = primeira_aba(conteudo)
    for i, r in enumerate(linhas[:15]):
        cab = [str(v).strip() for v in r]
        if "Historico" in cab and "Valor R$" in cab:
            return _layout_colunas(linhas[i + 1:], cab)
    return _layout_antigo(linhas)


def _layout_colunas(linhas, cab):
    c_data, c_hist, c_deb = cab.index("Data"), cab.index("Historico"), cab.index("Valor R$")
    c_cred = c_deb + 1  # a coluna seguinte (sem título) tem os créditos
    c_inf = c_cred if c_cred < len(cab) and cab[c_cred] in ("Inf.", "Inf", "D/C", "C/D") else None  # layout com C/D
    c_doc = cab.index("Numero Documento") if "Numero Documento" in cab else None
    c_det = next((i for i, v in enumerate(cab) if v.startswith("Detalhamento")), None)
    dados = []
    for linha in linhas:
        dt, historico = ler_data(linha[c_data]), str(linha[c_hist]).strip()
        if dt is None or _eh_saldo(historico):
            continue
        if c_inf is not None:  # um só valor + letra C/D
            v, cd = _numero(linha[c_deb]), str(linha[c_inf]).strip().upper()
            deb, cred = (v, None) if cd == "D" else (None, v) if cd == "C" else (None, None)
        else:
            deb, cred = _numero(linha[c_deb]), _numero(linha[c_cred]) if c_cred < len(linha) else None
        if deb is None and cred is None:  # ex.: BB Rende Fácil (sem valor na linha)
            continue
        detalhe = "" if c_det is None or linha[c_det] is None else str(linha[c_det]).strip()
        dados.append(_lancamento(dt, deb is not None, deb if deb is not None else cred, historico,
                                 "" if c_doc is None else _documento(linha[c_doc]), detalhe))
    return dados


def _layout_antigo(linhas):
    """linha 1 = data, histórico, documento, valor, C/D; linha 2 = detalhe"""
    dados = []
    if not linhas or len(linhas[0]) < 5:
        return dados
    for i, linha in enumerate(linhas):
        cd = str(linha[4]).strip().upper()
        if linha[0] is None or cd not in ("C", "D"):
            continue
        bruto = str(linha[1])
        m = re.match(r"\s*\d+\s+\d+\s+\d+\s+(.*)", bruto)  # tira "0697  99015  470 " do começo
        historico = m.group(1).strip() if m else bruto.strip()
        if _eh_saldo(historico):
            continue
        dt = ler_data(linha[0])
        if dt is None:
            raise ValueError(f"data inválida na linha {i + 1}: {linha[0]}")
        prox = linhas[i + 1] if i + 1 < len(linhas) else None
        detalhe = str(prox[1]).strip() if prox and prox[0] is None and prox[1] is not None else ""
        dados.append(_lancamento(dt, cd == "D", round(float(linha[3]), 2), historico, _documento(linha[2]), detalhe))
    return dados


def _ler_conferencia(linhas):
    """Planilha de conferência (primeira aba): cabeçalho com 'Situação'; cada pagamento = data, descrição, valor, situação,
    sequencial. Tudo é pagamento (débito)."""
    if not any(str(v).strip() == "Situação" for r in linhas[:10] for v in r):
        return None
    dados = []
    for v in linhas:
        pos = next((i for i, x in enumerate(v) if isinstance(x, datetime)), None)
        if pos is None or pos + 2 >= len(v):
            continue
        valor = _numero(v[pos + 2])
        if valor is None:
            continue
        resto, desc = v[pos + 3:], str(v[pos + 1]).strip()
        sit = next((x.strip() for x in resto if isinstance(x, str)), "")
        seq = next((str(x) for x in resto if isinstance(x, int) and x > 1000), "")
        dados.append({"Data": v[pos].strftime("%d/%m/%Y"), "Valor": -abs(valor), "Título": seq,
                      "Descrição": f"{desc} ({sit})" if sit else desc})
    return dados


def _num_ok(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _ler_dias(wb, datas):
    """Conferência com uma aba por dia ('26.11.26'): bloco do Banco do Brasil = coluna B crédito, C débito, E justificativa.
    Só lê as abas dos dias do extrato. A linha de total (= soma das outras de débito) é descartada."""
    dados = []
    for nome in wb.sheetnames:
        m = re.fullmatch(r"\s*(\d\d)\.(\d\d)\.(\d\d)\s*", nome)
        if not m:
            continue
        dia = f"{m[1]}/{m[2]}/20{m[3]}"
        if datas and dia not in datas:
            continue
        ws = wb[nome]
        ws.reset_dimensions()
        linhas = []
        for r in ws.iter_rows(min_row=4, max_col=5, values_only=True):
            r = list(r) + [None] * (5 - len(r))
            desc = "" if r[4] is None else str(r[4]).strip()
            if _num_ok(r[1]) and r[1]:
                linhas.append([round(float(r[1]), 2), desc])
            if _num_ok(r[2]) and r[2]:
                linhas.append([-round(float(r[2]), 2), desc])
        debitos = [l for l in linhas if l[0] < 0]
        if len(debitos) > 1:
            soma = round(sum(l[0] for l in debitos), 2)
            total = next((l for l in debitos if abs(soma - 2 * l[0]) < 0.015), None)  # l = soma dos outros
            if total is not None:
                linhas.remove(total)
        for valor, desc in linhas:
            dados.append({"Data": dia, "Valor": valor, "Título": nome.strip(), "Descrição": desc or "(sem justificativa)"})
    return dados


def ler_ddata(conteudo: bytes, datas=None) -> tuple[list[dict] | None, str]:
    """(linhas, origem): origem = "Conferência" ou "DDATA", pelo padrão do arquivo. (None, ...) se não achar as colunas."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
        try:
            if sum(bool(re.fullmatch(r"\s*\d\d\.\d\d\.\d\d\s*", n)) for n in wb.sheetnames) >= 2:
                return _ler_dias(wb, set(datas) if datas else None), "Conferência"
        finally:
            wb.close()
    except Exception:
        pass
    linhas = primeira_aba(conteudo)
    conf = _ler_conferencia(linhas)
    if conf is not None:
        return conf, "Conferência"
    for i, r in enumerate(linhas[:15]):
        cab = [str(v).strip() for v in r]
        if "Data" in cab and "Valor" in cab:
            col = {n: cab.index(n) for n in COLS_DDATA if n in cab}
            break
    else:
        return None, "DDATA"
    dados = []
    for r in linhas[i + 1:]:
        dt, valor = ler_data(r[col["Data"]]), r[col["Valor"]]
        if dt is not None and valor is not None:
            dados.append({"Data": dt.strftime("%d/%m/%Y"), "Valor": round(float(valor), 2),
                          **{n: r[col[n]] if n in col else "" for n in ("Título", "Descrição")}})
    return dados, "DDATA"


def _subconjunto(valores, alvo, limite=200000):
    """Índices de `valores` (centavos) que somam `alvo`, ou None."""
    idx = sorted(range(len(valores)), key=lambda i: -valores[i])
    resto = [0] * (len(idx) + 1)
    for k in range(len(idx) - 1, -1, -1):
        resto[k] = resto[k + 1] + valores[idx[k]]
    passos = [0]

    def dfs(k, falta, esc):
        passos[0] += 1
        if falta == 0:
            return esc
        if k == len(idx) or passos[0] > limite or resto[k] < falta:
            return None
        v = valores[idx[k]]
        if v <= falta:
            r = dfs(k + 1, falta - v, esc + [idx[k]])
            if r is not None:
                return r
        return dfs(k + 1, falta, esc)
    return dfs(0, alvo, [])


def _agrupar(faltando, sobras):
    """Uma linha da planilha pode ser a soma de vários lançamentos do banco (ex.: 'dda' = todos os boletos do dia)."""
    usados, agrupados, restam = set(), [], []
    por_dia = defaultdict(list)
    for i, l in enumerate(faltando):
        por_dia[l["Data"], l["Tipo"]].append(i)
    for so in sorted(sobras, key=lambda x: -abs(x["Valor"])):
        cand = [i for i in por_dia.get((so["Data"], "Débito" if so["Valor"] < 0 else "Crédito"), []) if i not in usados]
        if "dda" in str(so["Descrição"]).lower():
            cand = [i for i in cand if "boleto" in faltando[i]["Histórico"].lower()]
        vals = [int(round(faltando[i]["Valor"] * 100)) for i in cand]
        achou = _subconjunto(vals, int(round(abs(so["Valor"]) * 100))) if 2 <= len(cand) <= 80 else None
        if achou and len(achou) >= 2:
            sel = [cand[k] for k in achou]
            usados.update(sel)
            agrupados.append({**so, "Lançamentos no banco": len(sel), "Detalhe": "; ".join(faltando[i]["Detalhe"] for i in sel)})
        else:
            restam.append(so)
    return [l for i, l in enumerate(faltando) if i not in usados], restam, agrupados


def comparar(extrato, ddata, ignorar_rende=True, ignorar_creditos=False, ignorar_datas=False, origem="DDATA") -> dict:
    """Cada lançamento do extrato 'consome' um do DDATA (mesma data e valor). O que sobra no extrato está faltando;
    desses, os que têm o valor no DDATA em outra data vão para `outra_data`. O que sobra no DDATA vai para `so_ddata`."""
    if ignorar_rende:
        extrato = [l for l in extrato if not _RENDE.search(l["Histórico"])]
    if ignorar_creditos or all(l["Valor"] <= 0 for l in ddata):  # conferência da equipe só traz pagamentos: créditos do banco não entram
        extrato, ddata = [l for l in extrato if l["Tipo"] == "Débito"], [l for l in ddata if l["Valor"] < 0]
    dias = {d: datetime.strptime(d, "%d/%m/%Y") for d in {l["Data"] for l in extrato} | {l["Data"] for l in ddata}}

    pool = defaultdict(list)
    for p, l in enumerate(ddata):
        pool[None if ignorar_datas else l["Data"], l["Valor"]].append(p)
    faltando = []
    for l in extrato:
        iguais = pool[None if ignorar_datas else l["Data"], l["_chave"]]
        if iguais:
            iguais.pop(0)
        else:
            faltando.append(l)
    restantes = sorted(p for lista in pool.values() for p in lista)

    faltando_real, outra_data, consumidos = [], [], set()
    por_valor = defaultdict(list)
    if not ignorar_datas:
        for p in restantes:
            por_valor[ddata[p]["Valor"]].append(p)
    for l in faltando:
        limpa = {c: l[c] for c in COLS_EXTRATO}
        distancia = lambda p: abs((dias[ddata[p]["Data"]] - dias[l["Data"]]).days)  # noqa: E731
        candidatos = [p for p in por_valor.get(l["_chave"], []) if distancia(p) <= JANELA_DIAS]  # só datas próximas
        if not candidatos:
            faltando_real.append(limpa)
            continue
        p = min(candidatos, key=distancia)
        por_valor[l["_chave"]].remove(p)
        consumidos.add(p)
        d = ddata[p]
        outra_data.append({**limpa, "Data na planilha": d["Data"], "Título na planilha": d["Título"],
                           "Descrição na planilha": d["Descrição"], "Diferença (dias)": (dias[d["Data"]] - dias[l["Data"]]).days})
    faltando_real, sobras, agrupados = _agrupar(faltando_real, [ddata[p] for p in restantes if p not in consumidos])
    return {"origem": origem, "n_extrato": len(extrato), "n_ddata": len(ddata), "faltando": faltando_real,
            "outra_data": outra_data, "so_ddata": sobras, "agrupados": agrupados}


def para_xlsx(r: dict) -> bytes:
    na = f"{'na' if r['origem'] == 'Conferência' else 'no'} {r['origem']}"

    def aba(nome, linhas, colunas=None):
        return nome[:31], {c: c.replace("na planilha", na) for c in colunas or linhas[0]}, linhas
    return gravar([aba(f"Faltando {na}", r["faltando"], COLS_EXTRATO)]
                  + [aba(nome, linhas) for nome, linhas in (("Valor existe em outra data", r["outra_data"]),
                     ("Soma de varios lancamentos", r["agrupados"]), (f"So {na}", r["so_ddata"])) if linhas])
