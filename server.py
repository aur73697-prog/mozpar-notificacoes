#!/usr/bin/env python3
"""MozPar — remetente FCM via servidor Render (opcao B, sem cartao).

Endpoint POST /notificar, chamado pela app de quem envia a mensagem:
  Body JSON: {"remetenteUid": "...", "destinatarioUid": "...",
              "texto": "...", "timestamp": 1234567890}

Seguranca (sem API key na app, de proposito):
- Nao ha segredo embutido na app: qualquer chave dentro do APK pode
  ser extraida. Em vez disso, o servidor so envia depois de confirmar
  no Realtime Database que conversas/<destinatario>/<remetente> tem
  mesmo esse timestamp e naoLidas > 0, e usa o texto guardado na
  conversa (ultimaMensagem), nao o texto recebido no pedido. Assim
  ninguem consegue inventar notificacoes falsas nem texto falso so
  chamando o endpoint; no maximo dispara o aviso de uma mensagem real
  ainda nao lida, uma unica vez por timestamp.
- A chave da conta de servico Firebase vive SO na variavel de ambiente
  FIREBASE_SERVICE_ACCOUNT_JSON do Render. Nunca na app nem no chat.
- Anti-duplicados: cada timestamp so gera um push.
- Limite simples de pedidos por IP para travar abuso do endpoint.

Limite honesto do Render gratis: o servico dorme sem uso; o primeiro
pedido pode demorar ~1 minuto a acordar, e o push atrasa esse tempo.
"""
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import firebase_admin
from firebase_admin import credentials, db, messaging

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "https://mozpar-default-rtdb.firebaseio.com")

_sa = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "")
if _sa:
    firebase_admin.initialize_app(
        credentials.Certificate(json.loads(_sa)),
        {"databaseURL": DATABASE_URL})

_ultimo_push = {}  # (destinatario, remetente) -> timestamp ja enviado


def enviar_push(remetente, destinatario, texto, timestamp):
    """Devolve (status_http, mensagem)."""
    if not _sa:
        return 503, "servidor sem FIREBASE_SERVICE_ACCOUNT_JSON"
    conversa = db.reference(
        f"conversas/{destinatario}/{remetente}").get() or {}
    if int(conversa.get("timestamp") or 0) != int(timestamp):
        return 409, "timestamp nao corresponde a conversa"
    if int(conversa.get("naoLidas") or 0) <= 0:
        return 200, "sem mensagens nao lidas, nada a enviar"
    chave = (destinatario, remetente)
    if _ultimo_push.get(chave, 0) >= int(timestamp):
        return 200, "push ja enviado para este timestamp"
    token = db.reference(f"dados/{destinatario}/fcmToken").get()
    if not token:
        return 200, "destinatario ainda sem token FCM"
    nome = db.reference(f"dados/{remetente}/nome").get() or "MozPar"
    mensagem = messaging.Message(
        token=token,
        data={
            "tipo": "chat",
            "remetenteUid": remetente,
            "destinatarioUid": destinatario,
            "nome": str(nome),
            "texto": str(conversa.get("ultimaMensagem")
                         or "Nova mensagem")[:200],
            "timestamp": str(timestamp),
        },
        android=messaging.AndroidConfig(priority="high"),
    )
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{destinatario}/fcmToken").delete()
        return 200, "token invalido removido"
    _ultimo_push[chave] = int(timestamp)
    return 200, "push enviado"


_pedidos = {}  # ip -> [timestamps dos pedidos recentes]
_UID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _dentro_do_limite(ip):
    agora = time.time()
    recentes = [t for t in _pedidos.get(ip, []) if agora - t < 60]
    recentes.append(agora)
    _pedidos[ip] = recentes
    return len(recentes) <= 30


class Handler(BaseHTTPRequestHandler):
    def _responder(self, status, texto):
        corpo = json.dumps({"ok": status < 300, "mensagem": texto}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path == "/health":
            self._responder(200, "ok")
        else:
            self._responder(404, "nao encontrado")

    def do_POST(self):
        if self.path != "/notificar":
            return self._responder(404, "nao encontrado")
        if not _dentro_do_limite(self.client_address[0]):
            return self._responder(429, "demasiados pedidos, tenta depois")
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
            if tamanho > 4096:
                return self._responder(400, "pedido demasiado grande")
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
            if not (_UID.match(str(dados.get("remetenteUid", "")))
                    and _UID.match(str(dados.get("destinatarioUid", "")))):
                return self._responder(400, "uid invalido")
            status, texto = enviar_push(
                str(dados["remetenteUid"]),
                str(dados["destinatarioUid"]),
                dados.get("texto"),
                int(dados["timestamp"]),
            )
        except Exception as erro:  # corpo invalido ou erro Firebase
            return self._responder(400, f"pedido invalido: {erro}")
        self._responder(status, texto)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    porta = int(os.environ.get("PORT", "10000"))
    ThreadingHTTPServer(("0.0.0.0", porta), Handler).serve_forever()
