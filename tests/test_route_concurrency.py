"""Guard against route handlers that block the event loop.

An ``async def`` handler runs on the event loop itself. If it never awaits,
every synchronous call inside it (Supabase, PyMuPDF, file IO) freezes the
whole server until it returns. Plain ``def`` handlers run in FastAPI's thread
pool instead, so one slow call only holds one thread.
"""

import ast
from pathlib import Path

ROUTES = Path(__file__).resolve().parent.parent / "app" / "routes"


def test_async_route_handlers_actually_await():
    offenders = []
    for path in sorted(ROUTES.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.AsyncFunctionDef):
                continue
            is_route = any(
                isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                and d.func.attr in {"get", "post", "put", "patch", "delete", "api_route"}
                for d in node.decorator_list
            )
            awaits = any(isinstance(n, (ast.Await, ast.AsyncFor, ast.AsyncWith)) for n in ast.walk(node))
            # rate_limit wraps the handler in its own coroutine and awaits it.
            wrapped = any("rate_limit" in ast.unparse(d) for d in node.decorator_list)
            if is_route and not awaits and not wrapped:
                offenders.append(f"{path.name}:{node.lineno} {node.name}")
    assert not offenders, "Use plain def for handlers that never await:\n" + "\n".join(offenders)


def test_signed_cover_urls_are_reused(monkeypatch):
    from app.routes import library
    from app.services.asset_service import AssetService

    calls = []

    def sign(self, book):
        calls.append(book["id"])
        return f"https://storage.example/{book['id']}.jpg?token=x"

    monkeypatch.setattr(AssetService, "signed_cover_url", sign)
    monkeypatch.setattr(library, "_cover_urls", {})
    book = {"id": "the-fall-camus"}
    first = library._cached_cover_url(book)
    second = library._cached_cover_url(book)
    assert first == second and calls == ["the-fall-camus"]
