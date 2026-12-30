"""Write docs/API.md from the running code, so the list can never drift from it.

Usage: python -m app.write_api_docs
"""

from pathlib import Path

from app.main import app

ROOT = Path(__file__).resolve().parents[2]


def _permissions(route) -> str:
    """The permissions a route demands, read from its dependencies."""
    found, waiting = set(), [route.dependant]
    while waiting:
        item = waiting.pop()
        waiting += item.dependencies
        for cell in getattr(item.call, "__closure__", None) or ():
            values = cell.cell_contents if isinstance(cell.cell_contents, (tuple, list, set)) else (
                cell.cell_contents,)
            found |= {v.value for v in values if type(v).__name__ == "Permission"}
    return ", ".join(sorted(found))


def _routes():
    """Every route, including those FastAPI keeps inside an included router."""
    for item in app.routes:
        nested = getattr(item, "effective_route_contexts", None)
        yield from nested() if nested else [item]


def main() -> None:
    rows = {}
    for route in _routes():
        if not getattr(route, "path", "").startswith("/api/") or not getattr(
                route, "dependant", None):
            continue
        methods = sorted(getattr(route, "methods", None) or {"WebSocket"})
        text = (route.endpoint.__doc__ or route.name.replace("_", " ").capitalize()).strip()
        for method in methods:
            rows[route.path, method] = (
                f"| `{method}` | `{route.path}` | {text.splitlines()[0]} | "
                f"{_permissions(route) or 'see note'} |"
            )
    lines = [
        "# API endpoints", "",
        "Written by `python -m app.write_api_docs`. While the backend runs in development, the "
        "full request and response shapes are at http://localhost:8000/api/docs.", "",
        "Every endpoint except sign-in needs a signed-in officer. The last column names the "
        "permission the server checks on each request. **see note**: any signed-in officer, or the "
        "endpoint checks access itself (sign-in, sign-out and the live WebSocket, which checks the "
        "sign-in and both monitoring permissions again before every message).", "",
        "| Method | Path | What it does | Permission |", "|---|---|---|---|",
        *(rows[key] for key in sorted(rows)), "",
    ]
    (ROOT / "docs" / "API.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"{len(rows)} endpoints written to docs/API.md")


if __name__ == "__main__":
    main()
