"""Leitura e escrita de .xlsx linha a linha, com o openpyxl. Só listas e dicionários do Python."""
import io
import re
from datetime import date, datetime

_BR = re.compile(r"\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?!\d)")
_ISO = re.compile(r"\s*(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")


def _linhas(ws) -> list[list]:
    """Todas as linhas com a mesma largura (vazio = None)."""
    if hasattr(ws, "reset_dimensions"):
        ws.reset_dimensions()  # alguns sistemas gravam a dimensão errada
    linhas = [[int(v) if isinstance(v, float) and v.is_integer() else v for v in r] for r in ws.iter_rows(values_only=True)]
    largura = max(map(len, linhas), default=0)
    return [r + [None] * (largura - len(r)) for r in linhas]


def abas(conteudo: bytes):
    """Percorre as linhas de cada aba, uma aba por vez na memória."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            yield _linhas(ws)
    finally:
        wb.close()


def primeira_aba(conteudo: bytes) -> list[list]:
    return next(abas(conteudo))


def data(v) -> datetime | None:
    """Data do Excel ou texto ('01/08/2026', '2026-08-01'); None se não for uma data."""
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    if m := _BR.match(str(v)):
        d, mes, a = map(int, m.groups())
        a += 2000 if a < 100 else 0
    elif m := _ISO.match(str(v)):
        a, mes, d = map(int, m.groups())
    else:
        return None
    try:
        return datetime(a, mes, d)
    except ValueError:
        return None


def gravar(planilhas: list[tuple[str, dict[str, str], list[dict]]]) -> bytes:
    """[(nome da aba, {campo: título da coluna}, linhas)] -> .xlsx"""
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font
    wb = Workbook(write_only=True)
    for nome, colunas, linhas in planilhas:
        ws = wb.create_sheet(nome)
        cab = [WriteOnlyCell(ws, t) for t in colunas.values()]
        for c in cab:
            c.font = Font(bold=True)
        ws.append(cab)
        for l in linhas:
            ws.append([l.get(c) for c in colunas])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
