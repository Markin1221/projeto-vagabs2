"""Carrega os dados base (centros de custo, itens de despesa e eventos) no banco.

    python -m app.seed.carregar            # cria as tabelas e insere o que faltar (não mexe no que já existe)
    python -m app.seed.carregar --reset    # APAGA todas as tabelas e recria tudo do zero a partir do seed

Os JSONs em app/seed/dados/ vêm da planilha base (scripts/gerar_seed_da_planilha.py)."""
import argparse
import json
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Base, criar_colunas_novas, engine
from ..models import PagamentoAgendado, ParametroFolha
from ..models import CentroCusto, Evento, EventoApelido, ItemDespesa, RegraClassificacao, LinhaQuinzena, RegraQuinzena, Configuracao, RaioxMes

DADOS = Path(__file__).parent / "dados"
LINHAS_REMOVIDAS = ["estorno_acordo"]
CONFIG_PADRAO = {"taxa_cooperativa": "1000.00", "taxa_sindicato": "100.00", "conta_quinzena": "12345-6",
                 # débito/crédito das intermunicipais: carro 04xx é do Terminal Tiuma, 11xx do Terminal Ponte
                 "terminais": '{"terminal_tiuma": ["04"], "terminal_ponte": ["11"]}'}

# Conferência de recibos. Só regras gerais: NADA de dado de funcionário aqui (o repositório é público).
PARAMETROS_FOLHA_PADRAO = {
    "tolerancia": 0.01, "salario_minimo": 1621.0, "insalubridade_pct": 0.10, "quebra_caixa_valor": 140.94,
    "periculosidade_pct": 0.30, "adicional_noturno_pct": 0.20, "hora_noturna_min": 52.5, "horas_mes": 220,
    "passagem_pct": 0.06, "adiantamento_pct": 0.40, "fgts_pct": 0.08, "fgts_aprendiz_pct": 0.02,
    "inss_faixas": [[1621.0, 0.075], [2902.84, 0.09], [4354.27, 0.12], [8475.55, 0.14]],
    # [até, alíquota, parcela a deduzir]; None = sem teto
    "irrf_faixas": [[2259.20, 0, 0], [2826.65, 0.075, 169.44], [3751.05, 0.15, 381.44], [4664.68, 0.225, 662.77], [None, 0.275, 896.0]],
    "irrf_redutor": {"isento_ate": 5000, "parcial_ate": 7350, "a": 978.62, "b": 0.133145},  # 2026: confirmar com a contadora
    "irrf_bloqueia": False, "feriados_extras": [],
    "codigos": {"001": "salario", "005": "decimo_salario", "106": "insalubridade", "020": "periculosidade",
                "108": "quebra_caixa", "107": "adicional_noturno", "401": "hora_extra_50", "147": "hora_extra_noturna",
                "420": "repouso", "460": "feriado", "105": "passagem", "606": "adiantamento", "629": "plano_saude",
                "630": "plano_odonto", "903": "inss", "899": "inss", "608": "primeira_parcela",
                "626": "info", "639": "info", "599": "info"},
}


def _ler(nome):
    return json.loads((DADOS / f"{nome}.json").read_text(encoding="utf-8"))


