"""The theme system: everything visual derives from theme/tokens.toml.

The web client reads the same tokens from web/src/styles/tokens.css and
web/src/lib/tokens.ts: after a palette change run tools/sync_theme.py."""

from __future__ import annotations

from . import loader
from .loader import (  # noqa: F401  (re-exported public API)
    DEFAULT_THEME,
    ENV_THEME,
    active_theme,
    available_themes,
    contrast,
    font_faces,
    tokens,
)

def tok(path: str, theme: str | None = None) -> str:
    """One design token by dotted path: tok("accent"), tok("tier.good")."""
    return loader.token(path, theme)
