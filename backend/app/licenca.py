"""Licença com validade do VAGABS.

O sistema roda enquanto houver uma data de validade no futuro, guardada no banco
(tabela licenca_estado). Renovar e bloquear são feitos pela Central de Notificações:
o dono manda uma frase-senha na conversa do bot e o sistema aplica ao checar o bot.
A segurança está no TOKEN do bot ser só do dono (guarde fora do repositório).

Falha de rede, bot fora do ar ou banco indisponível NUNCA travam nem destravam o
sistema: a data guardada é a única fonte da verdade. Só expira quando a data passa
ou com o comando de bloquear. Sem validade definida, não bloqueia (uso local/testes).

Variáveis de ambiente (defina no Render):
  CENTRAL_URL, CENTRAL_TOKEN   endereço e token do bot (token = senha, fora do repo)
  LICENCA_MESES                meses por renovação (padrão 1)
  LICENCA_AVISO_DIAS           avisar o dono a tantos dias do fim (padrão 7)
  LICENCA_CONTATO              texto da tela de licença expirada
  LICENCA_SENHA_RENOVAR        frase que renova (padrão "renovar vagabs")
  LICENCA_SENHA_BLOQUEAR       frase que bloqueia já (padrão "bloquear vagabs")
  LICENCA_POLL_SEG             intervalo mínimo entre consultas ao bot (padrão 600)

Tudo pode ser feito pelo bot, mandando na conversa:
  licenca 2027-02-01   -> define a validade nessa data (aceita 31/12/2027 também)
  renovar vagabs       -> soma LICENCA_MESES à validade atual
  bloquear vagabs      -> trava o sistema na hora

Ou pela linha de comando, apontando para o mesmo banco:
  python -m app.licenca definir 2027-02-01
  python -m app.licenca estado
"""
import calendar
import datetime as dt
import json
import os
import time
import urllib.request

from fastapi.responses import JSONResponse
from sqlalchemy import Column, String

from .db import Base, SessionLocal, engine

CENTRAL_URL = os.getenv("CENTRAL_URL", "").rstrip("/")
CENTRAL_TOKEN = os.getenv("CENTRAL_TOKEN", "")
MESES = int(os.getenv("LICENCA_MESES", "1"))
AVISO_DIAS = int(os.getenv("LICENCA_AVISO_DIAS", "7"))
CONTATO = os.getenv("LICENCA_CONTATO", "Entre em contato com o responsável pelo sistema para renovar a licença.")
SENHA_RENOVAR = os.getenv("LICENCA_SENHA_RENOVAR", "renovar vagabs").strip().lower()
SENHA_BLOQUEAR = os.getenv("LICENCA_SENHA_BLOQUEAR", "bloquear vagabs").strip().lower()
SENHA_DEFINIR = os.getenv("LICENCA_SENHA_DEFINIR", "licenca").strip().lower()  # "licenca 2027-02-01"
POLL_SEG = int(os.getenv("LICENCA_POLL_SEG", "600"))

ABERTAS = ("/saude", "/login")
_CACHE_SEG = 60
_cache = {"t": 0.0, "v": ("ok", None)}  # evita ler o banco a cada requisição


class LicencaEstado(Base):
    __tablename__ = "licenca_estado"
    chave = Column(String, primary_key=True)
    valor = Column(String)


def _ler(db, chave, padrao=None):
    linha = db.get(LicencaEstado, chave)
    return linha.valor if linha else padrao


def _gravar(db, chave, valor):
    linha = db.get(LicencaEstado, chave)
    if linha:
        linha.valor = valor
    else:
        db.add(LicencaEstado(chave=chave, valor=valor))
    db.commit()


def _parse_data(s):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    return None


def _soma_meses(d, n):
    m = d.month - 1 + n
    ano = d.year + m // 12
    mes = m % 12 + 1
    return dt.date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1]))


