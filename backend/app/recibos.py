"""Leitura do PDF de recibos ("Demonstrativo de Pagamento de Salário"), um funcionário por página.

Cada página traz o recibo duas vezes (duas vias): só a primeira é lida. Vencimento × desconto sai da posição
do valor (coluna "Vencimentos" ou "Descontos" do cabeçalho)."""
import hashlib
import pickle
import re
from collections import OrderedDict
from pathlib import Path

from .leitor_pdf import agrupar_linhas, br_para_float
from .pdf import paginas

VALOR = re.compile(r"^\d{1,3}(\.\d{3})*,\d{2}$")
HORAS = re.compile(r"^(\d+):(\d{2})$")
PERIODO = re.compile(r"(\d{2})/(\d{2})/(\d{4}) a \d{2}/\d{2}/\d{4}")


class ReciboInvalido(Exception):
    pass


def _ref(txt: str) -> float | None:
    m = HORAS.match(txt)
    if m:
        return int(m.group(1)) + int(m.group(2)) / 60
    return br_para_float(txt) if VALOR.match(txt) else None


def _texto(linha) -> str:
    return " ".join(w["text"] for w in linha)


def _dividir_no_maior_vao(linha):
    """'000093 FULANO DE TAL      Mecânico III' -> (palavras antes do maior espaço, palavras depois)."""
    if len(linha) < 2:
        return linha, []
    vaos = [(linha[i + 1]["x0"] - linha[i]["x1"], i) for i in range(len(linha) - 1)]
    _, i = max(vaos)
    return linha[: i + 1], linha[i + 1:]


def _ler_pagina(page, indice: int) -> dict | None:
    words = page.extract_words()
    fim = next((w["top"] for w in words if w["text"] == "DECLARO"), None)
    if fim is None:
        return None
    linhas = agrupar_linhas([w for w in words if w["top"] < fim])
    cab = next((l for l in linhas if any(w["text"] == "Vencimentos" for w in l) and any(w["text"] == "Descontos" for w in l)), None)
    if cab is None:
        return None
    x_venc = next(w for w in cab if w["text"] == "Vencimentos")
    x_desc = next(w for w in cab if w["text"] == "Descontos")
    x_ref = next((w for w in cab if w["text"].startswith("Refer")), None)
    meio = ((x_venc["x0"] + x_venc["x1"]) / 2 + (x_desc["x0"] + x_desc["x1"]) / 2) / 2
    limite_ref = (x_ref["x1"] + 25) if x_ref else x_venc["x0"] - 10
    i_cab = linhas.index(cab)

    rec = {"pagina": indice, "codigo": "", "nome": "", "cargo": "", "departamento": "", "periodo": "", "eventos": [],
           "total_vencimentos": 0.0, "total_descontos": 0.0, "liquido": 0.0, "salario_base": 0.0, "contrib_inss": 0.0,
           "base_fgts": 0.0, "fgts": 0.0, "base_irrf": 0.0, "faixa_irrf": 0.0, "ferias": False, "obs": ""}
    for l in linhas[:i_cab]:
        t = _texto(l)
        m = PERIODO.search(t)
        if m:
            rec["periodo"] = m.group(0)
            depois = [w for w in l if w["x0"] > max(x["x1"] for x in l if x["text"] == m.group(0).split()[-1])]
            rec["departamento"] = " ".join(w["text"] for w in depois if not re.match(r"^\d{2}\.\d{3}\.\d{3}/", w["text"]))
        elif re.match(r"^\d{6}$", l[0]["text"]):
            esq, dir_ = _dividir_no_maior_vao(l)
            rec["codigo"] = l[0]["text"]
            rec["nome"] = " ".join(w["text"] for w in esq[1:])
            rec["cargo"] = " ".join(w["text"] for w in dir_)

    obs, numeros_soltos, rodape_cab = [], [], False
    for l in linhas[i_cab + 1:]:
        t = _texto(l)
        primeiro = l[0]["text"]
        if re.match(r"^\d{3}$", primeiro) and l[0]["x0"] < (x_ref["x0"] if x_ref else x_venc["x0"]):
            valores = [w for w in l[1:] if VALOR.match(w["text"]) or HORAS.match(w["text"])]
            desc = " ".join(w["text"] for w in l[1:] if w not in valores)
            ev = {"codigo": primeiro, "descricao": desc, "referencia": None, "valor": 0.0, "tipo": "V"}
            for w in valores:
                if w["x1"] <= limite_ref:
                    ev["referencia"] = _ref(w["text"])
                else:
                    ev["valor"] = br_para_float(w["text"])
                    ev["tipo"] = "D" if (w["x0"] + w["x1"]) / 2 > meio else "V"
            rec["eventos"].append(ev)
        elif "Saldo" in t and "Base" in t:
            rodape_cab = True
        elif "Valor Líquido" in t or ("Valor" in t and "Líquido" in t):
            nums = [w for w in l if VALOR.match(w["text"])]
            rec["liquido"] = br_para_float(nums[-1]["text"]) if nums else 0.0
        elif rodape_cab:
            nums = [br_para_float(w["text"]) for w in l if VALOR.match(w["text"])]
            if len(nums) >= 7:
                (rec["salario_base"], rec["contrib_inss"], _, rec["base_fgts"], rec["fgts"],
                 rec["base_irrf"], rec["faixa_irrf"]) = nums[:7]
            rodape_cab = False
        else:
            nas_colunas = [w for w in l if VALOR.match(w["text"]) and w["x0"] > limite_ref]
            texto = [w for w in l if w not in nas_colunas]
            if nas_colunas:
                numeros_soltos.append(nas_colunas)
            if texto:
                obs.append(_texto(texto))
    if numeros_soltos:  # linha dos totais (vencimentos | descontos)
        for w in numeros_soltos[-1]:
            chave = "total_descontos" if (w["x0"] + w["x1"]) / 2 > meio else "total_vencimentos"
            rec[chave] = br_para_float(w["text"])
    rec["obs"] = " | ".join(obs)
    rec["ferias"] = any(o.startswith("Férias") for o in obs)
    return rec


