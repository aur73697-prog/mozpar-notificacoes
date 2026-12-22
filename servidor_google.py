# MozPar - Entrar com Google (lado do servidor Render, Python)
# O servidor mozpar-notificacoes e Python (server.py, BaseHTTPRequestHandler),
# por isso o servidor-google.js (Express) nao serve aqui: esta e a versao
# equivalente em Python, so com biblioteca padrao.
# Variaveis no Render (nunca na app nem no GitHub):
#   GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET
# Redirect autorizado no cliente Web "MozPar Render" (Google Cloud):
#   https://mozpar-notificacoes.onrender.com/google/callback
# Fluxo: app abre /google/entrar -> janela Google ->
# /google/callback troca o codigo por id_token ->
# redireciona mozpar://google-auth?idToken=... para a app.
import hmac
import json
import os
import secrets
import urllib.parse
import urllib.request

REDIRECT = "https://mozpar-notificacoes.onrender.com/google/callback"
COOKIE_ESTADO = "mozpar_google_estado"


def _redirecionar(handler, destino, cookie=None):
    handler.send_response(302)
    handler.send_header("Location", destino)
    if cookie:
        handler.send_header("Set-Cookie", cookie)
    handler.send_header("Content-Length", "0")
    handler.end_headers()


def _voltar_app(handler, qs):
    _redirecionar(handler, "mozpar://google-auth?" + qs)


def tratar_google(handler, caminho):
    """Trata /google/entrar e /google/callback. Devolve True se tratou."""
    if caminho == "/google/entrar":
        client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        if not client_id:
            _voltar_app(handler, "erro=config")
            return True
        estado = secrets.token_hex(16)
        cookie = (
            COOKIE_ESTADO + "=" + estado
            + "; HttpOnly; Secure; SameSite=Lax; Path=/google; Max-Age=600"
        )
        parametros = urllib.parse.urlencode({
            "client_id": client_id,
            "redirect_uri": REDIRECT,
            "response_type": "code",
            "scope": "openid email profile",
            "prompt": "select_account",
            "state": estado,
        })
        _redirecionar(
            handler,
            "https://accounts.google.com/o/oauth2/v2/auth?" + parametros,
            cookie=cookie,
        )
        return True

    if caminho == "/google/callback":
        try:
            consulta = urllib.parse.parse_qs(
                urllib.parse.urlparse(handler.path).query)
            def primeiro(nome):
                valores = consulta.get(nome) or [""]
                return valores[0]
            if primeiro("error"):
                _voltar_app(handler, "erro=cancelado")
                return True
            estado_cookie = ""
            for parte in (handler.headers.get("Cookie") or "").split(";"):
                parte = parte.strip()
                if parte.startswith(COOKIE_ESTADO + "="):
                    estado_cookie = parte.split("=", 1)[1]
            codigo = primeiro("code")
            estado = primeiro("state")
            if (not codigo or not estado_cookie
                    or not hmac.compare_digest(estado, estado_cookie)):
                _voltar_app(handler, "erro=estado")
                return True
            corpo = urllib.parse.urlencode({
                "code": codigo,
                "client_id": os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
                "client_secret": os.environ.get(
                    "GOOGLE_CLIENT_SECRET", "").strip(),
                "redirect_uri": REDIRECT,
                "grant_type": "authorization_code",
            }).encode()
            pedido = urllib.request.Request(
                "https://oauth2.googleapis.com/token",
                data=corpo,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            with urllib.request.urlopen(pedido, timeout=15) as resposta:
                dados = json.loads(resposta.read().decode("utf-8"))
            id_token = dados.get("id_token") or ""
            if not id_token:
                _voltar_app(handler, "erro=token")
                return True
            _voltar_app(
                handler,
                "idToken=" + urllib.parse.quote(id_token, safe=""))
            return True
        except Exception:
            _voltar_app(handler, "erro=servidor")
            return True

    return False
