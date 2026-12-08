"""HTTP com cache em disco, retry e backoff exponencial (só stdlib)."""
from __future__ import annotations

import hashlib
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger(__name__)


class HttpError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


def get_json(url: str, params: dict, headers: dict | None = None, *, cache_dir: Path | None = None,
             ttl_hours: float = 12, retries: int = 4, backoff: float = 2.0, timeout: float = 30,
             sleep=time.sleep) -> dict:
    query = urllib.parse.urlencode(sorted(params.items()))
    full = f"{url}?{query}"
    cache_file = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / (hashlib.sha256(full.encode()).hexdigest()[:32] + ".json")
        if cache_file.exists() and time.time() - cache_file.stat().st_mtime < ttl_hours * 3600:
            log.debug("cache hit %s", url)
            return json.loads(cache_file.read_text(encoding="utf-8"))

    req = urllib.request.Request(full, headers={"Accept": "application/json",
                                                "User-Agent": "snow-fare-watch/1.0",
                                                **(headers or {})})
    attempt = 0
    while True:
        attempt += 1
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            retryable = exc.code == 429 or exc.code >= 500
            if not retryable or attempt > retries:
                body = exc.read().decode("utf-8", "replace")[:200]
                raise HttpError(exc.code, body) from exc
            wait = float(exc.headers.get("Retry-After") or backoff ** attempt)
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt > retries:
                raise HttpError(0, str(exc)) from exc
            wait = backoff ** attempt
        log.warning("falha na requisição (tentativa %d), aguardando %.0fs", attempt, wait)
        sleep(min(wait, 120))

    if cache_file is not None:
        cache_file.write_text(json.dumps(payload), encoding="utf-8")
    return payload
