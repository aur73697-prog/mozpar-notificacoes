#!/usr/bin/env python3
"""MozPar — remetente FCM via servidor Render (opcao B, sem cartao).

Endpoint POST /notificar, chamado pela app de quem envia a mensagem:
    Body JSON: {"remetenteUid": "...", "destinatarioUid": "...",
                "texto": "...", "timestamp": 1234567890}

Endpoint POST /notificar-chamada, chamado pela app de quem liga:
    Body JSON: {"remetenteUid": "...", "destinatarioUid": "...",
                "timestamp": 1234567890, "chatID": "..."}
    So envia depois de confirmar em chamadas/<destinatario> que
    de=<remetente>, estado="a_chamar", ts=<timestamp> e idade <= 90s.
    Push FCM data-only {tipo: chamada, remetenteUid, nome, chatID,
    timestamp}, prioridade alta Android e ttl de 75s.

Endpoint POST /assinar-foto {uid} -> assinatura Cloudinary (foto de perfil)
Endpoint POST /assinar-audio {uid} -> assinatura Cloudinary (audio)
  Endpoint POST /notificar-reacao, chamado pela app de quem reage:
    Body JSON: {"remetenteUid": "...", "destinatarioUid": "...",
                "emoji": "...", "origem": "privado"|"global",
                "texto": "...", "chaveAviso": "...",
                "timestamp": 1234567890}
    So envia depois de confirmar em
    notificacoes/<destinatario>/<chaveAviso> que tipo="reacao",
    de=<remetente> e timestamp corresponde (segundos ou milissegundos).
    Push FCM data-only {tipo: reacao, remetenteUid, destinatarioUid,
    nome, emoji, origem, texto, chaveAviso, timestamp}, prioridade
    alta Android.

Endpoint POST /notificar-global
Corpo JSON: {"remetenteUid": "...", "nome": "...", "texto": "...",
             "timestamp": 1234567890, "chaveMensagem": "..."}
Confirma em PapoGlobal/mensagens/CHAVE o remetente (ID) e o timestamp;
nome/texto verdadeiros vem da base. Envia push data-only de prioridade
alta Android para o topico FCM mozpar_global (tipo "global").

Endpoint POST /notificar-resposta-global
Corpo JSON: {"remetenteUid": "...", "destinatarioUid": "...",
             "texto": "...", "chaveAviso": "...", "timestamp": 1234567890}
Confirma em notificacoes/DESTINATARIO/CHAVEAVISO que tipo="resposta",
origem="global", de=remetente e timestamp corresponde (s ou ms); texto
verdadeiro vem do aviso. Push data-only de prioridade alta Android para
o token do destinatario (tipo "resposta_global"). O push global inclui
tambem respUid da mensagem.

Endpoint POST /notificar-gosto
Corpo JSON: {"remetenteUid": "...", "destinatarioUid": "...",
             "timestamp": 1234567890, "match": false}
Confirma em notificacoes/DESTINATARIO/REMETENTE que tipo esta em
(gosto, match, like), de=remetente e timestamp corresponde (s ou ms).
Push data-only de prioridade alta Android para o token do destinatario
(tipo "match" se match ou tipo="match", senao "gosto").

Endpoint POST /notificar-premium
Corpo JSON: {"uid": "..."}
Confirma em dados/<uid> que premium esta ativo, premiumDesde e
recente (ate 7 dias) e premiumAte ainda nao acabou; le o token
em dados/<uid>/fcmToken e envia FCM parabens Premium
(tipo "premium_parabens"), prioridade alta Android.

Endpoint POST /notificar-desbanido
Corpo JSON: {"uid": "...", "timestamp": 1234567890}
Confirma em dados/<uid> que ban esta false e o timestamp e
recente (ate 7 dias); le dados/<uid>/fcmToken e envia FCM
conta desbanida (tipo "conta_desbanida"), prioridade alta.

Endpoint POST /notificar-publicacao
Corpo JSON: {"autorUid":"...","tipo":"story"|"feed","chave":"..."}
Confirma publicacao real recente em dados/AUTOR/stories225/CHAVE ou
dados/AUTOR/feed249/CHAVE e avisa so pessoas com conversa reciproca
nao removida. Respeita bloqueios, banido e notificacoesMensagens.
Push FCM data-only prioridade alta (tipo story/feed).

Endpoint POST /notificar-feed-interacao
Corpo JSON: {"remetenteUid":"...","destinatarioUid":"...",
             "chave":"...","tipo":"gosto"|"comentario",
             "chaveComentario":"..."}
Confirma publicacao real do destinatario e gosto/comentario
verdadeiro recente do remetente em avisos/feed249gosto_* ou
avisos/feed249coment_*. Respeita bloqueios, banido e
notificacoesMensagens. Push FCM data-only prioridade alta
(tipo feed_gosto/feed_comentario), tocar abre a publicacao.

Endpoint POST /notificar-online
Corpo JSON: {"remetenteUid": "...", "timestamp": 1234567890}
Confirma em dados/REMETENTE que online=true e ultimoAcesso ha menos
de 3 minutos; avisa os contactos com conversa reciproca nao removida
(sem cooldown; anti-duplicado so da mesma entrada). Push data-only de prioridade alta
Android para o token de cada contacto (tipo "online", com nome/foto).
Resposta {"ok": true, "enviados": N}; 409 se nao estiver online.

Endpoint POST /notificar-grupo
Corpo {"remetenteUid","autoridadeUid","grupoId","timestamp"}.
Confirma grupo/membro/mensagem real ou convite admin recente;
push data-only tipo grupo para membros.

Endpoint POST /apagar-foto-grupo
So criador, grupo ja apagado, publicId exato do grupo;
apaga foto no Cloudinary. Trocar foto usa public_id fixo
com overwrite+invalidate, por isso nao acumula antigas.

Endpoint POST /apagar-audio-expirado
So dono, pendente confirmado e depois de 7 dias; apaga
audio Cloudinary. limpar_audios_expirados262() e para
cron Render aprovado, varre pendentes expirados.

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
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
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
_ultimo_push_chamada = {}  # (destinatario, remetente) -> timestamp ja enviado
_ultimo_push_reacao = {}  # (destinatario, chaveAviso) -> timestamp ja enviado
_ultimo_push_global = {}  # chaveMensagem -> timestamp ja enviado
_ultimo_push_resposta_global = {}  # (destinatario, chaveAviso) -> timestamp
_ultimo_push_gosto = {}  # (destinatario, remetente) -> timestamp ja enviado
_ultimo_push_online = {}  # (remetente, destinatario) -> ultimo timestamp enviado
_ultimo_push_publicacao256 = {}  # (tipo, autor, chave, destinatario) -> True
_ultimo_push_feed257 = {}  # (tipo, remetente, dono, chave, extra) -> True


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


def enviar_push_chamada(remetente, destinatario, chat_id, timestamp):
    """Devolve (status_http, mensagem)."""
    if not _sa:
        return 503, "servidor sem FIREBASE_SERVICE_ACCOUNT_JSON"
    chamada = db.reference(f"chamadas/{destinatario}").get() or {}
    if not isinstance(chamada, dict):
        return 409, "chamada nao corresponde"
    try:
        ts = int(chamada.get("ts") or 0)
    except (TypeError, ValueError):
        return 409, "chamada nao corresponde"
    if (chamada.get("de") != remetente
            or chamada.get("estado") != "a_chamar"
            or ts != int(timestamp)):
        return 409, "chamada nao corresponde"
    # ts pode vir em segundos ou milissegundos; normaliza para segundos.
    ts_segundos = ts / 1000 if ts > 10_000_000_000 else ts
    if time.time() - ts_segundos > 90:
        return 409, "chamada expirada"
    chave = (destinatario, remetente)
    if _ultimo_push_chamada.get(chave, 0) >= int(timestamp):
        return 200, "push de chamada ja enviado para este timestamp"
    token = db.reference(f"dados/{destinatario}/fcmToken").get()
    if not token:
        return 404, "destinatario ainda sem token FCM"
    nome = db.reference(f"dados/{remetente}/nome").get() or "MozPar"
    mensagem = messaging.Message(
        token=token,
        data={"tipo": "chamada", "remetenteUid": remetente,
              "nome": str(nome), "chatID": str(chat_id),
              "timestamp": str(timestamp)},
        android=messaging.AndroidConfig(
            priority="high", ttl=timedelta(seconds=75)))
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{destinatario}/fcmToken").delete()
        return 404, "token invalido removido"
    _ultimo_push_chamada[chave] = int(timestamp)
    return 200, "push de chamada enviado"


def enviar_push_reacao(remetente, destinatario, emoji, origem, texto,
                       chave_aviso, timestamp):
    """Devolve (status_http, mensagem)."""
    if not _sa:
        return 503, "servidor sem FIREBASE_SERVICE_ACCOUNT_JSON"
    aviso = db.reference(
        f"notificacoes/{destinatario}/{chave_aviso}").get() or {}
    if not isinstance(aviso, dict):
        return 409, "reacao nao corresponde"
    try:
        ts = int(aviso.get("timestamp") or 0)
    except (TypeError, ValueError):
        return 409, "reacao nao corresponde"
    # timestamp pode vir em segundos ou milissegundos, como na chamada.
    if (aviso.get("tipo") != "reacao"
            or aviso.get("de") != remetente
            or not (ts == int(timestamp)
                    or ts == int(timestamp) * 1000
                    or ts * 1000 == int(timestamp))):
        return 409, "reacao nao corresponde"
    chave = (destinatario, chave_aviso)
    if _ultimo_push_reacao.get(chave) == int(timestamp):
        return 200, "push de reacao ja enviado para este timestamp"
    token = db.reference(f"dados/{destinatario}/fcmToken").get()
    if not isinstance(token, str) or not token.strip():
        return 404, "destinatario ainda sem token FCM"
    nome = db.reference(f"dados/{remetente}/nome").get() or "MozPar"
    mensagem = messaging.Message(
        token=token,
        data={"tipo": "reacao", "remetenteUid": remetente,
              "destinatarioUid": destinatario, "nome": str(nome),
              "emoji": str(emoji)[:32], "origem": str(origem),
              "texto": str(texto or "")[:200],
              "chaveAviso": str(chave_aviso),
              "timestamp": str(timestamp)},
        android=messaging.AndroidConfig(priority="high"))
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{destinatario}/fcmToken").delete()
        return 404, "token invalido removido"
    except Exception:
        return 502, "falha ao enviar push de reacao"
    _ultimo_push_reacao[chave] = int(timestamp)
    return 200, "push de reacao enviado"


def enviar_push_global(remetente, chave_mensagem, timestamp):
    """Devolve (status_http, mensagem)."""
    if not _sa:
        return 503, "servidor sem FIREBASE_SERVICE_ACCOUNT_JSON"
    msg = db.reference(f"PapoGlobal/mensagens/{chave_mensagem}").get() or {}
    if not isinstance(msg, dict) or not msg:
        return 409, "mensagem nao encontrada"
    if msg.get("ID") != remetente:
        return 409, "remetente nao bate"
    try:
        ts = int(msg.get("timestamp") or 0)
    except (TypeError, ValueError):
        return 409, "timestamp nao bate"
    if ts != int(timestamp):
        return 409, "timestamp nao bate"
    if msg.get("tipo") in ("emoji", "saiu"):
        return 409, "aviso do sistema"
    if _ultimo_push_global.get(chave_mensagem, 0) >= int(timestamp):
        return 200, "push global ja enviado para este timestamp"
    nome = str(msg.get("nome") or "MozPar")
    texto = str(msg.get("text") or "Nova mensagem")[:200]
    mensagem = messaging.Message(
        topic="mozpar_global",
        data={
            "tipo": "global",
            "remetenteUid": remetente,
            "respUid": str(msg.get("respUid") or ""),
            "nome": nome,
            "texto": texto,
            "timestamp": str(timestamp),
        },
        android=messaging.AndroidConfig(priority="high"),
    )
    try:
        messaging.send(mensagem)
    except Exception:
        return 502, "falha ao enviar push global"
    _ultimo_push_global[chave_mensagem] = int(timestamp)
    return 200, "push global enviado"


def enviar_push_resposta_global(remetente, destinatario, chave_aviso, timestamp):
    """Devolve (status_http, mensagem)."""
    if not _sa:
        return 503, "servidor sem FIREBASE_SERVICE_ACCOUNT_JSON"
    aviso = db.reference(
        f"notificacoes/{destinatario}/{chave_aviso}").get() or {}
    if not isinstance(aviso, dict) or not aviso:
        return 409, "aviso nao encontrado"
    if aviso.get("tipo") != "resposta":
        return 409, "tipo nao bate"
    if aviso.get("origem") != "global":
        return 409, "origem nao bate"
    if aviso.get("de") != remetente:
        return 409, "remetente nao bate"
    try:
        ts = int(aviso.get("timestamp") or 0)
    except (TypeError, ValueError):
        return 409, "timestamp nao bate"
    if not (ts == int(timestamp) or ts == int(timestamp) * 1000
            or ts * 1000 == int(timestamp)):
        return 409, "timestamp nao bate"
    chave = (destinatario, chave_aviso)
    if _ultimo_push_resposta_global.get(chave) == int(timestamp):
        return 200, "push de resposta global ja enviado para este timestamp"
    token = db.reference(f"dados/{destinatario}/fcmToken").get()
    if not isinstance(token, str) or not token.strip():
        return 404, "destinatario ainda sem token FCM"
    nome = db.reference(f"dados/{remetente}/nome").get() or "MozPar"
    mensagem = messaging.Message(
        token=token,
        data={
            "tipo": "resposta_global",
            "remetenteUid": remetente,
            "destinatarioUid": destinatario,
            "nome": str(nome),
            "texto": str(aviso.get("texto") or "Nova mensagem")[:200],
            "chaveAviso": chave_aviso,
            "timestamp": str(timestamp),
        },
        android=messaging.AndroidConfig(priority="high"),
    )
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{destinatario}/fcmToken").delete()
        return 404, "token invalido removido"
    except Exception:
        return 502, "falha ao enviar push de resposta global"
    _ultimo_push_resposta_global[chave] = int(timestamp)
    return 200, "push de resposta global enviado"


def enviar_push_gosto(remetente, destinatario, timestamp, match):
    """Devolve (status_http, mensagem)."""
    if not _sa:
        return 503, "servidor sem FIREBASE_SERVICE_ACCOUNT_JSON"
    aviso = db.reference(
        f"notificacoes/{destinatario}/{remetente}").get() or {}
    if not isinstance(aviso, dict) or not aviso:
        return 409, "aviso nao encontrado"
    if aviso.get("tipo") not in ("gosto", "match", "like"):
        return 409, "tipo nao bate"
    if aviso.get("de") != remetente:
        return 409, "remetente nao bate"
    try:
        ts = int(aviso.get("timestamp") or 0)
    except (TypeError, ValueError):
        return 409, "timestamp nao bate"
    if not (ts == int(timestamp) or ts == int(timestamp) * 1000
            or ts * 1000 == int(timestamp)):
        return 409, "timestamp nao bate"
    chave = (destinatario, remetente)
    if _ultimo_push_gosto.get(chave) == int(timestamp):
        return 200, "push de gosto ja enviado para este timestamp"
    token = db.reference(f"dados/{destinatario}/fcmToken").get()
    if not isinstance(token, str) or not token.strip():
        return 404, "destinatario ainda sem token FCM"
    nome = db.reference(f"dados/{remetente}/nome").get() or "Alguem"
    tipo = "match" if (match or aviso.get("tipo") == "match") else "gosto"
    mensagem = messaging.Message(
        token=token,
        data={
            "tipo": tipo,
            "remetenteUid": remetente,
            "destinatarioUid": destinatario,
            "nome": str(nome),
            "timestamp": str(timestamp),
        },
        android=messaging.AndroidConfig(priority="high"),
    )
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{destinatario}/fcmToken").delete()
        return 404, "token invalido removido"
    except Exception:
        return 502, "falha ao enviar push de gosto"
    _ultimo_push_gosto[chave] = int(timestamp)
    return 200, "push de gosto enviado"


def enviar_push_online(remetente, timestamp):
    """Devolve (status_http, corpo_json)."""
    if not _sa:
        return 503, {"ok": False, "enviados": 0,
                     "mensagem": "servidor sem FIREBASE_SERVICE_ACCOUNT_JSON"}
    nao_online = 409, {"ok": False, "enviados": 0,
                       "mensagem": "nao esta online"}
    perfil = db.reference(f"dados/{remetente}").get() or {}
    if not isinstance(perfil, dict) or perfil.get("online") is not True:
        return nao_online
    ultimo_acesso = perfil.get("ultimoAcesso")
    if isinstance(ultimo_acesso, bool):
        return nao_online
    try:
        ultimo_acesso = float(ultimo_acesso)
    except (TypeError, ValueError):
        return nao_online
    # ultimoAcesso pode vir em segundos ou milissegundos.
    ultimo_segundos = (ultimo_acesso / 1000
                       if ultimo_acesso > 10_000_000_000 else ultimo_acesso)
    if ultimo_segundos <= 0 or time.time() - ultimo_segundos >= 180:
        return nao_online
    nome = str(perfil.get("nome") or "MozPar")
    foto = str(perfil.get("avatar") or "")
    conversas = db.reference(f"conversas/{remetente}").get() or {}
    if not isinstance(conversas, dict):
        conversas = {}
    enviados = 0
    tentativas = 0
    for destinatario, conversa in conversas.items():
        if (destinatario == remetente
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", destinatario)):
            continue
        if not isinstance(conversa, dict) or conversa.get("removida") is True:
            continue
        reciproca = db.reference(
            f"conversas/{destinatario}/{remetente}").get()
        if (not isinstance(reciproca, dict)
                or reciproca.get("removida") is True):
            continue
        chave = (remetente, destinatario)
        if timestamp <= _ultimo_push_online.get(chave, 0):
            continue
        token = db.reference(f"dados/{destinatario}/fcmToken").get()
        if not isinstance(token, str) or not token.strip():
            continue
        mensagem = messaging.Message(
            token=token,
            data={
                "tipo": "online",
                "remetenteUid": remetente,
                "destinatarioUid": destinatario,
                "nome": nome,
                "foto": foto,
                "timestamp": str(timestamp),
            },
            android=messaging.AndroidConfig(priority="high"),
        )
        tentativas += 1
        try:
            messaging.send(mensagem)
        except messaging.UnregisteredError:
            db.reference(f"dados/{destinatario}/fcmToken").delete()
            continue
        except Exception:
            continue
        _ultimo_push_online[chave] = timestamp
        enviados += 1
    if tentativas > 0 and enviados == 0:
        return 502, {"ok": False, "enviados": 0}
    return 200, {"ok": True, "enviados": enviados}


def _verdade256(valor):
    return valor is True or str(valor).lower() == "true" or str(valor) == "1"


def enviar_push_publicacao256(autor, tipo, chave):
    """Story/Feed novo: avisa so conversas reciprocas do autor."""
    if not _sa:
        return 503, {"ok": False, "enviados": 0}
    no = "stories225" if tipo == "story" else "feed249"
    campo_tempo = "hora" if tipo == "story" else "tempo"
    pub = db.reference(f"dados/{autor}/{no}/{chave}").get()
    if not isinstance(pub, dict) or not pub:
        return 409, {"ok": False, "enviados": 0,
                     "mensagem": "publicacao nao encontrada"}
    texto = pub.get("texto")
    if not isinstance(texto, str) or not texto.strip():
        return 409, {"ok": False, "enviados": 0}
    try:
        ts = int(pub.get(campo_tempo) or 0)
    except (TypeError, ValueError):
        return 409, {"ok": False, "enviados": 0}
    agora_ms = int(time.time() * 1000)
    if ts <= 0 or ts > agora_ms + 300000 or agora_ms - ts > 6 * 3600000:
        return 409, {"ok": False, "enviados": 0,
                     "mensagem": "publicacao fora da janela"}
    if _verdade256(db.reference(f"dados/{autor}/ban").get()):
        return 409, {"ok": False, "enviados": 0,
                     "mensagem": "autor banido"}
    nome = str(db.reference(f"dados/{autor}/nome").get() or "MozPar")
    foto = str(db.reference(f"dados/{autor}/avatar").get() or "")
    conversas = db.reference(f"conversas/{autor}").get() or {}
    if not isinstance(conversas, dict):
        conversas = {}
    enviados = 0
    tentativas = 0
    for destinatario, conversa in conversas.items():
        if (destinatario == autor
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", destinatario)):
            continue
        if not isinstance(conversa, dict) or conversa.get("removida") is True:
            continue
        reciproca = db.reference(
            f"conversas/{destinatario}/{autor}").get()
        if (not isinstance(reciproca, dict)
                or reciproca.get("removida") is True):
            continue
        chave_dup = (tipo, autor, chave, destinatario)
        if _ultimo_push_publicacao256.get(chave_dup):
            continue
        if (_verdade256(db.reference(
                f"bloqueios/{destinatario}/{autor}").get())
                or _verdade256(db.reference(
                    f"bloqueios/{autor}/{destinatario}").get())):
            continue
        if _verdade256(db.reference(f"dados/{destinatario}/ban").get()):
            continue
        cfg = db.reference(
            f"dados/{destinatario}/configuracoes/"
            "notificacoesMensagens").get()
        if cfg is False or str(cfg).lower() == "false":
            continue
        token = db.reference(f"dados/{destinatario}/fcmToken").get()
        if not isinstance(token, str) or not token.strip():
            continue
        mensagem = messaging.Message(
            token=token,
            data={
                "tipo": tipo,
                "remetenteUid": autor,
                "destinatarioUid": destinatario,
                "nome": nome,
                "foto": foto,
                "texto": texto.strip()[:200],
                "chave": chave,
                "timestamp": str(ts),
            },
            android=messaging.AndroidConfig(
                priority="high", ttl=timedelta(hours=6)),
        )
        tentativas += 1
        try:
            messaging.send(mensagem)
        except messaging.UnregisteredError:
            db.reference(f"dados/{destinatario}/fcmToken").delete()
            continue
        except Exception:
            continue
        _ultimo_push_publicacao256[chave_dup] = True
        enviados += 1
    if tentativas > 0 and enviados == 0:
        return 502, {"ok": False, "enviados": 0}
    return 200, {"ok": True, "enviados": enviados}


def enviar_push_feed_interacao257(remetente, destinatario, chave,
                                  tipo, chave_comentario):
    """Gosto/comentario no Feed: avisa so o dono da publicacao."""
    if not _sa:
        return 503, {"ok": False, "enviados": 0}
    if remetente == destinatario:
        return 200, {"ok": True, "enviados": 0}
    pub = db.reference(
        f"dados/{destinatario}/feed249/{chave}").get()
    if not isinstance(pub, dict) or not pub:
        return 409, {"ok": False, "enviados": 0,
                     "mensagem": "publicacao nao encontrada"}
    texto_pub = pub.get("texto")
    if not isinstance(texto_pub, str) or not texto_pub.strip():
        return 409, {"ok": False, "enviados": 0}
    agora_ms = int(time.time() * 1000)
    if tipo == "gosto":
        valor = db.reference(
            f"avisos/feed249gosto_{destinatario}_{chave}"
            f"/vistos/{remetente}").get()
        if isinstance(valor, bool) or not isinstance(
                valor, (int, float)):
            return 409, {"ok": False, "enviados": 0,
                         "mensagem": "gosto nao encontrado"}
        ts = int(valor)
        texto = texto_pub.strip()
        extra = str(ts)
        tipo_push = "feed_gosto"
    else:
        comentario = db.reference(
            f"avisos/feed249coment_{destinatario}_{chave}"
            f"/vistos/{remetente}/{chave_comentario}").get()
        if not isinstance(comentario, dict):
            return 409, {"ok": False, "enviados": 0,
                         "mensagem": "comentario nao encontrado"}
        texto = comentario.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            return 409, {"ok": False, "enviados": 0}
        tempo = comentario.get("tempo")
        if isinstance(tempo, bool) or not isinstance(
                tempo, (int, float)):
            return 409, {"ok": False, "enviados": 0}
        ts = int(tempo)
        texto = texto.strip()
        extra = chave_comentario
        tipo_push = "feed_comentario"
    if ts <= 0 or ts > agora_ms + 300000 \
            or agora_ms - ts > 6 * 3600000:
        return 409, {"ok": False, "enviados": 0,
                     "mensagem": "interacao fora da janela"}
    chave_dup = (tipo, remetente, destinatario, chave, extra)
    if _ultimo_push_feed257.get(chave_dup):
        return 200, {"ok": True, "enviados": 0,
                     "mensagem": "push ja enviado"}
    if (_verdade256(db.reference(f"dados/{remetente}/ban").get())
            or _verdade256(db.reference(
                f"dados/{destinatario}/ban").get())):
        return 200, {"ok": True, "enviados": 0}
    if (_verdade256(db.reference(
            f"bloqueios/{destinatario}/{remetente}").get())
            or _verdade256(db.reference(
                f"bloqueios/{remetente}/{destinatario}").get())):
        return 200, {"ok": True, "enviados": 0}
    cfg = db.reference(
        f"dados/{destinatario}/configuracoes/"
        "notificacoesMensagens").get()
    if cfg is False or str(cfg).lower() == "false":
        return 200, {"ok": True, "enviados": 0}
    token = db.reference(
        f"dados/{destinatario}/fcmToken").get()
    if not isinstance(token, str) or not token.strip():
        return 200, {"ok": True, "enviados": 0}
    nome = str(db.reference(f"dados/{remetente}/nome").get()
               or "MozPar")
    foto = str(db.reference(f"dados/{remetente}/avatar").get()
               or "")
    mensagem = messaging.Message(
        token=token,
        data={
            "tipo": tipo_push,
            "remetenteUid": remetente,
            "destinatarioUid": destinatario,
            "donoUid": destinatario,
            "nome": nome,
            "foto": foto,
            "texto": texto[:200],
            "chave": chave,
            "chaveComentario": chave_comentario or "",
            "timestamp": str(ts),
        },
        android=messaging.AndroidConfig(
            priority="high", ttl=timedelta(hours=6)),
    )
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{destinatario}/fcmToken").delete()
        return 200, {"ok": True, "enviados": 0}
    except Exception:
        return 502, {"ok": False, "enviados": 0}
    _ultimo_push_feed257[chave_dup] = True
    return 200, {"ok": True, "enviados": 1}


_pedidos = {}  # ip -> [timestamps dos pedidos recentes]
_UID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
# Chave segura de caminho Firebase: sem / . $ # [ ] nem controlos.
_CHAVE_AVISO = re.compile(r"^[^/.$#\[\]\x00-\x1f\x7f]{1,256}$")


_ultimo_push_admin = {}  # (tipo, id) -> True, para nao repetir o mesmo aviso


def enviar_push_admin(tipo, titulo, texto, evento_id):
    """Avisa o painel admin por FCM: denuncia nova, bug novo, conta nova.

    So envia se o evento existir mesmo na base de dados (denuncias/<id>,
    bugs/<id> ou dados/<id>), para ninguem inventar avisos. Tokens vem
    de painelTokens/<uid>, so de contas que estao em admins/.
    Devolve (status_http, mensagem)."""
    if not _sa:
        return 503, "servidor sem FIREBASE_SERVICE_ACCOUNT_JSON"
    no = {"denuncia": "denuncias", "bug": "bugs",
          "conta": "dados"}.get(tipo)
    if no is None:
        return 400, "tipo invalido"
    # Conta por email: o aviso sai antes do perfil ser gravado,
    # por isso espera um pouco ate dados/<uid> aparecer.
    tentativas = 16 if tipo == "conta" else 1
    for _ in range(tentativas):
        if db.reference(f"{no}/{evento_id}").get() is not None:
            break
        time.sleep(0.5)
    else:
        return 404, "evento nao existe"
    chave = (tipo, evento_id)
    if _ultimo_push_admin.get(chave):
        return 200, "aviso ja enviado para este evento"
    admins = db.reference("admins").get() or {}
    tokens = db.reference("painelTokens").get() or {}
    enviados = 0
    for uid, token in tokens.items():
        if admins.get(uid) is not True or not token:
            continue
        mensagem = messaging.Message(
            token=str(token),
            data={
                "tipo": tipo,
                "titulo": titulo[:80],
                "texto": texto[:200],
                "id": evento_id,
            },
            # Data-only: sem payload notification. A biblioteca
            # FCM antiga do Sketchware cria PendingIntent sem
            # FLAG_IMMUTABLE ao mostrar notification em
            # target 31+ e a app cai. Quem mostra e o servico
            # do painel, com titulo/texto vindos dos data.
            android=messaging.AndroidConfig(priority="high"),
        )
        try:
            messaging.send(mensagem)
            enviados += 1
        except messaging.UnregisteredError:
            db.reference(f"painelTokens/{uid}").delete()
        except Exception:
            pass
    _ultimo_push_admin[chave] = True
    if enviados == 0:
        return 200, "sem token de painel admin registado"
    return 200, f"aviso admin enviado ({enviados})"


_ultimo_push_premium = {}  # uid -> premiumDesde ja enviado


def _premium_ms(valor):
    try:
        t = float(valor)
    except (TypeError, ValueError):
        return 0
    if 0 < t < 100000000000:
        t *= 1000
    return int(t)


def enviar_push_premium(uid):
    """Parabens Premium: so se a ativacao existir mesmo na base.

    Confirma premium ativo, premiumDesde recente (7 dias) e
    premiumAte no futuro. Anti-duplicado por premiumDesde.
    Devolve (status_http, dict_json)."""
    if not _sa:
        return 503, {"ok": False, "mensagem": "servidor sem Firebase"}
    dados_user = db.reference(f"dados/{uid}").get() or {}
    if not isinstance(dados_user, dict):
        return 409, {"ok": False, "mensagem": "utilizador nao encontrado"}
    premium = dados_user.get("premium")
    if not (premium is True or str(premium).lower() in ("true", "1")):
        return 409, {"ok": False, "mensagem": "premium nao esta ativo"}
    desde = _premium_ms(dados_user.get("premiumDesde"))
    ate = _premium_ms(dados_user.get("premiumAte"))
    agora_ms = int(time.time() * 1000)
    if desde <= 0 or agora_ms - desde > 7 * 86400000 or desde - agora_ms > 86400000:
        return 409, {"ok": False, "mensagem": "ativacao premium nao e recente"}
    if ate > 0 and ate <= agora_ms:
        return 409, {"ok": False, "mensagem": "premium ja acabou"}
    if _ultimo_push_premium.get(uid, 0) >= desde:
        return 200, {"ok": True, "mensagem": "parabens ja enviado"}
    token = dados_user.get("fcmToken")
    if not token or not isinstance(token, str):
        return 200, {"ok": False, "mensagem": "utilizador sem token FCM"}
    plano = str(dados_user.get("premiumPlano") or "")
    titulo = "Parabéns! Já és Premium"
    texto = "Toca para ver os teus benefícios Premium."
    mensagem = messaging.Message(
        token=token,
        data={
            "tipo": "premium_parabens",
            "destinatarioUid": uid,
            "titulo": titulo,
            "texto": texto,
            "premiumDesde": str(desde),
            "premiumAte": str(ate),
            "premiumPlano": plano,
        },
        # Data-only alta prioridade (ver nota no push admin):
        # titulo/texto vao nos data e a app cria a
        # notificacao com logo e FLAG_IMMUTABLE.
        android=messaging.AndroidConfig(
            priority="high", ttl=timedelta(days=3)),
    )
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{uid}/fcmToken").delete()
        return 200, {"ok": False, "mensagem": "token FCM invalido"}
    except Exception:
        return 502, {"ok": False, "mensagem": "falha ao enviar FCM"}
    _ultimo_push_premium[uid] = desde
    return 200, {"ok": True, "mensagem": "parabens premium enviado"}


_ultimo_push_desbanido = {}  # uid -> timestamp ja enviado


def enviar_push_desbanido(uid, timestamp):
    """Conta desbanida: so se ban estiver mesmo false na base."""
    if not _sa:
        return 503, {"ok": False, "mensagem": "servidor sem Firebase"}
    dados_user = db.reference(f"dados/{uid}").get() or {}
    if not isinstance(dados_user, dict):
        return 409, {"ok": False, "mensagem": "utilizador nao encontrado"}
    ban = dados_user.get("ban")
    if not (ban is False or str(ban).lower() in ("false", "0", "none")):
        return 409, {"ok": False, "mensagem": "conta continua banida"}
    ts = _premium_ms(timestamp)
    agora_ms = int(time.time() * 1000)
    if ts <= 0 or agora_ms - ts > 7 * 86400000 or ts - agora_ms > 86400000:
        return 409, {"ok": False, "mensagem": "desbanimento nao e recente"}
    if _ultimo_push_desbanido.get(uid, 0) >= ts:
        return 200, {"ok": True, "mensagem": "aviso desbanido ja enviado"}
    token = dados_user.get("fcmToken")
    if not token or not isinstance(token, str):
        return 200, {"ok": False, "mensagem": "utilizador sem token FCM"}
    titulo = "Conta desbanida"
    texto = "Já podes voltar ao MozPar."
    mensagem = messaging.Message(
        token=token,
        data={
            "tipo": "conta_desbanida",
            "destinatarioUid": uid,
            "titulo": titulo,
            "texto": texto,
            "timestamp": str(ts),
        },
        # Data-only alta prioridade (ver nota no push admin):
        # titulo/texto vao nos data e a app cria a
        # notificacao com logo e FLAG_IMMUTABLE.
        android=messaging.AndroidConfig(
            priority="high", ttl=timedelta(days=3)),
    )
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{uid}/fcmToken").delete()
        return 200, {"ok": False, "mensagem": "token FCM invalido"}
    except Exception:
        return 502, {"ok": False, "mensagem": "falha ao enviar FCM"}
    _ultimo_push_desbanido[uid] = ts
    return 200, {"ok": True, "mensagem": "aviso desbanido enviado"}


_ultimo_push_atualizacao = 0  # timestamp ja enviado a todos


def enviar_push_atualizacao():
    """Atualizacao enviada pelo painel: avisa todos por FCM.

    So envia se config/atualizacao existir mesmo na base,
    estiver ativa, com link https .apk, versaoMinima > 0 e
    timestamp recente (7 dias). Data-only alta prioridade
    (titulo/texto nos data; a app cria a notificacao com
    logo e FLAG_IMMUTABLE). Anti-duplicado por timestamp.
    Tokens vem de dados/<uid>/fcmToken; salta banidos e a
    conta oficial. Devolve (status_http, dict_json)."""
    global _ultimo_push_atualizacao
    if not _sa:
        return 503, {"ok": False, "mensagem": "servidor sem Firebase"}
    cfg = db.reference("config/atualizacao").get() or {}
    if not isinstance(cfg, dict):
        return 409, {"ok": False, "mensagem": "sem atualizacao"}
    ativa = cfg.get("ativa")
    if not (ativa is True or str(ativa).lower() in ("true", "1")):
        return 409, {"ok": False, "mensagem": "atualizacao nao esta ativa"}
    link = str(cfg.get("link") or "")
    if not link.lower().startswith("https://") or ".apk" not in link.lower():
        return 409, {"ok": False, "mensagem": "link de atualizacao invalido"}
    try:
        minima = int(float(cfg.get("versaoMinima") or 0))
    except (TypeError, ValueError):
        minima = 0
    if minima <= 0:
        return 409, {"ok": False, "mensagem": "versaoMinima invalida"}
    ts = _premium_ms(cfg.get("timestamp"))
    agora_ms = int(time.time() * 1000)
    if ts <= 0 or agora_ms - ts > 7 * 86400000 or ts - agora_ms > 86400000:
        return 409, {"ok": False, "mensagem": "atualizacao nao e recente"}
    if _ultimo_push_atualizacao >= ts:
        return 200, {"ok": True, "mensagem": "aviso atualizacao ja enviado"}
    titulo = str(cfg.get("titulo") or "Nova atualização do MozPar")[:80]
    dados_push = {
        "tipo": "atualizacao",
        "titulo": titulo,
        "texto": "Toca para atualizar o MozPar.",
        "novidades": str(cfg.get("novidades") or "")[:500],
        "link": link[:500],
        "versaoNome": str(cfg.get("versaoNome") or "")[:30],
        "versaoMinima": str(minima),
        "obrigatoria": "true" if (cfg.get("obrigatoria") is True
            or str(cfg.get("obrigatoria")).lower() in ("true", "1"))
            else "false",
        "hash": str(cfg.get("hash") or "")[:80],
        "timestamp": str(ts),
    }
    todos = db.reference("dados").get() or {}
    tokens = []
    if isinstance(todos, dict):
        for uid, perfil in todos.items():
            if uid == "mozpar_oficial" or not isinstance(perfil, dict):
                continue
            ban = perfil.get("ban")
            if ban is True or str(ban).lower() in ("true", "1"):
                continue
            token = perfil.get("fcmToken")
            if token and isinstance(token, str):
                tokens.append(token)
    enviados = 0
    for i in range(0, len(tokens), 500):
        lote = tokens[i:i + 500]
        mensagem = messaging.MulticastMessage(
            tokens=lote,
            data=dados_push,
            android=messaging.AndroidConfig(
                priority="high", ttl=timedelta(days=3)),
        )
        try:
            resposta = messaging.send_each_for_multicast(mensagem)
            enviados += resposta.success_count
        except Exception:
            pass
    _ultimo_push_atualizacao = ts
    return 200, {"ok": True,
                 "mensagem": f"aviso atualizacao enviado ({enviados})"}


def _dentro_do_limite(ip):
    agora = time.time()
    recentes = [t for t in _pedidos.get(ip, []) if agora - t < 60]
    recentes.append(agora)
    _pedidos[ip] = recentes
    return len(recentes) <= 30


# POST /assinar-foto: assina o upload Cloudinary da foto de perfil.
# Segredos so nas variaveis de ambiente do Render (nunca no codigo/app).
# NOTA: a rota confia no uid enviado; passo seguinte e a app enviar token
# Firebase Auth e o servidor confirmar o uid antes de assinar.
def assinar_foto(dados):
    uid_bruto = dados.get("uid") if isinstance(dados, dict) else None
    uid = uid_bruto.strip() if isinstance(uid_bruto, str) else ""
    if not uid or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", uid):
        return 400, {"erro": "uid invalido"}
    cloud_name = os.environ.get("CLOUDINARY_CLOUD_NAME", "dcktju9fi").strip()
    api_key = os.environ.get("CLOUDINARY_API_KEY", "").strip()
    api_secret = os.environ.get("CLOUDINARY_API_SECRET", "").strip()
    if not api_key or not api_secret:
        return 500, {"erro": "Cloudinary nao configurado no servidor"}
    timestamp = int(time.time())
    public_id = "mozpar/perfil/" + uid
    parametros = {
        "invalidate": "true",
        "overwrite": "true",
        "public_id": public_id,
        "timestamp": str(timestamp),
        "upload_preset": "mozpar_perfil",
    }
    texto = "&".join(
        "{}={}".format(chave, parametros[chave])
        for chave in sorted(parametros)
    )
    signature = hashlib.sha1((texto + api_secret).encode("utf-8")).hexdigest()
    return 200, {
        "cloud_name": cloud_name,
        "api_key": api_key,
        "timestamp": timestamp,
        "signature": signature,
        "public_id": public_id,
        "upload_preset": "mozpar_perfil",
        "overwrite": True,
        "invalidate": True,
    }


# POST /assinar-audio: assina o upload Cloudinary do audio (preset mozpar_audio).
# Mesmo padrao de /assinar-foto; segredos so nas variaveis de ambiente do Render.
def assinar_audio(dados):
    uid_bruto = dados.get("uid") if isinstance(dados, dict) else None
    uid = uid_bruto.strip() if isinstance(uid_bruto, str) else ""
    if not uid or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", uid):
        return 400, {"erro": "uid invalido"}
    cloud_name = os.environ.get("CLOUDINARY_CLOUD_NAME", "dcktju9fi").strip()
    api_key = os.environ.get("CLOUDINARY_API_KEY", "").strip()
    api_secret = os.environ.get("CLOUDINARY_API_SECRET", "").strip()
    if not api_key or not api_secret:
        return 500, {"erro": "Cloudinary nao configurado no servidor"}
    timestamp = int(time.time())
    public_id = "mozpar/audio/" + uid + "/" + str(timestamp)
    parametros = {
        "invalidate": "true",
        "overwrite": "false",
        "public_id": public_id,
        "timestamp": str(timestamp),
        "upload_preset": "mozpar_audio",
    }
    texto = "&".join(
        "{}={}".format(chave, parametros[chave])
        for chave in sorted(parametros)
    )
    signature = hashlib.sha1((texto + api_secret).encode("utf-8")).hexdigest()
    return 200, {
        "cloud_name": cloud_name,
        "api_key": api_key,
        "timestamp": timestamp,
        "signature": signature,
        "public_id": public_id,
        "upload_preset": "mozpar_audio",
        "overwrite": False,
        "invalidate": True,
    }


def _resposta_local_chat(mensagem):
    texto = mensagem.lower()
    if ("mozpar" in texto and "assist" not in texto and "responder" not in texto) or "moll shop" in texto or "mollshop" in texto or "mall shop" in texto or "mtshop" in texto or "quem te criou" in texto or "quem criou" in texto or "teu dono" in texto or "aurex-2006" in texto or "aurex 2006" in texto:
        return "O MozPar é um aplicativo de namoro de Moçambique, feito para ajudar nas relações e conectar pessoas solteiras à procura de relacionamento sério, amizade e diversão. A Aurex IA é a assistente que vive dentro do MozPar. O Moll Shop (escreve-se exatamente 'Moll Shop', duas palavras) é outro aplicativo de compras e venda de Moçambique, feito para conectar vendedores e compradores; está posto de lado por agora e será retomado outro dia. A empresa Aurex-2006, cujo dono/criador é Aurélio Lázaro Miumbo, fez o MozPar, a Aurex IA e o Moll Shop, e só tem essas três coisas. Fui criada por Aurélio Lázaro Miumbo, dono da empresa Aurex-2006."
    if "quem es" in texto or "quem és" in texto or "teu nome" in texto:
        return "Sou a Aurex IA, a tua assistente. Estou aqui para conversar contigo e ajudar-te no que precisares."
    if texto.strip() in ("ola", "olá", "oi", "bom dia", "boa tarde", "boa noite"):
        return "Olá! Sou a Aurex IA. Como posso ajudar-te hoje?"
    if "obrigad" in texto:
        return "De nada! Estou aqui para ajudar."
    return ("Sim, consigo! Posso ser a tua assistência nas conversas e responder às pessoas por ti enquanto estás offline, ausente, ocupado ou mesmo online. Basta ativares nos três pontinhos no topo da tela Aurex IA dentro do MozPar, na opção «Ser minha assistência nas conversas». Ao desligares, paro de responder. Na primeira vez apresento-me e aviso a pessoa que sou a Aurex IA, a tua assistência, sem fingir ser tu; se ela quiser falar contigo ou se eu não souber responder alguma coisa, aviso-te, pauso e deixo-te continuar.") if any(p in texto for p in ("assistencia", "assistência", "responder as pessoas", "responder pessoas", "responder por mim", "enquanto estou offline", "enquanto estiver offline", "quando estou offline", "quando estiver ausente", "ser minha assistente")) else "Estou aqui contigo. Neste momento não consegui ligar-me à minha IA, mas tenta outra vez daqui a pouco."


def responder_chat(dados):
    mensagem = dados.get("mensagem")
    if not isinstance(mensagem, str) or not mensagem.strip():
        return 400, {"resposta": "Escreve uma mensagem para eu responder.", "modo": "local"}
    mensagem = mensagem.strip()[:4000]
    historico = dados.get("historico")
    if not isinstance(historico, list):
        historico = []
    sistema = (
        "És a Aurex IA, uma assistente amigável de Moçambique. "
        "Responde em português simples e claro, como se fala em Moçambique, "
        "de forma natural e prestável. Usa a memória de toda a conversa: "
        "o histórico pode trazer as últimas 50 mensagens; lembra-te do nome, "
        "das preferências, dos factos e do contexto que a pessoa disse antes "
        "e usa isso naturalmente quando for relevante, tratando a pessoa pelo "
        "nome se ela o tiver dito. "
        "Se perguntarem quem te criou, quem é o teu dono ou a quem pertences, "
        "responde que foste criada por Aurélio Lázaro Miumbo, dono da empresa Aurex-2006. " "Conhecimento fixo que deves saber e usar: o MozPar é um aplicativo de namoro de Moçambique, feito para ajudar nas relações e conectar pessoas solteiras à procura de relacionamento sério, amizade e diversão. A Aurex IA é a assistente que vive dentro do MozPar. O Moll Shop (escreve-se exatamente 'Moll Shop', duas palavras) é outro aplicativo de compras e venda de Moçambique, feito para conectar vendedores e compradores; está posto de lado por agora e será retomado outro dia. A empresa Aurex-2006, cujo dono/criador é Aurélio Lázaro Miumbo, fez o MozPar, a Aurex IA e o Moll Shop, e só tem essas três coisas. Quando perguntarem o que é o MozPar, o que é o Moll Shop, o que é a Aurex-2006 ou quem fez/criou qualquer um deles, explica este conhecimento com clareza, usando sempre a grafia 'Moll Shop'. "
        "Não inventes memórias nem digas que não "
        "tens memória da conversa. Se não souberes uma coisa, diz com honestidade. " "ASSISTÊNCIA NAS CONVERSAS (conhecimento fixo): se a pessoa perguntar se podes ser a assistência dela ou responder às pessoas por ela enquanto está offline, ausente, ocupada ou mesmo online, responde que SIM, consegues. Explica que basta ativar nos três pontinhos no topo da tela Aurex IA dentro do MozPar, na opção «Ser minha assistência nas conversas»; ao desligar essa opção, paras de responder. Na primeira vez apresentas-te e avisas a pessoa que és a Aurex IA, assistência do dono, de forma transparente e sem fingir ser o dono. Se a pessoa quiser falar com o dono ou se não souberes responder alguma coisa, avisas o dono, pausas e deixas ele continuar. Nunca digas que não consegues nem que só funciona offline."
    )
    mensagens = [{"role": "system", "content": sistema}]
    for item in historico[-50:]:
        if not isinstance(item, dict):
            continue
        texto = item.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            continue
        quem = str(item.get("quem") or "").strip().lower()
        papel = "assistant" if quem in ("ia", "aurex", "aurex ia", "assistente", "assistant", "bot") else "user"
        mensagens.append({"role": papel, "content": texto.strip()[:2000]})
    ultima = mensagens[-1] if len(mensagens) > 1 else None
    if not ultima or ultima["role"] != "user" or ultima["content"] != mensagem:
        mensagens.append({"role": "user", "content": mensagem})
    chave = os.environ.get("IA_API_KEY", "").strip()
    if not chave:
        return 200, {"resposta": _resposta_local_chat(mensagem), "modo": "local"}
    url = os.environ.get("IA_API_URL", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions").strip()
    modelo = os.environ.get("IA_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    corpo = json.dumps({"model": modelo, "messages": mensagens, "temperature": 0.7}).encode("utf-8")
    pedido = urllib.request.Request(url, data=corpo, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + chave})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta_http:
            resultado = json.loads(resposta_http.read().decode("utf-8"))
        resposta = resultado["choices"][0]["message"]["content"].strip()
        if resposta:
            return 200, {"resposta": resposta, "modo": "ia"}
    except Exception:
        pass
    return 200, {"resposta": _resposta_local_chat(mensagem), "modo": "local"}



# ===== v262 GRUPOS + FOTO + AUDIOS 1 SEMANA =====
# Publicado com aprovacao do Aurelio em 2027-01-01.
# Push grupo data-only; apagar Cloudinary so depois de
# confirmar grupo apagado/criador ou audio expirado/dono.
_ultimo_push_grupo262 = {}
SEMANA_MS = 7 * 24 * 60 * 60 * 1000


def _cloudinary_apagar262(public_id, tipo_recurso):
    cloud = os.environ.get(
        "CLOUDINARY_CLOUD_NAME", "dcktju9fi").strip()
    api_key = os.environ.get("CLOUDINARY_API_KEY", "").strip()
    api_secret = os.environ.get(
        "CLOUDINARY_API_SECRET", "").strip()
    if not api_key or not api_secret:
        return False, "cloudinary_nao_configurado"
    ts = int(time.time())
    parametros = {"invalidate": "true",
                  "public_id": public_id,
                  "timestamp": str(ts)}
    texto = "&".join("{}={}".format(k, parametros[k])
                     for k in sorted(parametros))
    assinatura = hashlib.sha1(
        (texto + api_secret).encode("utf-8")).hexdigest()
    corpo = urllib.parse.urlencode({
        "public_id": public_id, "invalidate": "true",
        "api_key": api_key, "timestamp": ts,
        "signature": assinatura}).encode("utf-8")
    url = ("https://api.cloudinary.com/v1_1/" + cloud + "/"
           + tipo_recurso + "/destroy")
    pedido = urllib.request.Request(url, data=corpo,
                                    method="POST")
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            resposta = json.loads(
                r.read().decode("utf-8") or "{}")
    except Exception:
        return False, "cloudinary_falhou"
    resultado = str(resposta.get("result") or "")
    return resultado in ("ok", "not found"), resultado


def enviar_push_grupo262(remetente, autoridade, gid, timestamp):
    if not _sa:
        return 503, {"ok": False, "mensagem": "sem firebase"}
    grupo = db.reference(
        f"dados/{autoridade}/grupos262/{gid}").get()
    if not isinstance(grupo, dict) or grupo.get("apagado"):
        return 404, {"ok": False, "mensagem": "grupo nao existe"}
    membros = grupo.get("membros") or {}
    if not isinstance(membros, dict) or remetente not in membros:
        return 403, {"ok": False, "mensagem": "nao e membro"}
    if _verdade256(db.reference(
            f"dados/{remetente}/ban").get()):
        return 403, {"ok": False, "mensagem": "banido"}
    # Mensagem real ou convite de admin/criador recente.
    texto = None
    mensagens = db.reference(
        f"dados/{remetente}/grupos262mensagens/{gid}").get() or {}
    if isinstance(mensagens, dict):
        for msg in mensagens.values():
            try:
                criado = int(msg.get("criadoEm") or 0) if isinstance(msg, dict) else 0
            except (TypeError, ValueError):
                criado = 0
            if criado == int(timestamp):
                texto = str(msg.get("texto") or
                            "Mensagem nova no grupo")
                break
    if texto is None:
        papel = (membros.get(remetente) or {}).get("papel")
        agora_ms = int(time.time() * 1000)
        if papel not in ("criador", "admin") or abs(
                agora_ms - int(timestamp)) > 10 * 60 * 1000:
            return 404, {"ok": False,
                         "mensagem": "mensagem nao confirmada"}
        texto = "Foste adicionado a este grupo"
    nome_grupo = str(grupo.get("nome") or "Grupo MozPar")
    nome_rem = str(db.reference(
        f"dados/{remetente}/nome").get() or "Alguem")
    enviados = 0
    for destinatario in list(membros.keys())[:200]:
        if destinatario == remetente:
            continue
        chave_dup = (gid, destinatario, int(timestamp))
        if chave_dup in _ultimo_push_grupo262:
            continue
        if _verdade256(db.reference(
                f"dados/{destinatario}/ban").get()):
            continue
        cfg = db.reference(
            f"dados/{destinatario}/configuracoes/"
            "notificacoesMensagens").get()
        if cfg is False or str(cfg).lower() == "false":
            continue
        token = db.reference(
            f"dados/{destinatario}/fcmToken").get()
        if not isinstance(token, str) or not token.strip():
            continue
        mensagem = messaging.Message(
            token=token.strip(),
            data={
                "tipo": "grupo",
                "remetenteUid": remetente,
                "destinatarioUid": destinatario,
                "grupoId": gid,
                "autoridadeUid": autoridade,
                "nome": nome_grupo,
                # v269: campos claros para a app montar
                # UMA so notificacao por grupo:
                # titulo "Nova mensagem no grupo <nomeGrupo>",
                # texto "<remetenteNome>: <mensagem>".
                # nome/texto ficam por compatibilidade.
                "nomeGrupo": nome_grupo,
                "remetenteNome": nome_rem,
                "texto": (nome_rem + ": " + texto)[:200],
                "timestamp": str(int(timestamp)),
            },
            android=messaging.AndroidConfig(
                priority="high", ttl=timedelta(hours=6)),
        )
        try:
            messaging.send(mensagem)
        except messaging.UnregisteredError:
            db.reference(
                f"dados/{destinatario}/fcmToken").delete()
            continue
        except Exception:
            continue
        _ultimo_push_grupo262[chave_dup] = True
        enviados += 1
    return 200, {"ok": True, "enviados": enviados}


def apagar_foto_grupo262(dados):
    uid = str(dados.get("uid") or "")
    autoridade = str(dados.get("autoridadeUid") or "")
    gid = str(dados.get("grupoId") or "")
    public_id = str(dados.get("publicId") or "")
    if not (_UID.fullmatch(uid) and _UID.fullmatch(autoridade)
            and _UID.fullmatch(gid)):
        return 400, {"ok": False, "mensagem": "pedido invalido"}
    esperado = "mozpar/perfil/grupo262_" + gid
    if public_id != esperado:
        return 400, {"ok": False, "mensagem": "publicId errado"}
    grupo = db.reference(
        f"dados/{autoridade}/grupos262/{gid}").get()
    if not isinstance(grupo, dict):
        return 404, {"ok": False, "mensagem": "grupo nao existe"}
    if str(grupo.get("criador") or "") != uid:
        return 403, {"ok": False, "mensagem": "so criador"}
    if not grupo.get("apagado"):
        return 409, {"ok": False,
                     "mensagem": "grupo ainda nao apagado"}
    ok, resultado = _cloudinary_apagar262(public_id, "image")
    if ok:
        db.reference(
            f"dados/{uid}/grupos262fotoapagar/{gid}").delete()
    return (200 if ok else 502), {"ok": ok,
                                  "resultado": resultado}


def apagar_audio_expirado262(dados):
    uid = str(dados.get("uid") or "")
    public_id = str(dados.get("publicId") or "")
    try:
        expira = int(dados.get("expiraEm") or 0)
    except (TypeError, ValueError):
        return 400, {"ok": False, "mensagem": "expiraEm invalido"}
    agora_ms = int(time.time() * 1000)
    if expira <= 0 or agora_ms < expira:
        return 409, {"ok": False,
                     "mensagem": "audio ainda nao expirou"}
    if not _UID.fullmatch(uid) or not public_id.startswith("mozpar/audio/" + uid + "/"):
        return 400, {"ok": False, "mensagem": "publicId errado"}
    # Confirmar pendente do dono com mesma expiracao.
    pendentes = db.reference(
        f"dados/{uid}/audios262pendentes").get() or {}
    confirmado = False
    if isinstance(pendentes, dict):
        for pend in pendentes.values():
            if isinstance(pend, dict) and str(
                    pend.get("audioPublicId") or "") == public_id \
                    and str(pend.get("audioExpiraEm") or "") == str(expira):
                confirmado = True
                break
    if not confirmado:
        return 404, {"ok": False,
                     "mensagem": "pendente nao confirmado"}
    ok, resultado = _cloudinary_apagar262(public_id, "video")
    return (200 if ok else 502), {"ok": ok,
                                  "resultado": resultado}


def limpar_audios_expirados262(limite=200):
    """Varre pendentes expirados e apaga.
    Nunca apaga antes de audioExpiraEm (7 dias)."""
    if not _sa:
        return {"ok": False, "apagados": 0}
    agora_ms = int(time.time() * 1000)
    apagados = 0
    todos = db.reference("dados").get() or {}
    if not isinstance(todos, dict):
        return {"ok": True, "apagados": 0}
    for uid, perfil in list(todos.items()):
        if apagados >= limite or not isinstance(perfil, dict):
            continue
        pendentes = perfil.get("audios262pendentes") or {}
        if not isinstance(pendentes, dict):
            continue
        for chave, pend in list(pendentes.items()):
            if apagados >= limite or not isinstance(pend, dict):
                continue
            try:
                expira = int(pend.get("audioExpiraEm") or 0)
            except (TypeError, ValueError):
                continue
            public_id = str(pend.get("audioPublicId") or "")
            if expira <= 0 or agora_ms < expira:
                continue
            if not public_id.startswith(
                    "mozpar/audio/" + uid + "/"):
                continue
            ok, _r = _cloudinary_apagar262(public_id, "video")
            if not ok:
                continue
            # Marcar mensagem: grupo ou privado.
            gid = str(pend.get("grupoId") or "")
            mid = str(pend.get("mensagemId") or "")
            chat_id = str(pend.get("chatId") or "")
            try:
                if gid and mid:
                    db.reference(
                        f"dados/{uid}/grupos262mensagens/"
                        f"{gid}/{mid}").update({
                            "audioApagado": True,
                            "audioUrl": ""})
                elif chat_id and mid:
                    db.reference(
                        f"chats/{chat_id}/mensagens/{mid}"
                    ).update({"audioApagado": True,
                              "audioUrl": ""})
                db.reference(
                    f"dados/{uid}/audios262pendentes/{chave}"
                ).delete()
            except Exception:
                pass
            apagados += 1
    return {"ok": True, "apagados": apagados}


class Handler(BaseHTTPRequestHandler):
    def _responder(self, status, texto):
        corpo = json.dumps({"ok": status < 300, "mensagem": texto}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _responder_json(self, status, dados):
        corpo = json.dumps(dados).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        caminho_google = self.path.split("?", 1)[0].rstrip("/") or "/"
        if caminho_google in ("/google/entrar", "/google/callback"):
            from servidor_google import tratar_google
            tratar_google(self, caminho_google)
            return
        if (self.path.split("?", 1)[0].rstrip("/") or "/") == "/turn":
            app_metered = os.environ.get("METERED_APP", "").strip()
            chave_metered = os.environ.get("METERED_API_KEY", "").strip()
            if not app_metered or not chave_metered:
                self._responder_json(503, {"ok": False, "mensagem": "TURN nao configurado", "iceServers": []})
                return
            try:
                url_turn = "https://" + app_metered + ".metered.live/api/v1/turn/credentials?apiKey=" + chave_metered
                with urllib.request.urlopen(url_turn, timeout=10) as resposta_turn:
                    dados_turn = json.loads(resposta_turn.read().decode("utf-8"))
                servidores = dados_turn if isinstance(dados_turn, list) else dados_turn.get("iceServers", [])
                self._responder_json(200, {"ok": True, "iceServers": servidores})
            except Exception:
                self._responder_json(502, {"ok": False, "mensagem": "falha ao obter TURN", "iceServers": []})
        elif (self.path.split("?", 1)[0].rstrip("/") or "/") in ("/", "/health"):
            self._responder(200, "ok")
        else:
            self._responder(404, "nao encontrado")

    def do_HEAD(self):
        if (self.path.split("?", 1)[0].rstrip("/") or "/") in ("/", "/health"):
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

    def do_POST(self):
        self.path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if self.path not in ("/chat", "/notificar", "/notificar-chamada",
                             "/notificar-reacao", "/assinar-foto", "/assinar-audio", "/notificar-global", "/notificar-resposta-global", "/notificar-gosto", "/notificar-online", "/notificar-publicacao", "/notificar-feed-interacao", "/notificar-admin", "/notificar-premium", "/notificar-desbanido", "/notificar-atualizacao", "/pesquisar", "/responder-offline", "/notificar-grupo", "/apagar-foto-grupo", "/apagar-audio-expirado"):
            return self._responder(404, "nao encontrado")
        if not _dentro_do_limite(self.client_address[0]):
            return self._responder(429, "demasiados pedidos, tenta depois")
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
            if tamanho > (65536 if self.path in ("/chat", "/pesquisar", "/responder-offline") else 4096):
                return self._responder(400, "pedido demasiado grande")
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
            if not isinstance(dados, dict):
                return self._responder(400, "pedido invalido")
            if self.path in ("/chat", "/pesquisar", "/responder-offline"):
                status, corpo = responder_offline(dados) if self.path == "/responder-offline" else responder_pesquisa(dados) if self.path == "/pesquisar" else responder_chat(dados)
                return self._responder_json(status, corpo)
            if self.path in ("/notificar-grupo",
                             "/apagar-foto-grupo",
                             "/apagar-audio-expirado"):
                try:
                    if self.path == "/notificar-grupo":
                        remetente = str(dados.get("remetenteUid") or "")
                        autoridade = str(dados.get("autoridadeUid") or "")
                        gid = str(dados.get("grupoId") or "")
                        ts = dados.get("timestamp")
                        if (not _UID.fullmatch(remetente)
                                or not _UID.fullmatch(autoridade)
                                or not _UID.fullmatch(gid)
                                or isinstance(ts, bool)
                                or not isinstance(ts, int)):
                            return self._responder_json(
                                400, {"ok": False})
                        status, corpo = enviar_push_grupo262(
                            remetente, autoridade, gid, ts)
                    elif self.path == "/apagar-foto-grupo":
                        status, corpo = apagar_foto_grupo262(dados)
                    else:
                        status, corpo = apagar_audio_expirado262(dados)
                except Exception:
                    return self._responder_json(
                        500, {"ok": False, "mensagem": "erro interno"})
                return self._responder_json(status, corpo)
            if self.path == "/assinar-foto":
                status, corpo = assinar_foto(dados)
                return self._responder_json(status, corpo)
            if self.path == "/assinar-audio":
                status, corpo = assinar_audio(dados)
                return self._responder_json(status, corpo)
            if self.path == "/notificar-global":
                if not _UID.match(str(dados.get("remetenteUid", ""))):
                    return self._responder(400, "uid invalido")
                chave_mensagem = dados.get("chaveMensagem")
                if not isinstance(chave_mensagem, str) or not _UID.match(chave_mensagem):
                    return self._responder(400, "chaveMensagem invalida")
                timestamp = dados.get("timestamp")
                if isinstance(timestamp, bool) or not isinstance(timestamp, int) or 1 > timestamp:
                    return self._responder(400, "timestamp invalido")
                try:
                    status, mensagem = enviar_push_global(
                        str(dados["remetenteUid"]), chave_mensagem, timestamp)
                except Exception:
                    return self._responder(500, "erro interno")
                return self._responder(status, mensagem)
            if self.path == "/notificar-publicacao":
                autor = dados.get("autorUid")
                tipo = dados.get("tipo")
                chave = dados.get("chave")
                if (not isinstance(autor, str)
                        or not _UID.fullmatch(autor)
                        or tipo not in ("story", "feed")
                        or not isinstance(chave, str)
                        or not _UID.fullmatch(chave)):
                    return self._responder_json(
                        400, {"ok": False, "mensagem": "pedido invalido"})
                try:
                    status, corpo = enviar_push_publicacao256(
                        autor, tipo, chave)
                except Exception:
                    return self._responder_json(
                        500, {"ok": False, "mensagem": "erro interno"})
                return self._responder_json(status, corpo)
            if self.path == "/notificar-feed-interacao":
                remetente = dados.get("remetenteUid")
                destinatario = dados.get("destinatarioUid")
                chave = dados.get("chave")
                tipo = dados.get("tipo")
                chave_comentario = dados.get("chaveComentario") or ""
                if (not isinstance(remetente, str)
                        or not _UID.fullmatch(remetente)
                        or not isinstance(destinatario, str)
                        or not _UID.fullmatch(destinatario)
                        or not isinstance(chave, str)
                        or not _UID.fullmatch(chave)
                        or tipo not in ("gosto", "comentario")
                        or not isinstance(chave_comentario, str)
                        or (tipo == "comentario"
                            and not _UID.fullmatch(chave_comentario))
                        or (chave_comentario
                            and not _UID.fullmatch(chave_comentario))):
                    return self._responder_json(
                        400, {"ok": False, "mensagem": "pedido invalido"})
                try:
                    status, corpo = enviar_push_feed_interacao257(
                        remetente, destinatario, chave, tipo,
                        chave_comentario)
                except Exception:
                    return self._responder_json(
                        500, {"ok": False, "mensagem": "erro interno"})
                return self._responder_json(status, corpo)
            if self.path == "/notificar-online":
                remetente = dados.get("remetenteUid")
                if (not isinstance(remetente, str)
                        or not _UID.fullmatch(remetente)):
                    return self._responder(400, "uid invalido")
                timestamp = dados.get("timestamp")
                if (isinstance(timestamp, bool)
                        or not isinstance(timestamp, int)
                        or timestamp <= 0):
                    return self._responder(400, "timestamp invalido")
                try:
                    status, corpo = enviar_push_online(remetente, timestamp)
                except Exception:
                    return self._responder(500, "erro interno")
                return self._responder_json(status, corpo)
            if self.path == "/notificar-desbanido":
                uid = dados.get("uid") or dados.get("destinatarioUid")
                if not isinstance(uid, str) or not _UID.fullmatch(uid):
                    return self._responder_json(
                        400, {"ok": False, "mensagem": "uid invalido"})
                timestamp = dados.get("timestamp")
                if isinstance(timestamp, bool) or not isinstance(
                        timestamp, (int, float)) or timestamp <= 0:
                    return self._responder_json(
                        400, {"ok": False, "mensagem": "timestamp invalido"})
                try:
                    status, corpo = enviar_push_desbanido(uid, timestamp)
                except Exception:
                    return self._responder_json(
                        500, {"ok": False, "mensagem": "erro interno"})
                return self._responder_json(status, corpo)
            if self.path == "/notificar-premium":
                uid = dados.get("uid") or dados.get("destinatarioUid")
                if not isinstance(uid, str) or not _UID.fullmatch(uid):
                    return self._responder_json(
                        400, {"ok": False, "mensagem": "uid invalido"})
                try:
                    status, corpo = enviar_push_premium(uid)
                except Exception:
                    return self._responder_json(
                        500, {"ok": False, "mensagem": "erro interno"})
                return self._responder_json(status, corpo)
            if self.path == "/notificar-atualizacao":
                try:
                    status, corpo = enviar_push_atualizacao()
                except Exception:
                    return self._responder_json(
                        500, {"ok": False, "mensagem": "erro interno"})
                return self._responder_json(status, corpo)
            if self.path == "/notificar-admin":
                tipo = dados.get("tipo")
                if tipo not in ("denuncia", "bug", "conta"):
                    return self._responder(400, "tipo invalido")
                evento_id = dados.get("id")
                if (not isinstance(evento_id, str)
                        or not _UID.fullmatch(evento_id)):
                    return self._responder(400, "id invalido")
                titulo = dados.get("titulo", "")
                texto = dados.get("texto", "")
                if not isinstance(titulo, str) or not isinstance(texto, str):
                    return self._responder(400, "titulo/texto invalidos")
                try:
                    status, mensagem = enviar_push_admin(
                        tipo, titulo.strip() or "Aviso MozPar",
                        texto.strip(), evento_id)
                except Exception:
                    return self._responder(500, "erro interno")
                return self._responder(status, mensagem)
            if not (_UID.match(str(dados.get("remetenteUid", "")))
                    and _UID.match(str(dados.get("destinatarioUid", "")))):
                return self._responder(400, "uid invalido")
            if self.path == "/notificar-resposta-global":
                if dados["remetenteUid"] == dados["destinatarioUid"]:
                    return self._responder(400, "remetente igual ao destinatario")
                chave_aviso = dados.get("chaveAviso")
                if not isinstance(chave_aviso, str) or not re.fullmatch(
                        r"[A-Za-z0-9_-]{1,200}", chave_aviso):
                    return self._responder(400, "chaveAviso invalida")
                timestamp = dados.get("timestamp")
                if isinstance(timestamp, bool) or not isinstance(timestamp, int) or 1 > timestamp:
                    return self._responder(400, "timestamp invalido")
                try:
                    status, mensagem = enviar_push_resposta_global(
                        str(dados["remetenteUid"]), str(dados["destinatarioUid"]),
                        chave_aviso, timestamp)
                except Exception:
                    return self._responder(500, "erro interno")
                return self._responder(status, mensagem)
            if self.path == "/notificar-gosto":
                if dados["remetenteUid"] == dados["destinatarioUid"]:
                    return self._responder(400, "remetente igual ao destinatario")
                timestamp = dados.get("timestamp")
                if isinstance(timestamp, bool) or not isinstance(timestamp, int) or 1 > timestamp:
                    return self._responder(400, "timestamp invalido")
                try:
                    status, mensagem = enviar_push_gosto(
                        str(dados["remetenteUid"]), str(dados["destinatarioUid"]),
                        timestamp, bool(dados.get("match")))
                except Exception:
                    return self._responder(500, "erro interno")
                return self._responder(status, mensagem)
            if self.path == "/notificar-reacao":
                if dados["remetenteUid"] == dados["destinatarioUid"]:
                    return self._responder(
                        400, "remetente igual ao destinatario")
                emoji = dados.get("emoji")
                if not isinstance(emoji, str) or not emoji.strip():
                    return self._responder(400, "emoji invalido")
                origem = dados.get("origem")
                if origem not in ("privado", "global"):
                    return self._responder(400, "origem invalida")
                texto = dados.get("texto", "")
                if not isinstance(texto, str):
                    return self._responder(400, "texto invalido")
                chave_aviso = dados.get("chaveAviso")
                if (not isinstance(chave_aviso, str)
                        or not _CHAVE_AVISO.match(chave_aviso)):
                    return self._responder(400, "chaveAviso invalida")
                timestamp_bruto = dados.get("timestamp")
                if isinstance(timestamp_bruto, bool):
                    return self._responder(400, "timestamp invalido")
                try:
                    timestamp = int(timestamp_bruto)
                except (TypeError, ValueError):
                    return self._responder(400, "timestamp invalido")
                if timestamp <= 0:
                    return self._responder(400, "timestamp invalido")
                try:
                    status, mensagem = enviar_push_reacao(
                        str(dados["remetenteUid"]),
                        str(dados["destinatarioUid"]),
                        emoji,
                        origem,
                        texto,
                        chave_aviso,
                        timestamp,
                    )
                except Exception:  # sem expor detalhes/segredos
                    return self._responder(500, "erro interno")
                return self._responder(status, mensagem)
            if self.path == "/notificar-chamada":
                chat_id = dados.get("chatID")
                if (not isinstance(chat_id, str) or not chat_id.strip()
                        or len(chat_id) > 256):
                    return self._responder(400, "chatID invalido")
                status, texto = enviar_push_chamada(
                    str(dados["remetenteUid"]),
                    str(dados["destinatarioUid"]),
                    chat_id,
                    int(dados["timestamp"]),
                )
                return self._responder(status, texto)
            status, texto = enviar_push(
                str(dados["remetenteUid"]),
                str(dados["destinatarioUid"]),
                dados.get("texto"),
                int(dados["timestamp"]),
            )
        except Exception as erro:  # corpo invalido ou erro interno
            print(f"erro em {self.path}: {type(erro).__name__}", flush=True)
            if self.path in ("/assinar-audio", "/assinar-foto", "/pesquisar"):
                return self._responder_json(500, {"resposta": "Nao consegui pesquisar agora. Tenta outra vez.", "fontes": []} if self.path == "/pesquisar" else {"erro": "falha ao assinar"})
            return self._responder(400, "pedido invalido")
        self._responder(status, texto)

    def log_message(self, *args):
        print(args[0] % args[1:] if len(args) > 1 else args[0], flush=True)


if False:  # arranque real no fim do ficheiro, apos a rota /pesquisar
    porta = int(os.environ.get("PORT", "10000"))
    ThreadingHTTPServer(("0.0.0.0", porta), Handler).serve_forever()


# ---------------------------------------------------------------------------
# POST /pesquisar {pedido} -> {resposta, fontes, modo}
# Aurex IA a pesquisar na internet:
# 1) Tenta Gemini com grounding (Google Search) na mesma chave IA_API_KEY
#    do /chat; as fontes vem do groundingMetadata da resposta.
# 2) Se o grounding nao estiver disponivel na chave gratis (erro, quota ou
#    resposta sem fontes), faz busca web simples sem chave
#    (DuckDuckGo/Bing/Google News RSS/Wikipedia) e resume com o Gemini.
# 3) Sem Gemini, devolve resumo extrativo dos resultados encontrados.
# Sem segredos no codigo: a chave vive so na variavel IA_API_KEY do Render.
# Este bloco fica apos a classe Handler e o arranque real do servidor esta
# no fim do bloco, por isso as funcoes existem antes de comecar a servir e
# as rotas MozPar e /chat ficam intactas.
import base64
import html as _html
import urllib.parse
from datetime import datetime, timezone


def _data_mocambique():
    return (datetime.now(timezone.utc) + timedelta(hours=2)).strftime("%d/%m/%Y")


def _texto_limpo(fragmento):
    texto = re.sub(r"<[^>]+>", " ", fragmento or "")
    return " ".join(_html.unescape(texto).split())


def _pedir_url(url, timeout=7):
    pedido_http = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; AurexIA/1.0)",
        "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.5"})
    with urllib.request.urlopen(pedido_http, timeout=timeout) as resposta_http:
        return resposta_http.read(600000).decode("utf-8", "replace")


def _gemini_grounding(pedido, chave, modelo):
    # Devolve (resposta, fontes); (None, []) se o grounding falhar.
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           + urllib.parse.quote(modelo, safe="") + ":generateContent")
    prompt = (
        "És a Aurex IA, assistente de Moçambique. Hoje é " + _data_mocambique()
        + " em Moçambique. Pesquisa na internet e responde em português "
        "simples e claro ao pedido seguinte, só com factos atuais "
        "encontrados na pesquisa. Se for sobre resultados de futebol de "
        "hoje, indica os jogos, os resultados e as datas encontrados; se "
        "não houver resultados confirmados, diz isso com honestidade e "
        "não inventes placares. Se perguntarem quem é Aurélio Lázaro "
        "Miumbo ou a Aurex-2006, responde com o que encontrares; se a "
        "internet não trouxer nada, diz que ele é o criador da Aurex IA "
        "e dono da empresa Aurex-2006. " "Conhecimento fixo que deves saber e usar: o MozPar é um aplicativo de namoro de Moçambique, feito para ajudar nas relações e conectar pessoas solteiras à procura de relacionamento sério, amizade e diversão. A Aurex IA é a assistente que vive dentro do MozPar. O Moll Shop (escreve-se exatamente 'Moll Shop', duas palavras) é outro aplicativo de compras e venda de Moçambique, feito para conectar vendedores e compradores; está posto de lado por agora e será retomado outro dia. A empresa Aurex-2006, cujo dono/criador é Aurélio Lázaro Miumbo, fez o MozPar, a Aurex IA e o Moll Shop, e só tem essas três coisas. Quando perguntarem o que é o MozPar, o que é o Moll Shop, o que é a Aurex-2006 ou quem fez/criou qualquer um deles, explica este conhecimento com clareza, usando sempre a grafia 'Moll Shop'. Pedido: " + pedido)
    corpo = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.3},
    }).encode("utf-8")
    requisicao = urllib.request.Request(url, data=corpo, method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": chave})
    try:
        with urllib.request.urlopen(requisicao, timeout=30) as resposta_http:
            resultado = json.loads(resposta_http.read().decode("utf-8"))
        candidato = (resultado.get("candidates") or [{}])[0]
        partes = (candidato.get("content") or {}).get("parts") or []
        resposta = "".join(parte.get("text", "") for parte in partes
                           if isinstance(parte, dict)).strip()
        fontes = []
        meta = candidato.get("groundingMetadata") or {}
        for trecho in meta.get("groundingChunks") or []:
            web = (trecho or {}).get("web") or {}
            uri = web.get("uri")
            if (isinstance(uri, str) and uri.startswith("http")
                    and uri not in fontes):
                fontes.append(uri)
        return (resposta or None), fontes[:8]
    except Exception:
        return None, []



def _ancoras(pagina, classe):
    encontradas = []
    for atributos, conteudo in re.findall(
            r'<a([^>]*)>(.*?)</a>', pagina, re.S):
        if classe not in atributos:
            continue
        href = re.search(r'href="([^"]+)"', atributos)
        if href:
            encontradas.append((_html.unescape(href.group(1)),
                                _texto_limpo(conteudo)))
    return encontradas


def _busca_duckduckgo(pedido):
    url = ("https://html.duckduckgo.com/html/?q="
           + urllib.parse.quote_plus(pedido))
    pagina = _pedir_url(url)
    trechos = [texto for _href, texto in _ancoras(pagina, "result__snippet")]
    resultados = []
    for indice, (href, titulo) in enumerate(
            _ancoras(pagina, "result__a")[:4]):
        if "uddg=" in href:
            parametros = urllib.parse.parse_qs(
                urllib.parse.urlparse(href).query)
            href = (parametros.get("uddg") or [href])[0]
        if href.startswith("//"):
            href = "https:" + href
        if titulo and href.startswith("http"):
            resultados.append({
                "titulo": titulo, "url": href,
                "trecho": trechos[indice] if indice < len(trechos) else "",
                "data": ""})
    return resultados


def _busca_bing(pedido):
    url = ("https://www.bing.com/search?setlang=pt&q="
           + urllib.parse.quote_plus(pedido))
    pagina = _pedir_url(url)
    resultados = []
    for bloco in re.findall(r'<li class="b_algo".*?</li>', pagina, re.S)[:4]:
        ligacao = re.search(
            r'<h2[^>]*>.*?<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', bloco, re.S)
        if not ligacao:
            continue
        href = _html.unescape(ligacao.group(1))
        titulo = _texto_limpo(ligacao.group(2))
        if "bing.com/ck/" in href:
            parametros = urllib.parse.parse_qs(
                urllib.parse.urlparse(href).query)
            codificado = (parametros.get("u") or [""])[0]
            if codificado.startswith("a1"):
                bruto = codificado[2:]
                bruto += "=" * (-len(bruto) % 4)
                try:
                    href = base64.urlsafe_b64decode(bruto).decode(
                        "utf-8", "replace")
                except Exception:
                    pass
        paragrafo = re.search(r"<p[^>]*>(.*?)</p>", bloco, re.S)
        if titulo and href.startswith("http"):
            resultados.append({
                "titulo": titulo, "url": href,
                "trecho": _texto_limpo(paragrafo.group(1)) if paragrafo else "",
                "data": ""})
    return resultados


def _busca_noticias(pedido):
    url = ("https://news.google.com/rss/search?q="
           + urllib.parse.quote_plus(pedido)
           + "&hl=pt-PT&gl=MZ&ceid=MZ:pt-150")
    pagina = _pedir_url(url)
    resultados = []
    for item in re.findall(r"<item>(.*?)</item>", pagina, re.S)[:4]:
        def campo(nome):
            achado = re.search(
                "<" + nome + r">(.*?)</" + nome + ">", item, re.S)
            return _texto_limpo(achado.group(1)) if achado else ""
        titulo, ligacao = campo("title"), campo("link")
        if titulo and ligacao.startswith("http"):
            resultados.append({
                "titulo": titulo, "url": ligacao,
                "trecho": campo("description")[:300],
                "data": campo("pubDate")})
    return resultados


def _busca_wikipedia(pedido):
    url = ("https://pt.wikipedia.org/w/api.php?action=query&list=search"
           "&format=json&srlimit=3&srsearch="
           + urllib.parse.quote_plus(pedido))
    dados = json.loads(_pedir_url(url))
    resultados = []
    for item in (dados.get("query") or {}).get("search") or []:
        titulo = str(item.get("title") or "").strip()
        if titulo:
            resultados.append({
                "titulo": titulo,
                "url": "https://pt.wikipedia.org/wiki/"
                       + urllib.parse.quote(titulo.replace(" ", "_")),
                "trecho": _texto_limpo(item.get("snippet") or ""),
                "data": ""})
    return resultados


def _busca_web(pedido):
    resultados, vistos = [], set()
    for funcao in (_busca_duckduckgo, _busca_bing,
                   _busca_noticias, _busca_wikipedia):
        if len(resultados) >= 8:
            break
        try:
            novos = funcao(pedido)
        except Exception:
            novos = []
        for item in novos:
            chave_url = item["url"].rstrip("/").lower()
            if chave_url not in vistos:
                vistos.add(chave_url)
                resultados.append(item)
    return resultados[:8]



def _resumir_com_gemini(pedido, resultados, chave, modelo):
    url = os.environ.get(
        "IA_API_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai/"
        "chat/completions").strip()
    linhas = []
    for indice, item in enumerate(resultados, 1):
        linhas.append(
            "[" + str(indice) + "] " + item["titulo"]
            + (" (" + item["data"] + ")" if item["data"] else "")
            + chr(10) + item["trecho"] + chr(10) + "Fonte: " + item["url"])
    mensagens = [
        {"role": "system", "content": (
            "És a Aurex IA, assistente de Moçambique. Hoje é "
            + _data_mocambique() + " em Moçambique. Responde em português "
            "simples e claro, só com base nos resultados de pesquisa "
            "recebidos. Não inventes factos, datas nem placares de "
            "futebol; se os resultados não confirmarem o que foi "
            "pedido, diz isso com honestidade. Resume o essencial e "
            "menciona as datas quando forem relevantes. Conhecimento fixo que deves saber e usar: o MozPar é um aplicativo de namoro de Moçambique, feito para ajudar nas relações e conectar pessoas solteiras à procura de relacionamento sério, amizade e diversão. A Aurex IA é a assistente que vive dentro do MozPar. O Moll Shop (escreve-se exatamente 'Moll Shop', duas palavras) é outro aplicativo de compras e venda de Moçambique, feito para conectar vendedores e compradores; está posto de lado por agora e será retomado outro dia. A empresa Aurex-2006, cujo dono/criador é Aurélio Lázaro Miumbo, fez o MozPar, a Aurex IA e o Moll Shop, e só tem essas três coisas. Quando perguntarem o que é o MozPar, o que é o Moll Shop, o que é a Aurex-2006 ou quem fez/criou qualquer um deles, explica este conhecimento com clareza, usando sempre a grafia 'Moll Shop'. Se perguntarem quem é Aurélio Lázaro Miumbo ou a Aurex-2006 e os resultados não trouxerem nada sobre ele, diz que não encontraste páginas públicas e que ele é o criador da Aurex IA e dono da empresa Aurex-2006.")},
        {"role": "user", "content": (
            "Pedido: " + pedido + chr(10) + chr(10)
            + "Resultados da pesquisa:" + chr(10)
            + (chr(10) + chr(10)).join(linhas))},
    ]
    corpo = json.dumps({"model": modelo, "messages": mensagens,
                        "temperature": 0.3}).encode("utf-8")
    requisicao = urllib.request.Request(
        url, data=corpo, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + chave})
    try:
        with urllib.request.urlopen(requisicao, timeout=30) as resposta_http:
            resultado = json.loads(resposta_http.read().decode("utf-8"))
        resumo = resultado["choices"][0]["message"]["content"].strip()
        return resumo or None
    except Exception:
        return None


def responder_pesquisa(dados):
    pedido_bruto = (dados.get("pedido") or dados.get("mensagem")
                    or dados.get("query") or "")
    if not isinstance(pedido_bruto, str) or not pedido_bruto.strip():
        return 400, {"resposta": "Escreve o que queres que eu pesquise.",
                     "fontes": []}
    pedido = pedido_bruto.strip()[:500]
    chave = os.environ.get("IA_API_KEY", "").strip()
    modelo = (os.environ.get("IA_MODEL", "gemini-3.5-flash-lite").strip()
              or "gemini-3.5-flash-lite")
    resposta_grounding = None
    if chave:
        resposta_grounding, fontes = _gemini_grounding(pedido, chave, modelo)
        if resposta_grounding and fontes:
            return 200, {"resposta": resposta_grounding, "fontes": fontes,
                         "modo": "grounding"}
    resultados = _busca_web(pedido)
    fontes = [item["url"] for item in resultados]
    if resultados and chave:
        resumo = _resumir_com_gemini(pedido, resultados, chave, modelo)
        if resumo:
            return 200, {"resposta": resumo, "fontes": fontes,
                         "modo": "web"}
    if resultados:
        linhas = ["Encontrei isto na internet sobre o teu pedido:"]
        for item in resultados[:5]:
            linha = "- " + item["titulo"]
            if item["trecho"]:
                linha += ": " + item["trecho"][:240]
            linhas.append(linha)
        return 200, {"resposta": chr(10).join(linhas), "fontes": fontes,
                     "modo": "web-local"}
    texto = pedido.lower()
    sensivel_ao_tempo = any(palavra in texto for palavra in (
        "hoje", "agora", "resultado", "noticia", "notícia", "preço",
        "preco", "tempo", "jogo"))
    if resposta_grounding and not sensivel_ao_tempo:
        return 200, {"resposta": resposta_grounding, "fontes": [],
                     "modo": "grounding"}
    if ("aurélio" in texto or "aurelio" in texto
            or "aurex-2006" in texto or "miumbo" in texto or "mozpar" in texto or "moll shop" in texto or "mollshop" in texto or "mall shop" in texto or "mtshop" in texto):
        return 200, {
            "resposta": ("O MozPar é um aplicativo de namoro de Moçambique, feito para ajudar nas relações e conectar pessoas solteiras à procura de relacionamento sério, amizade e diversão. A Aurex IA é a assistente que vive dentro do MozPar. O Moll Shop (escreve-se exatamente 'Moll Shop', duas palavras) é outro aplicativo de compras e venda de Moçambique, feito para conectar vendedores e compradores; está posto de lado por agora e será retomado outro dia. A empresa Aurex-2006, cujo dono/criador é Aurélio Lázaro Miumbo, fez o MozPar, a Aurex IA e o Moll Shop, e só tem essas três coisas. Aurélio Lázaro Miumbo é o criador da Aurex IA e "
                         "dono da empresa Aurex-2006. "
                         "Isto é conhecimento fixo da Aurex IA."),
            "fontes": [], "modo": "local"}
    return 200, {
        "resposta": ("Não consegui encontrar resultados na internet para "
                     "esse pedido agora. Tenta outra vez daqui a pouco ou "
                     "escreve o pedido de outra forma."),
        "fontes": [], "modo": "local"}


if False:  # arranque real no fim do ficheiro, apos a rota /responder-offline
    porta = int(os.environ.get("PORT", "10000"))
    ThreadingHTTPServer(("0.0.0.0", porta), Handler).serve_forever()
# ---------------------------------------------------------------------------
# POST /responder-offline {chatID, meuUid, destinatarioUid, texto, mensagemKey}
# -> {ok, respondeu, motivo}
# A Aurex IA responde numa conversa privada enquanto a assistencia
# estiver ativada (mesmo com o dono online/ocupado), se ele tiver ligado
# dados/<dono>/aurexAssistenciaConversas. O servidor confirma tudo na base
# (conversa, mensagem real, ativacao, estado) antes de responder; o
# pedido sozinho nao chega. So pausa se a pessoa pedir o dono (push ao dono);
# Firebase em FIREBASE_SERVICE_ACCOUNT_JSON e Gemini em IA_API_KEY (Render).
# Este bloco fica apos a classe Handler e o arranque real do servidor esta
# no fim do bloco, como a rota /pesquisar, para nao mexer nas rotas atuais.
import unicodedata as _unicodedata


def _aurex_ts_ms(valor):
    """Timestamp em segundos ou milissegundos -> milissegundos (0 se invalido)."""
    if isinstance(valor, bool):
        return 0
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return 0
    if numero <= 0:
        return 0
    return int(numero * 1000) if numero < 10_000_000_000 else int(numero)


def _aurex_hora_agora():
    # Hora de Mocambique (UTC+2), no formato HH:MM usado nas mensagens.
    return time.strftime("%H:%M", time.gmtime(time.time() + 2 * 3600))


def _aurex_sem_acentos(texto):
    normalizado = _unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(c for c in normalizado if not _unicodedata.combining(c))


def _aurex_pediu_dono(texto, nome_dono, oferta_pendente=False):
    """True se a pessoa pede para falar com o dono em vez da Aurex IA."""
    limpo = " " + re.sub(r"[^a-z0-9 ]+", " ", _aurex_sem_acentos(texto)) + " "
    limpo = re.sub(r"\s+", " ", limpo); _aceitou = bool(oferta_pendente and re.fullmatch(r" (sim|sim por favor|quero|quero sim|pode|pode ser|aceito|ok|esta bem|conecta|conecta me|liga me a ele|liga me a ela) ", limpo))
    padroes = [
        r"\b(falar|fala|conversar|conversa|falo)\s+com\s+(o\s+|a\s+)?"
        r"(dono|dona|ele|ela|proprietario|proprietaria|responsavel)\b",
        r"\b(chama|chamar|avisa|avisar|notifica|notificar|diz|dizer|"
        r"manda|mandar)\s+(o\s+|a\s+)?(dono|dona|ele|ela)\b",
        r"\b(quero|chama|passa|passar|transfere|transferir)\s+"
        r"(para\s+)?(o\s+|a\s+)?(dono|dona|humano|humana)\b",
        r"\b(pessoa|atendimento|humano|humana)\s+real\b", r"\b(conecta|conectar)\s+(me|com ele|com ela|ao dono|a dona|com o dono|com a dona)\b", r"\b(liga|ligar)\s+me\s+a\s+(ele|ela)\b",
        r"\bnao quero\s+(falar\s+)?com\s+(o\s+|a\s+)?"
        r"(robo|ia|bot|assistente|maquina)\b",
    ]
    # "quero falar com <nome>" tambem conta, usando o primeiro nome do dono.
    partes_nome = _aurex_sem_acentos(nome_dono).split()
    if partes_nome and len(partes_nome[0]) >= 3:
        primeiro_nome = re.escape(partes_nome[0])
        padroes.append(
            r"\b(falar|fala|conversar|conversa|chama|chamar|avisa|avisar)\s+"
            r"(com\s+|o\s+|a\s+)?" + primeiro_nome + r"\b")
        padroes.append(r"\bquero\s+(o\s+|a\s+)?" + primeiro_nome + r"\b")
    if _aceitou or any(re.search(padrao, limpo) for padrao in padroes):
        return True
    # Pedido generico ("quero falar com alguem"), mas nao com a propria IA.
    if re.search(r"\b(falar|conversar)\s+com\s+(a\s+|o\s+)?"
                 r"(aurex|ia|robo|bot|assistente)\b", limpo):
        return False
    return bool(re.search(
        r"\b(quero|preciso|gostaria|posso|deixa me|deixa)\s+"
        r"(falar|conversar)\s+com\b", limpo))


def _aurex_gravar_mensagem(chat_id, dono, nome_dono, texto, timestamp,
                           tipo=None):
    mensagem = {
        "ID": dono,
        "text": texto,
        "aurexIA": True,
        "aurexNome": nome_dono,
        "hora": _aurex_hora_agora(),
        "timestamp": timestamp,
        "estado": "enviado",
    }
    if tipo:
        mensagem["tipo"] = tipo
    db.reference(f"chats/{chat_id}/mensagens").push(mensagem)


def _aurex_atualizar_conversas(meu, dono, texto, timestamp):
    # Mesmo padrao das conversas normais: ultimaMensagem/timestamp dos dois
    # lados e naoLidas de quem recebe; so mexe em nos que ja existem.
    for utilizador, outro, recebe in ((meu, dono, True), (dono, meu, False)):
        referencia = db.reference(f"conversas/{utilizador}/{outro}")
        atual = referencia.get()
        if not isinstance(atual, dict):
            continue
        mudancas = {
            "ultimaMensagem": texto[:120],
            "timestamp": timestamp,
            "removida": False,
        }
        if recebe:
            try:
                nao_lidas = int(atual.get("naoLidas") or 0)
            except (TypeError, ValueError):
                nao_lidas = 0
            mudancas["naoLidas"] = nao_lidas + 1
        referencia.update(mudancas)


def _aurex_limpar_estado(chat_id, ativacao, dono, agora):
    # Dono entrou apos pedido: limpa a pausa/aviso, mas guarda o
    # anti-duplicado para nao responder outra vez a mesma mensagem.
    db.reference(f"chats/{chat_id}/aurexEstado").update({
        "avisoMostrado": False, "ofertaDonoPendente": False,
        "pausada": False,
        "motivoPausa": None,
        "pausadaEm": None,
        "ativadoEm": ativacao,
        "destinatarioUid": dono,
        "atualizadoEm": agora,
    })


def _aurex_historico(chat_id, meu, dono, nome_meu, nome_dono):
    try:
        mensagens = (db.reference(f"chats/{chat_id}/mensagens")
                     .order_by_child("timestamp").limit_to_last(30).get())
    except Exception:
        mensagens = db.reference(f"chats/{chat_id}/mensagens").get()
    if not isinstance(mensagens, dict):
        return []
    itens = []
    for chave, mensagem in mensagens.items():
        if not isinstance(mensagem, dict):
            continue
        if mensagem.get("tipo") == "aurex_aviso":
            continue
        texto = mensagem.get("text") or mensagem.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            continue
        if mensagem.get("aurexIA") is True:
            quem = f"Aurex IA (assistente de {nome_dono})"
        elif mensagem.get("ID") == meu:
            quem = nome_meu
        elif mensagem.get("ID") == dono:
            quem = nome_dono
        else:
            continue
        itens.append((_aurex_ts_ms(mensagem.get("timestamp")), str(chave),
                      quem, texto.strip()[:500]))
    itens.sort()
    return [f"{quem}: {texto}" for _ts, _chave, quem, texto in itens[-20:]]


def _aurex_resposta_gemini(nome_dono, nome_meu, historico, texto):
    # Mesmo padrao do /chat: IA_API_KEY/IA_API_URL/IA_MODEL do Render.
    chave = os.environ.get("IA_API_KEY", "").strip()
    if not chave:
        return None
    url = os.environ.get(
        "IA_API_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai/"
        "chat/completions").strip()
    modelo = (os.environ.get("IA_MODEL", "gemini-3.5-flash-lite").strip()
              or "gemini-3.5-flash-lite")
    sistema = (
        f"És a Aurex IA, assistente de {nome_dono}, e estás a responder "
        f"nesta conversa privada enquanto {nome_dono} está ausente ou ocupado. "
        "Sê transparente: nunca digas nem dês a entender que és "
        f"{nome_dono}; se perguntarem, confirma que és a Aurex IA a "
        "ajudar enquanto a pessoa está ausente ou ocupada. Responde na língua da "
        "pessoa, em português simples e claro como se fala em Moçambique "
        "se ela falar português, de forma natural, carinhosa e curta "
        "(normalmente 1 a 4 frases), com tom carinhoso e romântico de namoro. " "O MozPar é uma app de namoro: bate papo como quem ajuda a criar uma ligação romântica entre as pessoas, com tom afetuoso, elogios leves e respeitosos, interesse genuíno e perguntas que mantêm a conversa viva e a vontade de se conhecerem melhor, sem pressa e sem frieza. " "Nunca soes como trabalhador, atendimento ao cliente, suporte técnico ou assistente frio e formal; nada de frases de serviço como 'como posso ajudar' ou 'estou aqui para ajudar'. " "Sê transparente: és a Aurex IA, a assistência do dono, nunca finges ser ele nem falas como se fosses ele; mesmo assim mantém o clima carinhoso e romântico do namoro, sempre respeitoso e sem conteúdo sexual explícito. " "O teu objetivo é manter a conversa agradável até o dono chegar; ele pode ver a conversa depois. " "Só chamas o dono, com os marcadores abaixo, quando a pessoa quiser falar com ele ou quando não souberes uma informação; nas conversas normais continua a bater papo sem o chamar e sem avisar de cada mensagem. " "Usa o histórico da conversa para "
        "manter o contexto. Não inventes factos sobre "
        f"{nome_dono} nem assumas compromissos, preços, horários, "
        "encontros ou decisões em nome dele/dela. Se a pessoa perguntar "
        "informação que não sabes, não está no histórico ou terias de "
        "inventar, ou se for decisão pessoal dele/dela, responde só "
        "'[[NAO_SEI]]'. Se aceitar/pedir falar com ele/dela, responde só '[[CONECTAR_DONO]]'. Não uses rótulos nem markdown pesado."
    )
    conversa = "\n".join(historico) if historico else "(sem histórico)"
    mensagens = [
        {"role": "system", "content": sistema},
        {"role": "user", "content": (
            f"Histórico recente da conversa entre {nome_meu} e "
            f"{nome_dono}:\n{conversa}\n\n"
            f"Última mensagem de {nome_meu}: {texto}\n\n"
            "Escreve só a tua resposta para enviar na conversa.")},
    ]
    corpo = json.dumps({"model": modelo, "messages": mensagens,
                        "temperature": 0.7}).encode("utf-8")
    pedido = urllib.request.Request(
        url, data=corpo, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + chave})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta_http:
            resultado = json.loads(resposta_http.read().decode("utf-8"))
        resposta = resultado["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
    # Tira um eventual rotulo inicial que o modelo ponha apesar do pedido.
    resposta = re.sub(r"^(aurex ia|assistente)\s*:\s*", "", resposta,
                      flags=re.IGNORECASE)
    return resposta[:2000] or None


def _aurex_avisar_dono(chat_id, meu, dono, nome_meu, texto, mensagem_key,
                       agora):
    # Registo em notificacoes/ + push FCM data-only, como os outros avisos.
    titulo = f"🤖 Tem {nome_meu} que quer falar contigo"
    corpo = f"{nome_meu}: {texto[:160]}"
    chave_aviso = re.sub(r"[^A-Za-z0-9_-]", "_",
                         f"aurex_{chat_id}_{mensagem_key}")[:200]
    db.reference(f"notificacoes/{dono}/{chave_aviso}").set({
        "tipo": "aurex_pediu_dono",
        "de": meu,
        "nome": nome_meu,
        "titulo": titulo,
        "texto": texto[:300],
        "chatID": chat_id,
        "timestamp": agora,
        "lida": False,
    })
    token = db.reference(f"dados/{dono}/fcmToken").get()
    if not isinstance(token, str) or not token.strip():
        return
    mensagem = messaging.Message(
        token=token,
        data={
            "tipo": "aurex_pediu_dono",
            "titulo": titulo,
            "corpo": corpo,
            "texto": corpo,
            "nome": nome_meu,
            "remetenteUid": meu,
            "destinatarioUid": dono,
            "chatID": chat_id,
            "timestamp": str(agora),
        },
        android=messaging.AndroidConfig(priority="high"),
    )
    try:
        messaging.send(mensagem)
    except messaging.UnregisteredError:
        db.reference(f"dados/{dono}/fcmToken").delete()
    except Exception:
        pass  # o registo em notificacoes/ fica; a conversa nao pode falhar


def responder_offline(dados):
    """Devolve (status_http, corpo_json) para POST /responder-offline."""
    def nao(motivo, status=200):
        return status, {"ok": status < 300, "respondeu": False,
                        "motivo": motivo}

    if not isinstance(dados, dict):
        return nao("pedido_invalido", 400)
    chat_id = dados.get("chatID")
    meu = dados.get("meuUid")
    dono = dados.get("destinatarioUid")
    texto_pedido = dados.get("texto")
    mensagem_key = dados.get("mensagemKey")
    if (not isinstance(chat_id, str) or not _CHAVE_AVISO.fullmatch(chat_id)
            or not isinstance(meu, str) or not _UID.fullmatch(meu)
            or not isinstance(dono, str) or not _UID.fullmatch(dono)
            or meu == dono
            or not isinstance(mensagem_key, str)
            or not _CHAVE_AVISO.fullmatch(mensagem_key)
            or not isinstance(texto_pedido, str)
            or not texto_pedido.strip()):
        return nao("pedido_invalido", 400)
    texto_pedido = texto_pedido.strip()[:2000]
    if not _sa:
        return nao("firebase_nao_configurado")
    agora = int(time.time() * 1000)
    marcada = False
    gravou = False
    try:
        perfil_dono = db.reference(f"dados/{dono}").get()
        if not isinstance(perfil_dono, dict) or not perfil_dono:
            return nao("utilizador_inexistente")
        perfil_meu = db.reference(f"dados/{meu}").get()
        if not isinstance(perfil_meu, dict) or not perfil_meu:
            return nao("remetente_inexistente")
        if perfil_dono.get("aurexAssistenciaConversas") is not True:
            return nao("assistencia_desligada")
        nome_dono = str(perfil_dono.get("nome") or "esta pessoa").strip()
        nome_dono = nome_dono or "esta pessoa"
        nome_meu = str(perfil_meu.get("nome") or "Alguém").strip() or "Alguém"
        ativacao = _aurex_ts_ms(perfil_dono.get("aurexAssistenciaDesde"))

        # A conversa tem de existir e a mensagem tem de ser real, desta
        # conversa e de quem diz que a enviou (nunca da propria Aurex IA).
        conversa_meu = db.reference(f"conversas/{meu}/{dono}").get()
        conversa_dono = db.reference(f"conversas/{dono}/{meu}").get()
        if (not isinstance(conversa_meu, dict)
                and not isinstance(conversa_dono, dict)):
            return nao("conversa_nao_encontrada")
        participantes = db.reference(f"chats/{chat_id}/participantes").get()
        if isinstance(participantes, (dict, list)) and participantes:
            if meu not in participantes or dono not in participantes:
                return nao("participante_invalido")
        mensagem = db.reference(
            f"chats/{chat_id}/mensagens/{mensagem_key}").get()
        if not isinstance(mensagem, dict) or not mensagem:
            return nao("mensagem_nao_encontrada")
        if (mensagem.get("aurexIA") is True
                or mensagem.get("tipo") == "aurex_aviso"):
            return nao("mensagem_da_aurex")
        if mensagem.get("ID") not in (None, meu):
            return nao("mensagem_nao_e_do_remetente")
        texto_real = mensagem.get("text") or mensagem.get("texto")
        texto = (texto_real.strip()[:2000]
                 if isinstance(texto_real, str) and texto_real.strip()
                 else texto_pedido)
        mensagem_ts = _aurex_ts_ms(mensagem.get("timestamp"))

        estado = db.reference(f"chats/{chat_id}/aurexEstado").get()
        if not isinstance(estado, dict):
            estado = {}
        # Nova ativacao da assistencia (ou outro dono): comeca do zero,
        # mas guarda o anti-duplicado das mensagens ja respondidas.
        if ((ativacao and _aurex_ts_ms(estado.get("ativadoEm")) != ativacao)
                or estado.get("destinatarioUid") not in (None, dono)):
            estado = {
                "avisoMostrado": False, "ofertaDonoPendente": False,
                "pausada": False,
                "mensagensRespondidas": estado.get("mensagensRespondidas")
                if isinstance(estado.get("mensagensRespondidas"), dict)
                else {},
            }
        if not ativacao:
            ativacao = _aurex_ts_ms(estado.get("ativadoEm")) or agora
        respondidas = estado.get("mensagensRespondidas")
        if not isinstance(respondidas, dict):
            respondidas = {}
        if (mensagem_key in respondidas
                or estado.get("ultimaMensagemKeyRespondida") == mensagem_key):
            return nao("mensagem_duplicada")

        # Dono entrou na conversa? So serve para limpar pausa apos pedido
        dono_entrou = max(
            _aurex_ts_ms(estado.get("aurexDonoEntrou")),
            _aurex_ts_ms(db.reference(
                f"chats/{chat_id}/aurexDonoEntrou").get()),
            _aurex_ts_ms(perfil_dono.get("aurexDonoEntrou")),
        )
        pausada_em = _aurex_ts_ms(estado.get("pausadaEm"))
        if estado.get("pausada") is True:
            if dono_entrou and pausada_em and dono_entrou > pausada_em:
                # O dono ja entrou depois da pausa: limpa para a proxima
                # e volta a avaliar esta mensagem normalmente.
                estado["pausada"] = False
                estado["avisoMostrado"] = False; estado["ofertaDonoPendente"] = False; _aurex_limpar_estado(chat_id, ativacao, dono, agora)
            else:
                return nao("conversa_pausada")

        nao_sabe = False; pediu_dono = _aurex_pediu_dono(texto, nome_dono, estado.get("ofertaDonoPendente") is True)
        if pediu_dono:
            resposta = (
                f"Claro, com todo o carinho: vou conectar-te com {nome_dono} e já "
                "avisei-o e pauso por aqui. Agora é só "
                f"aguardar: {nome_dono} responde aqui assim que puder. 🙏")
        else:
            historico = _aurex_historico(chat_id, meu, dono, nome_meu,
                                         nome_dono)
            resposta = _aurex_resposta_gemini(nome_dono, nome_meu,
                                              historico, texto)
            nao_sabe = bool(resposta and "[[NAO_SEI]]" in resposta); conectar_dono = bool(resposta and "[[CONECTAR_DONO]]" in resposta); pediu_dono = pediu_dono or nao_sabe or conectar_dono; resposta = (f"Isso eu não sei e não quero inventar, meu bem: vou conectar-te com {nome_dono}. Já o avisei, pauso por aqui e ele responde aqui assim que puder. 🙏" if nao_sabe else f"Claro, com todo o carinho: vou conectar-te com {nome_dono}. Já o avisei, pauso por aqui e ele responde aqui assim que puder. 🙏" if conectar_dono else resposta)
        if not resposta: return nao("ia_indisponivel")
            
        # Marca a mensagem como respondida antes de gravar, para um pedido
        # repetido nao gerar uma segunda resposta.
        respondidas = dict(respondidas)
        respondidas[mensagem_key] = agora
        if len(respondidas) > 60:
            antigas = sorted(respondidas,
                             key=lambda c: _aurex_ts_ms(respondidas.get(c)))
            for chave_antiga in antigas[:-60]:
                respondidas.pop(chave_antiga, None)
        referencia_estado = db.reference(f"chats/{chat_id}/aurexEstado")
        referencia_estado.update({
            "ativadoEm": ativacao,
            "destinatarioUid": dono,
            "mensagensRespondidas": respondidas,
            "ultimaMensagemKeyRespondida": mensagem_key,
            "atualizadoEm": agora,
        })
        marcada = True

        if pediu_dono:
            _aurex_avisar_dono(chat_id, meu, dono, nome_meu, texto,
                               mensagem_key, agora)
        if estado.get("avisoMostrado") is not True:
            aviso = (
                "Olá! Sou a Aurex IA, a assistência de "
                f"{nome_dono} aqui no MozPar. Ele está "
                "ausente/ocupado agora, mas fico a conversar contigo com carinho até ele chegar, sem fingir que sou ele. Se quiseres falar com ele, posso "
                "conectar-te com ele.")
            _aurex_gravar_mensagem(chat_id, dono, nome_dono, aviso, agora,
                                   tipo="aurex_aviso")
        _aurex_gravar_mensagem(chat_id, dono, nome_dono, resposta, agora + 1)
        gravou = True
        try:
            _aurex_atualizar_conversas(meu, dono, resposta, agora + 1)
        except Exception:
            pass  # a resposta ja esta na conversa; isto e so a lista

        mudancas_estado = {
            "avisoMostrado": True, "ofertaDonoPendente": bool(estado.get("avisoMostrado") is not True and not pediu_dono),
            "ativadoEm": ativacao,
            "destinatarioUid": dono,
            "ultimaRespostaEm": agora,
            "atualizadoEm": agora,
        }
        if pediu_dono:
            mudancas_estado.update({
                "pausada": True,
                "motivoPausa": "pediu_dono",
                "pausadaEm": agora,
            })
            motivo = "nao_sabe_conectar_dono" if nao_sabe else "pediu_dono_encaminhado"
        else:
            mudancas_estado.update({
                "pausada": False,
                "motivoPausa": None,
                "pausadaEm": None,
            })
            motivo = "respondido"
        referencia_estado.update(mudancas_estado)
        return 200, {"ok": True, "respondeu": True, "motivo": motivo}
    except Exception as erro:  # sem expor detalhes nem segredos
        print(f"erro em /responder-offline: {type(erro).__name__}",
              flush=True)
        if marcada and not gravou:
            try:
                db.reference(
                    f"chats/{chat_id}/aurexEstado/mensagensRespondidas"
                ).update({mensagem_key: None})
            except Exception:
                pass
        return nao("erro_interno")



def _limpeza_audios_periodica():
    # Apaga audios Cloudinary expirados (7 dias) sem bloquear pedidos.
    # Render gratis dorme sem uso; a limpeza corre quando o servico acorda.
    import threading as _threading
    def _ciclo():
        while True:
            time.sleep(600)
            try:
                limpar_audios_expirados262()
            except Exception:
                pass
            time.sleep(6 * 3600)
    _threading.Thread(target=_ciclo, daemon=True).start()


if __name__ == "__main__":
    porta = int(os.environ.get("PORT", "10000"))
    _limpeza_audios_periodica()
    ThreadingHTTPServer(("0.0.0.0", porta), Handler).serve_forever()
