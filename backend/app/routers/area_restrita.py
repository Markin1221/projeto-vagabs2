"""Porta da área restrita, usada pelo Raio-X e pelos Resumos: uma senha própria (RAIOX_SENHA), além da senha geral.

POST /raiox/login   troca a senha por um token (mandado depois no cabeçalho X-Raiox-Token)
"""
import hashlib
import hmac
import time

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from .. import config

router = APIRouter(prefix="/raiox", tags=["raiox"])


def _token() -> str:
    return hmac.new(config.RAIOX_SENHA.encode(), b"vagabs-raiox", hashlib.sha256).hexdigest()


def exigir_raiox(x_raiox_token: str = Header(default="")):
    if not config.RAIOX_SENHA or not hmac.compare_digest(x_raiox_token.strip(), _token()):
        raise HTTPException(403, "Área protegida. Entre com a senha do Raio-X.")


class Login(BaseModel):
    senha: str


@router.post("/login")
def login(d: Login):
    if not config.RAIOX_SENHA:
        raise HTTPException(403, "Aba fechada: defina RAIOX_SENHA no servidor.")
    if not hmac.compare_digest(d.senha.strip(), config.RAIOX_SENHA):
        time.sleep(0.8)
        raise HTTPException(403, "Senha do Raio-X incorreta")
    return {"token": _token()}
