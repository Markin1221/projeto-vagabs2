"""Conferência dos recibos da folha: conferir PDFs, texto para a contadora, planilha de pagamento e cadastro."""
import io
import json
import re
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..conferencia_folha import calendario, conferir, texto_contadora
from ..db import get_db
from ..desempenho import vez_na_fila
from ..models import Funcionario, ParametroFolha
from ..nomes import casar_nome, chave_pessoa, nome_pessoa
from ..recibos import ReciboInvalido, juntar, ler_recibos
from ..seed.carregar import PARAMETROS_FOLHA_PADRAO

router = APIRouter(prefix="/conferencia-folha", tags=["conferencia-folha"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NUMERICOS = ("salario", "plano_odonto", "plano_saude", "valor_fixo",
             "fgts_pct", "passagem_pct", "insalubridade_pct", "periculosidade_pct")


class FuncionarioIn(BaseModel):
    nome: str
    codigo_folha: str | None = None
    cargo: str = ""
    salario: float | None = None
    status: str = "ATIVO"
    forma_pagamento: str = "conta"
    conta: str = ""
    cpf: str = ""
    chave_pix: str = ""
    agencia: str = ""
    banco_obs: str = ""
    insalubridade: bool = False
    periculosidade: bool = False
    quebra_caixa: bool = False
    tem_passagem: bool = False
    aprendiz: bool = False
    fgts_pct: float | None = Field(None, ge=0, le=1)
    passagem_pct: float | None = Field(None, ge=0, le=1)
    insalubridade_pct: float | None = Field(None, ge=0, le=1)
    periculosidade_pct: float | None = Field(None, ge=0, le=1)
    plano_odonto: float = 0
    plano_saude: float = 0
    fora_da_folha: bool = False
    valor_fixo: float | None = None
    ordem: int = 1000


def _out(f: Funcionario) -> dict:
    d = {k: getattr(f, k) for k in ["id", *FuncionarioIn.model_fields]}
    for k in NUMERICOS:
        d[k] = None if d[k] is None else float(d[k])
    return d


def _parametros(db: Session) -> dict:
    return {p.chave: json.loads(p.valor) for p in db.scalars(select(ParametroFolha))}


def _ler_pdfs(arquivos: list[UploadFile]) -> dict:
    lidos = []
    for a in arquivos:
        try:
            lidos.append(ler_recibos(a.file.read()))
        except ReciboInvalido as e:
            raise HTTPException(422, str(e))
        except Exception:
            raise HTTPException(422, "Esse PDF não parece ser de recibos.")
    try:
        return juntar(lidos)
    except ReciboInvalido as e:
        raise HTTPException(422, str(e))


def _casar(db: Session, dados: dict) -> dict:
    """Funcionário de cada recibo: pelo código da folha; senão pelo nome (e grava o código para a próxima vez)."""
    funcs = list(db.scalars(select(Funcionario)))
    por_codigo = {f.codigo_folha: f for f in funcs if f.codigo_folha}

    def livres(com_sem_recibo=False):  # quem recebe sem recibo (diretoria...) só casa com nome igual
        return [f for f in funcs if not f.codigo_folha and (com_sem_recibo or not f.fora_da_folha)]

    def ligar(rec, f):
        f.codigo_folha, f.fora_da_folha = rec["codigo"], False
        por_codigo[rec["codigo"]] = f

    # 1º os nomes iguais de todos os recibos, depois os parecidos: assim "MARIA" não pega o cadastro do "Mario"
    for rec in dados["recibos"]:
        if rec["codigo"] not in por_codigo:
            iguais = [f for f in livres(True) if chave_pessoa(f.nome) == chave_pessoa(rec["nome"])]
            igual = iguais[0] if len(iguais) == 1 else None
            if igual:
                ligar(rec, igual)
    for rec in dados["recibos"]:
        if rec["codigo"] not in por_codigo:
            candidatos = {f.nome: f for f in livres()}
            nome = casar_nome(rec["nome"], list(candidatos))
            if nome:
                ligar(rec, candidatos[nome])
    db.commit()
    return {c: _out(f) for c, f in por_codigo.items()}


def _conferir(db: Session, arquivos, dias_uteis=None, dom_fer=None) -> dict:
    dados = _ler_pdfs(arquivos)
    p = _parametros(db)
    cal = None
    if dados["tipo"] == "mensal":
        cal = calendario(dados["competencia"], p.get("feriados_extras", []))
        if dias_uteis and dom_fer:
            cal = {**cal, "dias_uteis": dias_uteis, "dom_fer": dom_fer}
    out = conferir(dados, _casar(db, dados), p, cal)
    out["avisos"] = dados.get("avisos", [])
    out["paginas"] = dados.get("paginas", [])
    return out


@router.post("/conferir", dependencies=[Depends(vez_na_fila)])
def rota_conferir(arquivos: list[UploadFile] = File(...), dias_uteis: int | None = Form(None), dom_fer: int | None = Form(None),
                  db: Session = Depends(get_db)):
    return _conferir(db, arquivos, dias_uteis, dom_fer)


class TextoIn(BaseModel):
    itens: list[dict]
    tipo: str
    competencia: str


@router.post("/texto")
def rota_texto(d: TextoIn):
    return {"texto": texto_contadora(d.itens, d.tipo, d.competencia)}


@router.post("/planilha", dependencies=[Depends(vez_na_fila)])
def rota_planilha(arquivos: list[UploadFile] = File(...), extras: str = Form("[]"), fora: str = Form("{}"),
                  forcar: bool = Form(False), dias_uteis: int | None = Form(None), dom_fer: int | None = Form(None),
                  db: Session = Depends(get_db)):
    from ..folha_pagamento_xlsx import gerar_planilha, titulo
    conf = _conferir(db, arquivos, dias_uteis, dom_fer)
    if conf["totais"]["erro"] and not forcar:
        raise HTTPException(409, "A folha ainda tem erros. Mande o texto para a contadora ou gere mesmo assim.")
    try:
        extras_l, fora_d = json.loads(extras or "[]"), {int(k): v for k, v in json.loads(fora or "{}").items()}
    except (ValueError, AttributeError):
        raise HTTPException(422, "Linhas avulsas ou valores fora da folha em formato inválido.")
    funcs = [_out(f) for f in db.scalars(select(Funcionario))]
    for f in funcs:
        if f["id"] in fora_d:
            f["valor_fixo"] = fora_d[f["id"]]
    nome = "FOLHA - " + titulo(conf["tipo"], conf["competencia"]).replace("/", "-") + ".xlsx"
    return Response(gerar_planilha(conf, funcs, extras_l), media_type=XLSX,
                    headers={"Content-Disposition": f"attachment; filename=\"folha.xlsx\"; filename*=UTF-8''{quote(nome)}"})


# ---------- cadastro ----------
@router.get("/funcionarios")
def listar(db: Session = Depends(get_db)):
    return [_out(f) for f in db.scalars(select(Funcionario).order_by(Funcionario.ordem, Funcionario.nome))]


def _codigo_livre(db: Session, codigo: str | None, id_: int | None = None):
    if codigo:
        for f in db.scalars(select(Funcionario).where(Funcionario.codigo_folha == codigo, Funcionario.id != (id_ or 0))):
            f.codigo_folha = None
        db.flush()


@router.post("/funcionarios")
def criar(d: FuncionarioIn, db: Session = Depends(get_db)):
    _codigo_livre(db, d.codigo_folha)
    f = Funcionario(**d.model_dump())
    db.add(f)
    db.commit()
    return _out(f)


@router.put("/funcionarios/{id_}")
def editar(id_: int, d: FuncionarioIn, db: Session = Depends(get_db)):
    f = db.get(Funcionario, id_)
    if not f:
        raise HTTPException(404, "Funcionário não encontrado")
    _codigo_livre(db, d.codigo_folha, id_)
    for k, v in d.model_dump().items():
        setattr(f, k, v)
    db.commit()
    return _out(f)


@router.delete("/funcionarios/{id_}")
def apagar(id_: int, db: Session = Depends(get_db)):
    f = db.get(Funcionario, id_)
    if not f:
        raise HTTPException(404, "Funcionário não encontrado")
    db.delete(f)
    db.commit()
    return {"ok": True}


class SalariosIn(BaseModel):
    itens: list[dict]


@router.post("/funcionarios/atualizar-salarios")
def atualizar_salarios(d: SalariosIn, db: Session = Depends(get_db)):
    salarios = {i["codigo_folha"]: i["salario"] for i in d.itens}
    n = 0
    for f in db.scalars(select(Funcionario).where(Funcionario.codigo_folha.in_(salarios))):
        f.salario, n = salarios[f.codigo_folha], n + 1
    db.commit()
    return {"atualizados": n}


class VincularIn(BaseModel):
    codigo_folha: str
    nome_pdf: str
    funcionario_id: int | None = None
    salario: float | None = None
    cargo: str = ""


def _novo(d: VincularIn) -> Funcionario:
    return Funcionario(nome=nome_pessoa(d.nome_pdf), cargo=d.cargo, salario=d.salario, codigo_folha=d.codigo_folha,
                       aprendiz="aprendiz" in d.cargo.lower())


@router.post("/vincular")
def vincular(d: VincularIn, db: Session = Depends(get_db)):
    _codigo_livre(db, d.codigo_folha, d.funcionario_id)
    if d.funcionario_id:
        f = db.get(Funcionario, d.funcionario_id)
        if not f:
            raise HTTPException(404, "Funcionário não encontrado")
        f.codigo_folha, f.fora_da_folha = d.codigo_folha, False
    else:
        f = _novo(d)
        db.add(f)
    db.commit()
    return _out(f)


@router.post("/criar-todos")
def criar_todos(itens: list[VincularIn], db: Session = Depends(get_db)):
    """Cadastra de uma vez quem está nos recibos: ou entram todos, ou nenhum. Quem já tem cadastro é pulado."""
    novos = {d.codigo_folha: d for d in itens}
    for codigo in db.scalars(select(Funcionario.codigo_folha).where(Funcionario.codigo_folha.in_(novos))):
        del novos[codigo]
    db.add_all(map(_novo, novos.values()))
    db.commit()
    return {"criados": len(novos)}


@router.get("/parametros")
def parametros(db: Session = Depends(get_db)):
    return _parametros(db)


def _parametro_valido(k: str, v) -> bool:
    """Um valor errado aqui derruba todas as conferências, então só entra o que tem o formato do padrão."""
    padrao = PARAMETROS_FOLHA_PADRAO[k]
    def numero(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)
    if isinstance(padrao, bool):
        return isinstance(v, bool)
    if numero(padrao):
        return numero(v) and v >= 0
    if k == "feriados_extras":
        if not isinstance(v, list):
            return False
        for f in v:
            m = re.fullmatch(r"(\d{4}-)?(\d{2})-(\d{2})", str(f))
            if not m:
                return False
            try:
                date(int(m.group(1)[:4]) if m.group(1) else 2024, int(m.group(2)), int(m.group(3)))
            except ValueError:
                return False
        return True
    if k == "inss_faixas":
        return isinstance(v, list) and len(v) > 0 and all(isinstance(x, list) and len(x) == 2 and all(numero(y) for y in x) for x in v)
    return type(v) is type(padrao)


@router.put("/parametros")
def editar_parametros(d: dict, db: Session = Depends(get_db)):
    for k, v in d.items():
        if k not in PARAMETROS_FOLHA_PADRAO:
            raise HTTPException(422, f"Parâmetro desconhecido: {k}")
        if not _parametro_valido(k, v):
            raise HTTPException(422, f"Valor inválido para {k}.")
    for k, v in d.items():
        p = db.get(ParametroFolha, k) or ParametroFolha(chave=k)
        p.valor = json.dumps(v)
        db.add(p)
    db.commit()
    return _parametros(db)


# ---------- importar planilhas ----------
def _txt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _num(v) -> float:
    return float(v) if isinstance(v, (int, float)) else 0.0


class _Importador:
    def __init__(self, db: Session):
        self.db = db
        self.funcs = list(db.scalars(select(Funcionario)))
        self.criados = self.atualizados = 0
        self.vistos: set[int] = set()
        self.ignorados: list[str] = []
        self.nao_casados: list[str] = []

    def achar_ou_criar(self, nome: str, criar: bool = True) -> Funcionario | None:
        nome = " ".join(nome.split())
        achado = casar_nome(nome, [f.nome for f in self.funcs])
        f = next((x for x in self.funcs if x.nome == achado), None) if achado else None
        if f is None and not criar:
            self.nao_casados.append(nome)
            return None
        if f is None:
            f = Funcionario(nome=nome)
            self.db.add(f)
            self.funcs.append(f)
            self.criados += 1
        elif id(f) not in self.vistos:
            self.atualizados += 1
        self.vistos.add(id(f))
        return f


def _importar_folha(ws, imp: _Importador):
    titulo_bloco, cab, forma, vistos = "", None, None, set()
    for row in ws.iter_rows(values_only=True):
        a = _txt(row[0] if row else None)
        cheios = [c for c in row if c not in (None, "")]
        if not a:
            continue
        if a in ("NOME", "DIRETORIA E ASSESSORIAS"):
            cab = {_txt(c).upper(): i for i, c in enumerate(row) if c is not None}
            if a == "DIRETORIA E ASSESSORIAS":
                forma = "transferencia"
            elif "CHAVE PIX" in cab:
                forma = "pix"
            elif titulo_bloco == "CHEQUE":
                forma = "cheque"
            elif "CONTA" in cab:
                forma = "conta"
            else:
                forma = "dinheiro"
            continue
        if len(cheios) == 1 and isinstance(row[0], str):
            titulo_bloco, cab = a.upper(), None
            continue
        if cab is None or a.upper() == "TOTAL":
            if a.upper() == "TOTAL":
                cab = None
            continue
        chave = " ".join(a.split()).lower()
        if chave in vistos:
            imp.ignorados.append(a)
            continue
        vistos.add(chave)

        def col(nome):
            i = cab.get(nome)
            return row[i] if i is not None and i < len(row) else None

        f = imp.achar_ou_criar(a)
        f.forma_pagamento = forma
        if forma == "transferencia":
            f.cargo = _txt(row[1]) or f.cargo
            f.agencia, f.conta, f.cpf = _txt(col("AG")), _txt(col("CONTA")), _txt(col("CPF"))
            g = row[6] if len(row) > 6 else None
            f.banco_obs = g.strip() if isinstance(g, str) else ""
            if not f.codigo_folha:  # quem já tem recibo não vira "sem recibo" (senão recebe duas vezes)
                f.fora_da_folha, f.valor_fixo = True, _num(col("VALOR"))
        else:
            f.cargo = _txt(col("CARGO")) or f.cargo
            f.aprendiz = f.aprendiz or "aprendiz" in f.cargo.lower()  # marcado à mão não desmarca
            st = _txt(col("STATUS")).upper()
            f.status = "AFASTADO" if st == "AFASTADO" else "ATIVO"
            if forma == "conta":
                f.conta, f.cpf = _txt(col("CONTA")), _txt(col("CPF"))
            elif forma == "pix":
                f.chave_pix = _txt(col("CHAVE PIX"))
            elif forma == "cheque":
                f.cpf = _txt(col("CPF"))
            if "R$" in cab and not f.codigo_folha:  # bloco de quem não tem recibo (assessoria, conselho)
                f.fora_da_folha, f.valor_fixo = True, _num(col("R$"))


def _importar_conferencia(wb, imp: _Importador):
    if "SALARIO" in wb.sheetnames:
        for row in list(wb["SALARIO"].iter_rows(values_only=True))[1:]:
            row = list(row) + [None] * 10
            nome = _txt(row[1])
            if not nome:
                continue
            f = imp.achar_ou_criar(nome, criar=False)
            if f is None:
                continue
            funcao = _txt(row[2])
            f.cargo = f.cargo or funcao
            # o salário NÃO vem daqui: a aba é "SALARIO 2025" e está desatualizada; ele é confirmado pelo PDF na tela
            f.insalubridade = bool(_num(row[5]))
            f.quebra_caixa = bool(_num(row[6]))
            f.periculosidade = bool(_num(row[7]))
            f.tem_passagem = bool(_num(row[8])) and _txt(row[9]).lower() not in ("sem passagem", "afastado")
            f.aprendiz = f.aprendiz or "aprendiz" in funcao.lower()
    if "PLANOS" in wb.sheetnames:
        for row in list(wb["PLANOS"].iter_rows(values_only=True))[1:]:
            row = list(row) + [None] * 3
            f = imp.achar_ou_criar(_txt(row[0]), criar=False) if _txt(row[0]) else None
            if f:
                f.plano_odonto, f.plano_saude = round(_num(row[1]), 2), round(_num(row[2]), 2)


@router.post("/funcionarios/importar", dependencies=[Depends(vez_na_fila)])
def importar(arquivo: UploadFile = File(...), db: Session = Depends(get_db)):
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(arquivo.file.read()), data_only=True)
    except Exception:
        raise HTTPException(422, "Não consegui abrir a planilha. Ela é um arquivo .xlsx?")
    imp = _Importador(db)
    if "SALARIO" in wb.sheetnames or "PLANOS" in wb.sheetnames:
        _importar_conferencia(wb, imp)
    else:
        _importar_folha(wb.worksheets[0], imp)
    db.commit()
    return {"criados": imp.criados, "atualizados": imp.atualizados, "ignorados": imp.ignorados,
            "nao_casados": sorted(set(imp.nao_casados))}
