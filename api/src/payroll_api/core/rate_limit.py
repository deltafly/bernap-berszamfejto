"""Opcionális rate-limit konfiguráció slowapi-vel.

A modul tudatosan no-op módba esik vissza, ha a slowapi nincs telepítve. Így a
helyi unit-tesztek és a lightweight sandbox futások nem törnek el, Docker/éles
környezetben viszont a requirements.txt alapján aktív lesz.
"""
from collections.abc import Callable
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])


class _NoopLimiter:
    """Slowapi-kompatibilis, dekorátoros no-op limiter tesztekhez."""

    enabled = False

    def limit(self, *_args: Any, **_kwargs: Any) -> Callable[[F], F]:
        def _decorator(func: F) -> F:
            return func

        return _decorator


try:  # pragma: no cover - a slowapi jelenléte környezetfüggő
    from slowapi import Limiter
    from slowapi.errors import RateLimitExceeded
    from slowapi.util import get_remote_address
    from slowapi.middleware import SlowAPIMiddleware
    from slowapi import _rate_limit_exceeded_handler

    limiter: Any = Limiter(key_func=get_remote_address)
    limiter.enabled = True
except Exception:  # pragma: no cover - no-op fallback
    limiter = _NoopLimiter()
    RateLimitExceeded = None  # type: ignore[assignment]
    SlowAPIMiddleware = None  # type: ignore[assignment]
    _rate_limit_exceeded_handler = None  # type: ignore[assignment]
