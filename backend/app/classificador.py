"""Classificador do extrato do DDATA Sol (base): regra explícita → já preenchido no Sol → heurísticas simples
→ manual. O aprendizado por histórico (padrões/favorecidos) do script antigo ainda não foi trazido."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import RegraClassificacao
from .planilha import gravar, primeira_aba

COLS = ["data", "banco", "origem", "tipo", "titulo", "descricao", "centro", "item", "fonte", "valor", "saldo", "obs"]
_TEXTO = ["data", "banco", "origem", "tipo", "titulo", "descricao", "centro", "item", "fonte", "obs"]
ITEM_TRANSF = "521 - TRANSFERÊNCIAS ENTRE BANCOS"
ITEM_FORNECEDOR = "520 - FORNECEDORES A PAGAR DDA"
CENTRO_PADRAO = "CTPAS - CONTAS DE PASSAGENS"


def _limpa(v):
    if v is None:
        return None
    s = str(v).strip()
    return None if s in ("", "—", "nan") else s


def _valor(v) -> float | None:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def ler_extrato_sol(conteudo: bytes) -> list[dict]:
    """xlsx do Sol: título na linha 1, cabeçalho na 2, colunas B:M."""
    linhas = primeira_aba(conteudo)
    if not linhas or len(linhas[0]) <= len(COLS):
        raise ValueError("O arquivo não parece o extrato do Sol (esperava as colunas B a M).")
    saida = []
    for n, r in enumerate(linhas[2:], start=3):
        l = dict(zip(COLS, r[1:]))
        l = {"linha_origem": n, **l, **{c: _limpa(l[c]) for c in _TEXTO}, "valor": _valor(l["valor"])}
        if l["tipo"] is not None or l["titulo"] is not None:
            saida.append(l)
    return saida


def _casar(regras, texto, tipo):
    t = (texto or "").upper()
    nat = "DEBITO" if (tipo or "").upper().startswith("DEB") or (tipo or "").upper().startswith("DÉB") else "CREDITO"
    for r in regras:
        if r[0] in t and (r[1].nat is None or r[1].nat == nat):
            return r[1]
    return None


def classificar(db: Session, lancamentos: list[dict]) -> list[dict]:
    regras = [(r.kw.upper(), r) for r in db.scalars(select(RegraClassificacao).order_by(RegraClassificacao.id))]
    saida = []
    for l in lancamentos:
        titulo, desc = l["titulo"] or "", l["descricao"] or ""
        linha = {"linha_origem": l["linha_origem"], "data": l["data"], "tipo": l["tipo"], "origem": l["origem"],
                 "titulo": titulo, "descricao": desc, "valor": l["valor"],
                 "centro": None, "item": None, "fonte": None, "forma": None, "titulo_sugerido": None,
                 "como": "manual", "regra_id": None, "regra_kw": None}
        r = _casar(regras, f"{titulo} {desc}", l["tipo"])
        if r:
            linha.update(centro=r.centro or None, item=r.item or None, fonte=r.fonte or l["fonte"], forma=r.forma or None,
                         titulo_sugerido=r.titulo or None, como="regra", regra_id=r.id, regra_kw=r.kw)
        elif l["item"]:
            linha.update(centro=l["centro"], item=l["item"], fonte=l["fonte"], como="sol")
        elif l["origem"] == "Transferência":
            linha.update(item=ITEM_TRANSF, como="heuristica")
        elif "BOLETO" in f"{titulo} {desc}".upper() and (l["tipo"] or "").upper().startswith("DEB"):
            linha.update(centro=CENTRO_PADRAO, item=ITEM_FORNECEDOR, como="heuristica")
        saida.append(linha)
    return saida


def resumo(linhas: list[dict]) -> dict:
    r = {"total": len(linhas), "regra": 0, "sol": 0, "heuristica": 0, "manual": 0}
    for l in linhas:
        r[l["como"]] += 1
    return r


def para_xlsx(linhas: list[dict]) -> bytes:
    colunas = {"linha_origem": "Linha no Sol", "data": "Data", "tipo": "Tipo", "origem": "Origem", "titulo": "Título",
               "descricao": "Descrição", "valor": "Valor", "centro": "Centro de custo", "item": "Item de despesa",
               "fonte": "Fonte de recurso", "forma": "Forma de pagamento", "titulo_sugerido": "Título sugerido",
               "como": "Classificado por", "regra_kw": "Regra"}
    return gravar([("Classificação", colunas, linhas)])