def _tipo(recibos: list[dict]) -> str:
    descs = [e["descricao"].lower() for r in recibos for e in r["eventos"] if e["tipo"] == "V"]
    if any("2a. parcela" in d for d in descs):
        return "13_2"
    if any("1a. parcela" in d for d in descs):
        return "13_1"
    return "mensal"


def _fecha(r: dict | None) -> bool:
    """A página foi lida e a soma dos eventos bate com os totais e o líquido impressos nela."""
    if not r or not r["codigo"] or not r["salario_base"]:
        return False
    soma = {t: sum(e["valor"] for e in r["eventos"] if e["tipo"] == t) for t in "VD"}
    return (abs(soma["V"] - r["total_vencimentos"]) < 0.02 and abs(soma["D"] - r["total_descontos"]) < 0.02
            and abs(soma["V"] - soma["D"] - r["liquido"]) < 0.02)


_lidos: OrderedDict[str, bytes] = OrderedDict()  # últimos PDFs lidos: conferir de novo ou gerar a planilha não relê
MAX_LIDOS = 8


def ler_recibos(pdf) -> dict:
    """`pdf`: bytes ou caminho. O resultado dos últimos PDFs fica só na memória (some quando a API reinicia)."""
    if not isinstance(pdf, bytes):
        pdf = Path(pdf).read_bytes()
    chave = hashlib.sha256(pdf).hexdigest()
    guardado = _lidos.get(chave)
    if guardado is None:
        guardado = pickle.dumps(_ler_recibos(pdf))
    _lidos[chave] = guardado
    _lidos.move_to_end(chave)
    while len(_lidos) > MAX_LIDOS:
        _lidos.popitem(last=False)
    return pickle.loads(guardado)  # cópia nova a cada vez: quem recebe pode mexer


def _ler_recibos(pdf: bytes) -> dict:
    lidas = [_ler_pagina(page, i) for i, page in enumerate(paginas(pdf, ate="DECLARO"))]  # a 2ª via vem depois disso
    if not all(map(_fecha, lidas)):  # confirma com a leitura exata só as páginas que não fecharam
        for i, page in enumerate(paginas(pdf, exato=True)):
            if not _fecha(lidas[i]):
                lidas[i] = _ler_pagina(page, i)
    recibos = [r for r in lidas if r and r["codigo"]]
    # página que não deu para ler: a tela avisa (senão alguém some da folha)
    ignoradas = [i + 1 for i, r in enumerate(lidas) if not (r and r["codigo"])]
    if not recibos:
        raise ReciboInvalido("Esse PDF não parece ser de recibos.")
    m = PERIODO.search(recibos[0]["periodo"])
    return {"competencia": f"{m.group(2)}/{m.group(3)}" if m else "", "tipo": _tipo(recibos), "recibos": recibos,
            "paginas_ignoradas": ignoradas, "total_paginas": len(lidas)}


def _tipo_certo(lido: dict) -> str | None:
    """'mensal' só é certeza se algum recibo tem salário (001); PDF só com afastado não diz o tipo."""
    if lido["tipo"] != "mensal" or any(e["codigo"] == "001" for r in lido["recibos"] for e in r["eventos"]):
        return lido["tipo"]
    return None


def juntar(lidos: list[dict]) -> dict:
    """Original + PDFs de correção, em ordem: recibo com o mesmo código é substituído pelo mais novo."""
    if not lidos:
        raise ReciboInvalido("Nenhum PDF enviado.")
    base = lidos[0]
    for l in lidos[1:]:
        if l["competencia"] != base["competencia"]:
            raise ReciboInvalido("Os PDFs são de meses diferentes.")
    tipos = {t for t in map(_tipo_certo, lidos) if t}
    if len(tipos) > 1:
        raise ReciboInvalido("Os PDFs são de tipos diferentes (folha do mês × 13º).")
    tipo = tipos.pop() if tipos else base["tipo"]
    por_codigo: dict[str, dict] = {}
    for i, l in enumerate(lidos):
        for r in l["recibos"]:
            por_codigo[r["codigo"]] = dict(r, arquivo=i)
    avisos = [f"Não consegui ler a(s) página(s) {', '.join(map(str, l['paginas_ignoradas']))} do PDF {i + 1}. Confira se falta alguém."
              for i, l in enumerate(lidos) if l.get("paginas_ignoradas")]
    # código do funcionário em cada página de cada PDF (None = página não lida): a tela troca de funcionário ao rolar o PDF
    paginas = []
    for l in lidos:
        mapa = [None] * l.get("total_paginas", max((r["pagina"] for r in l["recibos"]), default=-1) + 1)
        for r in l["recibos"]:
            mapa[r["pagina"]] = r["codigo"]
        paginas.append(mapa)
    return {"competencia": base["competencia"], "tipo": tipo, "recibos": list(por_codigo.values()), "avisos": avisos,
            "paginas": paginas}
