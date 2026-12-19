"""Play Doktorvater in a browser.

    uv run python -m doktorvater.web                # serve on http://127.0.0.1:8765 and open a browser
    uv run python -m doktorvater.web --port 9000 --no-browser
    uv run python -m doktorvater.web --build dist   # write a static site (for GitHub Pages or any web host)

The page runs the engine itself, with Pyodide (Python compiled to WebAssembly),
loaded from a CDN on first visit; the server here only hands out files. The engine
archive is rebuilt on every page load, so a reload picks up edits to the engine or
the content.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import io
import shutil
import threading
import webbrowser
import zipfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent  # .../doktorvater (the package)
STATIC = Path(__file__).resolve().parent / "static"
ARCHIVE = "engine.zip"


def engine_archive() -> bytes:
    """The package as the page needs it: engine, content, the bridge and the sim (later bookmarks pre-run the
    world with a sim policy, 10 M11.4); no terminal UI."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(PACKAGE.rglob("*")):
            rel = p.relative_to(PACKAGE.parent)
            parts = rel.parts
            if not p.is_file() or "__pycache__" in parts or p.suffix not in (".py", ".yaml"):
                continue
            if len(parts) > 2 and parts[1] not in ("engine", "content", "web", "sim"):
                continue
            z.write(p, rel.as_posix())
    return buf.getvalue()


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (http.server's naming)
        if self.path.split("?")[0] == "/" + ARCHIVE:
            data = engine_archive()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format: str, *args) -> None:  # quiet
        pass


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for f in STATIC.iterdir():
        if f.is_file():
            shutil.copy2(f, out / f.name)
    (out / ARCHIVE).write_bytes(engine_archive())
    print(f"Wrote a static site to {out}. Serve that folder with any web server.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m doktorvater.web")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    ap.add_argument("--build", type=Path, metavar="DIR", help="write a static site to DIR instead of serving")
    args = ap.parse_args(argv)
    if args.build:
        build(args.build)
        return 0
    handler = functools.partial(Handler, directory=str(STATIC))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Doktorvater is running at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
