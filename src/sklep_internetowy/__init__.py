"""Sklep internetowy (mini e-commerce), projekt zaliczeniowy, temat 5.10."""


def main() -> None:
    """Punkt wejścia polecenia ``uv run sklep-internetowy``."""
    from .cli import main as uruchom

    raise SystemExit(uruchom())
