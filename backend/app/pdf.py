"""Leitura de PDF com o pdfium: devolve as mesmas palavras e posições do pdfplumber, umas 8 vezes mais rápido e com
uma fração da memória (o pdfplumber guarda cada letra e cada traço de todas as páginas até fechar o arquivo).
`exato=True` lê com o pdfplumber: é a reserva para quando a leitura rápida não fecha a conta."""
import ctypes
import io
import threading
from math import hypot

from .desempenho import modulo

pdfium = modulo("pypdfium2")
raw = modulo("pypdfium2.raw")
pdfplumber = modulo("pdfplumber")
utils = modulo("pdfplumber.utils")
DESCIDA = 0.21  # quanto a letra desce da linha de base (Arial/Helvetica), como o pdfplumber calcula
_trava = threading.RLock()  # o pdfium não aceita duas threads ao mesmo tempo


def _letras(pagina, altura: float, ate: str = "") -> list[dict]:
    texto = pagina.get_textpage()
    try:
        tp, caixa, saida = texto.raw, raw.FS_RECTF(), []
        x, base, escala = ctypes.c_double(), ctypes.c_double(), raw.FS_MATRIX()
        limite = 0.0
        unicode_, gerada, medir = raw.FPDFText_GetUnicode, raw.FPDFText_IsGenerated, raw.FPDFText_GetLooseCharBox
        origem, tamanho = raw.FPDFText_GetCharOrigin, raw.FPDFText_GetFontSize
        for i in range(raw.FPDFText_CountChars(tp)):
            u = unicode_(tp, i)
            if u in (0, 10, 13) or (u == 32 and gerada(tp, i) == 1):  # espaço inventado pelo pdfium: não está no PDF
                continue
            medir(tp, i, caixa)
            # altura pela linha de base: a caixa da letra acentuada varia e tiraria a palavra da linha
            origem(tp, i, x, base)
            corpo = tamanho(tp, i)
            if not 0.8 < (caixa.top - caixa.bottom) / (corpo or 1) < 1.6:  # fonte escalada: ex. corpo 44 desenhado a 16%
                raw.FPDFText_GetMatrix(tp, i, escala)
                corpo *= hypot(escala.c, escala.d)
            fundo = altura - base.value + DESCIDA * corpo
            topo = fundo - corpo
            if limite and topo > limite:
                break
            saida.append({"text": "-" if u == 2 else chr(u), "x0": caixa.left, "x1": caixa.right, "top": topo,
                          "bottom": fundo, "doctop": topo, "width": caixa.right - caixa.left,
                          "height": corpo, "upright": True})
            if ate and not limite and chr(u) == ate[-1] and "".join(l["text"] for l in saida[-len(ate):]) == ate:
                limite = topo + 30
        return saida
    finally:
        texto.close()


class Pagina:
    """O pedaço da página do pdfplumber que o sistema usa: width, height, extract_words, extract_text e crop."""
    def __init__(self, letras, largura, altura):
        self.chars, self.width, self.height = letras, largura, altura
        self._palavras = None

    def extract_words(self) -> list[dict]:
        if self._palavras is None:
            self._palavras = utils.extract_words(self.chars)
        return self._palavras

    def extract_text(self) -> str:
        return utils.extract_text(self.chars)

    def crop(self, area):
        return Pagina(utils.crop_to_bbox(self.chars, area), area[2] - area[0], area[3] - area[1])


def paginas(pdf, exato: bool = False, maximo: int | None = None, ate: str = ""):
    """Percorre as páginas de `pdf` (bytes ou caminho), soltando a memória de cada uma antes de abrir a próxima.
    `ate`: na leitura rápida, para de ler quando o PDF passa para baixo da linha desse texto."""
    if exato:
        with pdfplumber.open(io.BytesIO(pdf) if isinstance(pdf, bytes) else pdf) as doc:
            for p in doc.pages[:maximo]:
                yield p
                p.close()
        return
    with _trava:  # só durante cada passo no pdfium, nunca durante o `yield`: um erro lá fora não pode deixá-la presa
        doc = pdfium.PdfDocument(pdf)
        total = len(doc)
    try:
        for i in range(min(total, maximo or total)):
            with _trava:
                p = doc[i]
                largura, altura = p.get_size()
                pagina = Pagina(_letras(p, altura, ate), largura, altura)
                p.close()
            yield pagina
    finally:
        with _trava:
            doc.close()


def imagem(pdf, pagina: int, resolucao: int):
    """Uma página como imagem do Pillow."""
    with _trava:
        doc = pdfium.PdfDocument(pdf)
        try:
            return doc[pagina].render(scale=resolucao / 72).to_pil()
        finally:
            doc.close()
