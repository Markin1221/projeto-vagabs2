"""Módulos do sistema: o servidor só tem as funções escritas em backend/modulos.txt.

Módulo fora do arquivo não registra rota (a API responde 404) e não aparece na tela: o front lê a lista em /saude.
O nome do módulo é o fim do endereço da tela (/estoque -> estoque, /pagina-secreta/resumos -> resumos).
Módulo novo: acrescente aqui, em modulos.txt e no menu do front (layout.jsx de (sistema) ou operacoes.js)."""
from importlib import import_module
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent.parent / "modulos.txt"

# módulo -> arquivos de app/routers de que ele precisa (os repetidos entram uma vez só)
MODULOS = {
    "folha": ["centros_custo", "eventos", "folha"],
    "conferencia": ["conferencia_folha"],
    "funcionarios": ["conferencia_folha"],
    "quinzena": ["centros_custo", "quinzena"],
    "extrato": ["comparador"],
    "caixinha": ["centros_custo", "caixinha"],
    "orcamento": ["orcamento"],
    "estoque": ["estoque"],
    "calendario": ["pagamentos"],
    "tapa-buraco": ["area_restrita", "raiox"],
    "resumos": ["area_restrita", "resumos"],
    "classificador": ["classificador"],
}


def ler(texto: str) -> list[str]:
    """Nomes do arquivo, sem comentários. Nome errado impede de subir: melhor que uma função sumir sem aviso."""
    nomes = [n for linha in texto.splitlines() if (n := linha.split("#")[0].strip().lower())]
    errados = [n for n in nomes if n not in MODULOS]
    if errados:
        raise ValueError(f"modulos.txt: não existe o módulo {', '.join(errados)}. Os que existem: {', '.join(MODULOS)}.")
    return list(dict.fromkeys(nomes))


ATIVOS = ler(ARQUIVO.read_text(encoding="utf-8-sig"))


def registrar(app, ativos: list[str]) -> None:
    """Importa e liga só as rotas dos módulos ativos."""
    for nome in dict.fromkeys(r for m in ativos for r in MODULOS[m]):
        app.include_router(import_module(f"app.routers.{nome}").router)