def carregar(db: Session) -> dict:
    """Insere o que ainda não existe. Devolve quantos registros novos entraram em cada tabela."""
    novos = {"centros_custo": 0, "itens_despesa": 0, "eventos": 0}
    centros = {c.codigo: c for c in db.scalars(select(CentroCusto))}
    for d in _ler("centros_custo"):
        if d["codigo"] in centros:  # cadastro de referência: nome e tipo acompanham o seed
            centros[d["codigo"]].nome, centros[d["codigo"]].tipo = d["nome"], d["tipo"]
        else:
            centros[d["codigo"]] = CentroCusto(**d)
            db.add(centros[d["codigo"]])
            novos["centros_custo"] += 1
    itens = {i.codigo: i for i in db.scalars(select(ItemDespesa))}
    for d in _ler("itens_despesa"):
        if d["codigo"] not in itens:
            itens[d["codigo"]] = ItemDespesa(**d)
            db.add(itens[d["codigo"]])
            novos["itens_despesa"] += 1
    db.flush()
    def chave(grupo, nome, desc, tipo):
        # nome do PDF identifica o evento; calculados usam descrição + tipo (débito/crédito têm a mesma descrição)
        return (grupo, nome) if nome else (grupo, desc, tipo)

    existentes = {chave(e.grupo, e.nome_pdf, e.descricao, e.tipo_lancamento): e for e in db.scalars(select(Evento))}
    nomes_apelidos = {a.nome.lower() for a in db.scalars(select(EventoApelido))}
    for d in _ler("eventos") + _ler("eventos_conselho"):
        apelidos = d.pop("apelidos", [])
        ev = existentes.get(chave(d.get("grupo", "folha"), d["nome_pdf"], d["descricao"], d["tipo_lancamento"]))
        if ev is None:
            centro, item = d.pop("centro_custo_fixo"), d.pop("item_despesa")
            ev = Evento(**d, centro_custo_fixo=centros[centro] if centro else None,
                        item_despesa=itens[item] if item else None)
            db.add(ev)
            novos["eventos"] += 1
        for nome in apelidos:  # apelidos que faltam entram mesmo em evento já existente
            if nome.lower() not in nomes_apelidos:
                ev.apelidos.append(EventoApelido(nome=nome))
                nomes_apelidos.add(nome.lower())
    existentes_r = {(r.kw.upper(), r.nat) for r in db.scalars(select(RegraClassificacao))}
    novos["regras"] = 0
    for d in _ler("regras_classificacao"):
        if (d["kw"].upper(), d["nat"]) not in existentes_r:
            db.add(RegraClassificacao(**d))
            existentes_r.add((d["kw"].upper(), d["nat"]))
            novos["regras"] += 1
    # quinzena dos permissionários: linhas do lançamento, regras dos eventos e valores da taxa
    for l in db.scalars(select(LinhaQuinzena).where(LinhaQuinzena.codigo.in_(LINHAS_REMOVIDAS))):
        db.delete(l)  # linhas que existiam por engano na planilha base
    for l in db.scalars(select(LinhaQuinzena).where(LinhaQuinzena.codigo == "acordo", LinhaQuinzena.tipo_lancamento == "DEBITO")):
        l.tipo_lancamento = "CREDITO"  # erro da planilha antiga: acordo é sempre crédito (confirmado pela cooperativa)
    linhas_q = {l.codigo for l in db.scalars(select(LinhaQuinzena))}
    novos["quinzena_linhas"] = 0
    for d in _ler("quinzena_linhas"):
        if d["codigo"] not in linhas_q:
            db.add(LinhaQuinzena(**d)); novos["quinzena_linhas"] += 1
    regras_q = {r.padrao.upper() for r in db.scalars(select(RegraQuinzena))}
    novos["quinzena_regras"] = 0
    for d in _ler("quinzena_regras"):
        if d["padrao"].upper() not in regras_q:
            db.add(RegraQuinzena(**d)); novos["quinzena_regras"] += 1
    # sem repetir uma ida ao banco por chave
    ja_config, ja_param = set(db.scalars(select(Configuracao.chave))), set(db.scalars(select(ParametroFolha.chave)))
    for chave, valor in CONFIG_PADRAO.items():
        if chave not in ja_config:
            db.add(Configuracao(chave=chave, valor=valor))
    for chave, valor in PARAMETROS_FOLHA_PADRAO.items():
        if chave not in ja_param:
            db.add(ParametroFolha(chave=chave, valor=json.dumps(valor)))
    novos["raiox_base"] = carregar_raiox_base(db, commit=False)
    novos["pagamentos"] = carregar_pagamentos_base(db)
    db.commit()
    return novos


def carregar_raiox_base(db: Session, commit: bool = True) -> int:
    """Meses da época boa (nov/25 a fev/26) usados como base do Raio-X. Só entram se não houver nenhum mês antigo."""
    if db.scalar(select(RaioxMes.id).where(RaioxMes.formato == "antigo").limit(1)):
        return 0
    n = 0
    for d in _ler("raiox_base"):
        if db.get(RaioxMes, d["id"]) is None:
            db.add(RaioxMes(id=d["id"], rotulo=d["rotulo"], formato=d["formato"], arquivo=d["arquivo"],
                            enviado_em=d["enviadoEm"], dados=json.dumps(d, ensure_ascii=False)))
            n += 1
    if commit:
        db.commit()
    return n


PAGAMENTOS_VERSAO = "2"  # 1: só a Paula (dia 1, errado); 2: todos os pagamentos das caixas de texto da planilha


def carregar_pagamentos_base(db: Session) -> int:
    """Pagamentos iniciais do calendário (da planilha calendario.xlsx). Cada versão entra uma vez só: o que for
    editado ou excluído na tela não volta. Na versão 2, o "Paula Fenatral" da versão 1 vira "ADVOGADA FENATRAL"
    (dia 4) e só entram os pagamentos cujo nome ainda não existe."""
    flag = db.get(Configuracao, "pagamentos_base")
    if flag is not None and flag.valor >= PAGAMENTOS_VERSAO:
        return 0
    base = _ler("pagamentos")
    antigo = db.scalar(select(PagamentoAgendado).where(PagamentoAgendado.titulo == "Paula Fenatral"))
    if antigo:
        novo = next(d for d in base if d["titulo"] == "ADVOGADA FENATRAL")
        antigo.titulo, antigo.detalhes, antigo.dias, antigo.observacao = novo["titulo"], novo["detalhes"], novo["dias"], None
    existentes = {t.casefold() for t in db.scalars(select(PagamentoAgendado.titulo))}
    n = 0
    for d in base:
        if d["titulo"].casefold() in existentes:
            continue
        d = {**d, "inicio": date.fromisoformat(d["inicio"]), "fim": date.fromisoformat(d["fim"]) if d["fim"] else None}
        db.add(PagamentoAgendado(**d, ativo=True))
        n += 1
    if flag is None:
        db.add(Configuracao(chave="pagamentos_base", valor=PAGAMENTOS_VERSAO))
    else:
        flag.valor = PAGAMENTOS_VERSAO
    return n


def resetar(db_engine=engine) -> None:
    Base.metadata.drop_all(db_engine)
    Base.metadata.create_all(db_engine)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="apaga todas as tabelas antes de carregar")
    args = ap.parse_args()
    if args.reset:
        resetar()
    else:
        Base.metadata.create_all(engine)
        criar_colunas_novas(engine)
    with Session(engine) as sessao:
        print("Inseridos:", carregar(sessao))
