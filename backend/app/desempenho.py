"""O que mantém a API leve no plano grátis do Render (512 MB, uma fração de CPU):
- `modulo`: bibliotecas pesadas só entram na memória no primeiro uso;
- `vez_na_fila`: leitura de arquivo pesado roda uma por vez; as outras esperam sem ocupar memória nem travar a API."""
import asyncio
import ctypes
import gc
import sys
from importlib import import_module

from starlette.concurrency import run_in_threadpool


class modulo:
    """`pdfium = modulo("pypdfium2")`: igual ao módulo, mas o import só acontece quando algo dele é usado."""
    def __init__(self, nome: str):
        self._nome = nome

    def __getattr__(self, atributo):
        return getattr(import_module(self._nome), atributo)


_fila = asyncio.Semaphore(1)
_libc = ctypes.CDLL("libc.so.6") if sys.platform == "linux" else None


def devolver_memoria() -> None:
    """O Python guarda a memória que liberou; aqui ela volta para o sistema (senão o Render só vê crescer)."""
    gc.collect()
    if hasattr(_libc, "malloc_trim"):
        _libc.malloc_trim(0)


async def vez_na_fila():
    """Dependência das rotas que abrem PDF ou planilha."""
    async with _fila:
        try:
            yield
        finally:
            await run_in_threadpool(devolver_memoria)
