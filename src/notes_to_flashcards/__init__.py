"""Turn markdown notes into flashcards."""

__version__ = "1.0.0"

from .parser import Card, ParseOptions, dedupe, parse_markdown  # noqa: E402

__all__ = ["Card", "ParseOptions", "dedupe", "parse_markdown", "__version__"]
