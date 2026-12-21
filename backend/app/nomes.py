"""Nomes de pessoas: grafia padrão, chave para comparar e casamento tolerante (PDF × cadastro)."""
import difflib
import unicodedata

PARTICULAS = {"da", "de", "do", "das", "dos", "e"}


def nome_pessoa(p: str | None) -> str:
    """'  joão  DA silva ' -> 'João da Silva' (assim a mesma pessoa não aparece duas vezes)."""
    partes = (p or "").split()
    return " ".join(w.lower() if i and w.lower() in PARTICULAS else w.capitalize() for i, w in enumerate(partes))


def chave_pessoa(p: str | None) -> str:
    """Para comparar nomes: sem acento, minúsculo e sem 'da/de/do'. 'Joao Silva' == 'João da Silva'."""
    s = unicodedata.normalize("NFD", p or "").encode("ascii", "ignore").decode().lower()
    return " ".join(w for w in s.split() if w not in PARTICULAS)


def _token_bate(curto: str, longos: list[str]) -> bool:
    for t in longos:
        if curto == t or (len(curto) == 1 and t.startswith(curto)) or (len(t) == 1 and curto.startswith(t)):
            return True
        if len(curto) > 2 and len(t) > 2 and difflib.SequenceMatcher(None, curto, t).ratio() >= 0.75:
            return True
    return False


def _casa(a: str, b: str) -> bool:
    ta, tb = chave_pessoa(a).split(), chave_pessoa(b).split()
    if not ta or not tb or not _token_bate(ta[0], [tb[0]]):
        return False
    curto, longo = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return all(_token_bate(t, longo) for t in curto)


def casar_nome(nome: str, candidatos: list[str]) -> str | None:
    """Acha o candidato que é a mesma pessoa ('RAUL GUSMAO DE PINHO' ~ 'Rauz Gusmao'); None se nenhum ou mais de um."""
    k = chave_pessoa(nome)
    iguais = [c for c in candidatos if chave_pessoa(c) == k]
    if len(iguais) == 1:
        return iguais[0]
    achados = [c for c in candidatos if _casa(nome, c)]
    return achados[0] if len(achados) == 1 else None