def _bot(metodo, **params):
    if not (CENTRAL_URL and CENTRAL_TOKEN):
        return None
    url = f"{CENTRAL_URL}/bot{CENTRAL_TOKEN}/{metodo}"
    req = urllib.request.Request(url, json.dumps(params).encode(), {"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def _consultar_bot(db):
    """Lê mensagens novas do bot e aplica renovar/bloquear. Erro de rede é ignorado."""
    try:
        offset = int(_ler(db, "central_offset", "0"))
        resp = _bot("getUpdates", timeout=0, offset=offset)
        if not resp or not resp.get("ok"):
            return
        for upd in resp["result"]:
            offset = max(offset, upd["update_id"] + 1)
            msg = upd.get("message") or {}
            if (msg.get("from") or {}).get("is_bot"):
                continue
            texto = (msg.get("text") or "").strip().lower()
            if texto == SENHA_RENOVAR:
                hoje = dt.date.today()
                atual = dt.date.fromisoformat(_ler(db, "expira", hoje.isoformat()))
                nova = _soma_meses(max(atual, hoje), MESES)
                _gravar(db, "expira", nova.isoformat())
                _gravar(db, "avisado_para", "")
                _bot("sendMessage", text=f"\u2705 VAGABS renovado at\u00e9 {nova.strftime('%d/%m/%Y')}.", type="notification")
            elif texto == SENHA_BLOQUEAR:
                _gravar(db, "expira", (dt.date.today() - dt.timedelta(days=1)).isoformat())
                _bot("sendMessage", text="\u26d4 VAGABS bloqueado. O sistema est\u00e1 fora do ar.", type="notification")
            elif texto.startswith(SENHA_DEFINIR + " "):
                d = _parse_data(texto[len(SENHA_DEFINIR):])
                if d:
                    _gravar(db, "expira", d.isoformat())
                    _gravar(db, "avisado_para", "")
                    _bot("sendMessage", text=f"\u2705 VAGABS com licen\u00e7a at\u00e9 {d.strftime('%d/%m/%Y')}.", type="notification")
                else:
                    _bot("sendMessage", text=f'Data n\u00e3o entendida. Use: "{SENHA_DEFINIR} 2027-02-01".', type="notification")
            elif texto in ("help", "ajuda", "comandos"):
                atual = _ler(db, "expira")
                atual = dt.date.fromisoformat(atual).strftime("%d/%m/%Y") if atual else "sem validade definida"
                _bot("sendMessage", type="notification", text=(
                    "Comandos do VAGABS:\n"
                    f'\u2022 "{SENHA_DEFINIR} 2027-02-01" \u2014 define a validade nessa data\n'
                    f'\u2022 "{SENHA_RENOVAR}" \u2014 soma {MESES} m\u00eas(es)\n'
                    f'\u2022 "{SENHA_BLOQUEAR}" \u2014 trava o sistema agora\n'
                    f"Validade atual: {atual}"))
        _gravar(db, "central_offset", str(offset))
    except Exception:
        pass  # bot fora do ar nunca pode travar nem destravar o sistema


def _avisar_se_perto(db, expira):
    """Avisa o dono quando falta pouco (uma vez por validade)."""
    try:
        faltam = (expira - dt.date.today()).days
        if faltam > AVISO_DIAS or _ler(db, "avisado_para", "") == expira.isoformat():
            return
        venceu = faltam < 0
        _bot("sendMessage",
             text=(f"\U0001f511 A licen\u00e7a do VAGABS {'venceu' if venceu else f'vence em {faltam} dia(s)'} "
                   f"({expira.strftime('%d/%m/%Y')}).\n"
                   f'Para renovar por {MESES} m\u00eas(es), responda: "{SENHA_RENOVAR}".'),
             type="notification", priority="high" if venceu else "normal")
        _gravar(db, "avisado_para", expira.isoformat())
    except Exception:
        pass


def estado():
    """('ok'|'expirada'|'sem_licenca', data_iso|None). Em cache por _CACHE_SEG; consulta o bot no máx. a cada POLL_SEG.
    Qualquer erro (banco fora, etc.) devolve 'ok' para nunca travar por engano."""
    agora = time.time()
    if agora - _cache["t"] < _CACHE_SEG:
        return _cache["v"]
    try:
        with SessionLocal() as db:
            if agora - float(_ler(db, "ultimo_poll", "0") or 0) >= POLL_SEG:
                _gravar(db, "ultimo_poll", str(agora))
                _consultar_bot(db)
            iso = _ler(db, "expira")
            if not iso:
                v = ("sem_licenca", None)
            else:
                expira = dt.date.fromisoformat(iso)
                _avisar_se_perto(db, expira)
                v = (("ok" if expira >= dt.date.today() else "expirada"), iso)
    except Exception:
        v = ("ok", None)
    _cache.update(t=agora, v=v)
    return v


def saude():
    return {"licenca": estado()[0], "contato": CONTATO}


async def exigir_licenca(request, call_next):
    """Middleware: com a licença expirada, toda rota (menos /saude, /login e o preflight) responde 503."""
    if request.method != "OPTIONS" and request.url.path not in ABERTAS and estado()[0] == "expirada":
        return JSONResponse({"ok": False, "licenca": "expirada", "contato": CONTATO}, status_code=503)
    return await call_next(request)


if __name__ == "__main__":
    import sys

    def _autoteste():
        assert _soma_meses(dt.date(2026, 1, 31), 1) == dt.date(2026, 2, 28)
        assert _soma_meses(dt.date(2026, 12, 15), 1) == dt.date(2027, 1, 15)
        assert _soma_meses(dt.date(2026, 11, 30), 2) == dt.date(2027, 1, 30)
        print("autoteste ok")

    cmd = sys.argv[1] if len(sys.argv) > 1 else "estado"
    if cmd == "autoteste":
        _autoteste()
    else:
        LicencaEstado.__table__.create(engine, checkfirst=True)
        if cmd == "definir" and len(sys.argv) > 2:
            d = dt.date.fromisoformat(sys.argv[2])
            with SessionLocal() as db:
                _gravar(db, "expira", d.isoformat())
                _gravar(db, "avisado_para", "")
            print("validade definida para", d.isoformat())
        elif cmd == "estado":
            _cache["t"] = 0
            print(estado())
        else:
            print("uso: python -m app.licenca [definir AAAA-MM-DD | estado | autoteste]")
