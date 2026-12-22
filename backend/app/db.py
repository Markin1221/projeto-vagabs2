from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL


class Base(DeclarativeBase):
    pass


# pre_ping: o Neon derruba conexões paradas; sem isso a primeira consulta depois da pausa dá erro
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def preparar_banco(eng) -> list[str]:
    """Cria as tabelas que faltam e, nas que já existem, as colunas novas (só as que aceitam vazio) que o modelo ganhou
    depois, ex.: `tamanho` no estoque. Não apaga nem altera nada que já está no banco."""
    colunas = {t: {c["name"] for c in cs} for (_, t), cs in inspect(eng).get_multi_columns().items()}  # todas numa ida só
    if any(t not in colunas for t in Base.metadata.tables):
        Base.metadata.create_all(eng)
    faltam = [(t.name, col) for t in Base.metadata.sorted_tables if t.name in colunas
              for col in t.columns if col.nullable and col.name not in colunas[t.name]]
    if faltam:
        with eng.begin() as con:
            for tabela, col in faltam:
                con.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {col.name} {col.type.compile(eng.dialect)}"))
    return [f"{tabela}.{col.name}" for tabela, col in faltam]
