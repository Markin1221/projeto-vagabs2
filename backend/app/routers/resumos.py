"""Resumos financeiros (área secreta): usa o mesmo token do Raio-X (cabeçalho X-Raiox-Token).

GET  /resumos/custos                custos fixos guardados (faixas de meses por categoria)
PUT  /resumos/custos                substitui os custos fixos
POST /resumos/custos/texto          lê faixas de um texto colado (ex.: mensagens do WhatsApp); não salva
POST /resumos/custos/extras-texto   lê outros custos avulsos de um texto ("CIM fevereiro 2026 120,50"); não salva
POST /resumos/custos/planilha       lê faixas de uma planilha ("2200,00 - 01/25"); não salva
POST /resumos/previa                confere os relatórios enviados e mostra as contas de cada mês
POST /resumos/gerar                 devolve um .zip com cada mês tratado + o resumo de todos (formato: xlsx, pdf ou ambos)
"""
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..desempenho import modulo, vez_na_fila
from ..models import ResumoCustos
from .area_restrita import exigir_raiox

rs = modulo("app.resumos")  # usa o openpyxl inteiro: só carrega quando alguém abre a área
router = APIRouter(prefix="/resumos", tags=["resumos"], dependencies=[Depends(exigir_raiox)])
MES = r"^\d{4}-(0[1-9]|1[0-2])$"


class Faixa(BaseModel):
    de: str = Field(pattern=MES)
    ate: str | None = Field(default=None, pattern=MES)
    valor: float


class Extra(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    mes: str = Field(pattern=MES)
    valor: float


class Custos(BaseModel):
    motorista1: list[Faixa] = []
    motorista2: list[Faixa] = []
    permissionario: list[Faixa] = []
    motoristasIguais: bool = True  # o valor do Motorista 1 vale para os dois
    extras: list[Extra] = []  # outros custos avulsos de um mês (ex.: parcela do CIM)


class Texto(BaseModel):
    texto: str
    categoria: str = "auto"


def ler_custos(db: Session) -> dict:
    c = db.get(ResumoCustos, "custos")
    d = json.loads(c.dados) if c else {}
    return {**{k: d.get(k, []) for k in rs.CATEGORIAS}, "motoristasIguais": d.get("motoristasIguais", True),
            "extras": d.get("extras", [])}


@router.get("/custos")
def custos(db: Session = Depends(get_db)):
    return ler_custos(db)


@router.put("/custos")
def salvar_custos(d: Custos, db: Session = Depends(get_db)):
    for lista in (d.motorista1, d.motorista2, d.permissionario):
        for f in lista:
            if f.ate and f.ate < f.de:
                raise HTTPException(422, f"Faixa invertida: {rs.rotulo(f.de)} até {rs.rotulo(f.ate)}.")
    c = db.get(ResumoCustos, "custos") or ResumoCustos(id="custos")
    c.dados = d.model_dump_json()
    db.add(c)
    db.commit()
    return ler_custos(db)


def _checar_cat(categoria: str):
    if categoria not in ("auto", "motoristas", *rs.CATEGORIAS):
        raise HTTPException(422, "Categoria inválida")


@router.post("/custos/texto")
def custos_texto(d: Texto):
    _checar_cat(d.categoria)
    return rs.ler_texto(d.texto, d.categoria)


@router.post("/custos/extras-texto")
def extras_texto(d: Texto):
    return rs.ler_extras(d.texto)


@router.post("/custos/planilha", dependencies=[Depends(vez_na_fila)])
def custos_planilha(arquivo: UploadFile = File(...), categoria: str = Form("auto")):
    _checar_cat(categoria)
    try:
        return rs.ler_planilha_custos(arquivo.file.read(), categoria)
    except Exception as e:
        raise HTTPException(422, f"Não consegui ler a planilha de custos: {e}")


def _arquivos(arquivos: list[UploadFile]) -> list[tuple[str, bytes]]:
    if not arquivos:
        raise HTTPException(422, "Envie pelo menos um relatório.")
    return [(a.filename or "relatorio.xlsx", a.file.read()) for a in arquivos]


@router.post("/previa", dependencies=[Depends(vez_na_fila)])
def previa(arquivos: list[UploadFile] = File(...), db: Session = Depends(get_db)):
    custos, meses, erros = ler_custos(db), [], []
    for nome, conteudo in _arquivos(arquivos):
        try:
            meses.append(rs.calcular(rs.ler_relatorio(conteudo, nome), custos))
        except Exception as e:
            erros.append(str(e) if isinstance(e, ValueError) else f"{nome}: {e}")
    meses.sort(key=lambda m: m["id"])
    return {"meses": meses, "erros": erros, "saldoTotal": round(sum(m["saldo"] for m in meses), 2)}


@router.post("/gerar", dependencies=[Depends(vez_na_fila)])
def gerar(arquivos: list[UploadFile] = File(...), formato: str = Form("xlsx"), db: Session = Depends(get_db)):
    if formato not in ("xlsx", "pdf", "ambos"):
        raise HTTPException(422, "Formato inválido (xlsx, pdf ou ambos)")
    try:
        conteudo, nome = rs.gerar_zip(_arquivos(arquivos), ler_custos(db), formato)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return Response(conteudo, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{nome}"'})
