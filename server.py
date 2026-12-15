#!/usr/bin/env python3
"""MozPar — remetente FCM via servidor Render (opcao B, sem cartao).

Endpoint POST /notificar, chamado pela app de quem envia a mensagem
(hook a ligar na app depois do deploy, com o URL final):
  Header: X-API-Key: <API_KEY das variaveis de ambiente>
  Body JSON: {"remetenteUid": "...", "destinatarioUid": "...",
              "texto": "...", "timestamp": 1234567890}

Seguranca:
- A chave da conta de servico Firebase vive SO na variavel de ambiente
  FIREBASE_SERVICE_ACCOUNT_JSON do Render. Nunca na app nem no chat.
- Antes de enviar, confirma no Realtime Database que a conversa
  conversas/<destinatario>/<remetente> tem mesmo esse timestamp e
  naoLidas > 0. Assim ninguem consegue inventar notificacoes falsas
  so com a API key.
- Anti-duplicados: cada timestamp so gera um push.

Limite honesto do Render gratis: o servico dorme sem uso; o primeiro
pedido pode demorar ~1 minuto a acordar, e o push atrasa esse tempo.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import firebase_admin
from firebase_admin import credentials, db, messaging

API_KEY = os.environ.get("API_KEY", "")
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
            "texto": str(texto or conversa.get("ultimaMensagem")
                         or "Nova mensagem"),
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
        if not API_KEY or self.headers.get("X-API-Key") != API_KEY:
            return self._responder(401, "api key invalida")
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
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
