"""Optional Langfuse tracing. With no LANGFUSE_* keys set, `observe` is a no-op."""

import os
from collections.abc import Callable
from typing import Any

_enabled = bool(os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"))

try:
    if not _enabled:
        raise ImportError
    from langfuse import get_client  # type: ignore
    from langfuse import observe as _observe

    def observe(*args: Any, **kwargs: Any) -> Callable:
        return _observe(*args, **kwargs)

    def update_generation(**kwargs: Any) -> None:
        try:
            get_client().update_current_generation(**kwargs)
        except Exception:  # tracing must never break a request
            pass

    def flush() -> None:
        get_client().flush()

except ImportError:
    _enabled = False

    def observe(*args: Any, **kwargs: Any) -> Callable:
        if args and callable(args[0]) and not kwargs:
            return args[0]
        return lambda fn: fn

    def update_generation(**kwargs: Any) -> None:
        return None

    def flush() -> None:
        return None


def tracing_enabled() -> bool:
    return _enabled
