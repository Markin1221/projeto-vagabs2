"""A leitura rápida (pdfium) tem que dar o mesmo resultado da exata (pdfplumber)."""
from pathlib import Path

import pytest

from app import guias, leitor_pdf, recibos
from app.pdf import paginas
from tests.recibos_falsos import gerar_pdf, recibo

FIXTURES = Path(__file__).parent / "fixtures"
RECIBO = recibo(eventos=[("001", "Salário Base", "220:00", 3000.0, "V"), ("903", "INSS Folha", None, 248.58, "D")],
                rodape=[3000.0, 3000.0, 0, 3000.0, 240.0, 0, 0])


@pytest.mark.parametrize("arquivo", sorted(FIXTURES.glob("folha_*.pdf")), ids=lambda p: p.stem)
def test_folha_rapida_igual_a_exata(arquivo):
    pdf = arquivo.read_bytes()
    assert leitor_pdf._ler_pdf(pdf) == leitor_pdf._ler_pdf(pdf, exato=True)


@pytest.mark.parametrize("arquivo", sorted(FIXTURES.glob("guia_*.pdf")), ids=lambda p: p.stem)
def test_guia_rapida_igual_a_exata(arquivo, monkeypatch):
    rapida = guias.ler_guia(arquivo.read_bytes())
    monkeypatch.setattr(guias, "paginas", lambda pdf, maximo: paginas(pdf, exato=True, maximo=maximo))
    assert rapida and rapida == guias.ler_guia(arquivo.read_bytes())


def _contar_leituras(monkeypatch):
    feitas = []
    monkeypatch.setattr(recibos, "paginas", lambda pdf, exato=False, ate="": feitas.append(exato) or paginas(pdf, exato, ate=ate))
    recibos._lidos.clear()
    return feitas


def test_mesmo_pdf_nao_e_lido_de_novo_e_a_copia_e_independente(tmp_path, monkeypatch):
    feitas = _contar_leituras(monkeypatch)
    gerar_pdf([RECIBO], tmp_path / "r.pdf")
    primeiro = recibos.ler_recibos(tmp_path / "r.pdf")
    primeiro["recibos"].clear()
    assert len(recibos.ler_recibos(tmp_path / "r.pdf")["recibos"]) == 1
    assert feitas == [False]


def test_pagina_que_nao_fecha_e_confirmada_na_leitura_exata(tmp_path, monkeypatch):
    feitas = _contar_leituras(monkeypatch)
    gerar_pdf([dict(RECIBO, totais=(2999.0, 248.58))], tmp_path / "r.pdf")
    recibos.ler_recibos(tmp_path / "r.pdf")
    assert feitas == [False, True]


def test_ate_para_na_primeira_via(tmp_path):
    gerar_pdf([RECIBO], tmp_path / "r.pdf")
    texto = next(paginas(str(tmp_path / "r.pdf"), ate="DECLARO")).extract_text()
    assert "Salário Base" in texto and texto.count("DECLARO") == 1
