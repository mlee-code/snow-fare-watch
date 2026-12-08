"""Envio de mensagens ao Telegram (token e chat id vêm do .env)."""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)


def send(cfg, text: str) -> bool:
    if not cfg.telegram_enabled:
        log.warning("Telegram não configurado (TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID); mensagem não enviada")
        return False
    url = f"https://api.telegram.org/bot{cfg.telegram_bot_token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": cfg.telegram_chat_id, "text": text[:4000],
                                   "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=20) as resp:
            ok = json.loads(resp.read().decode()).get("ok", False)
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        # não loga a URL: ela contém o token
        log.error("falha ao enviar para o Telegram: %s", type(exc).__name__)
        return False
    if not ok:
        log.error("Telegram respondeu com erro")
    return ok
