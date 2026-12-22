from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from .. import comparador
from ..desempenho import vez_na_fila

router = APIRouter(prefix="/comparador", tags=["comparador"], dependencies=[Depends(vez_na_fila)])


def _rodar(extrato, ddata, rende, creditos, datas):
    try:
        ex = comparador.ler_extrato(extrato.file.read())
        dd, origem = comparador.ler_ddata(ddata.file.read(), {l["Data"] for l in ex})
    except Exception as e:
        raise HTTPException(422, f"Erro ao ler os arquivos: {e}")
    if dd is None:
        raise HTTPException(422, "Não encontrei as colunas 'Data' e 'Valor' na planilha do DDATA.")
    if not dd:
        raise HTTPException(422, "Não encontrei na conferência as abas dos dias do extrato (ex.: '26.11.26') com valores.")
    if not ex:
        raise HTTPException(422, "Não encontrei lançamentos no extrato. Confira se o primeiro arquivo é o extrato do banco.")
    return comparador.comparar(ex, dd, rende, creditos, datas, origem)


@router.post("/comparar")
def comparar(extrato: UploadFile = File(...), ddata: UploadFile = File(...), ignorar_rende: bool = Form(True),
                   ignorar_creditos: bool = Form(False), ignorar_datas: bool = Form(False)):
    return _rodar(extrato, ddata, ignorar_rende, ignorar_creditos, ignorar_datas)


@router.post("/xlsx")
def baixar(extrato: UploadFile = File(...), ddata: UploadFile = File(...), ignorar_rende: bool = Form(True),
                 ignorar_creditos: bool = Form(False), ignorar_datas: bool = Form(False)):
    r = _rodar(extrato, ddata, ignorar_rende, ignorar_creditos, ignorar_datas)
    return Response(comparador.para_xlsx(r), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="pagamentos_faltando_{"conferencia" if r["origem"] == "Conferência" else "ddata"}.xlsx"'})
