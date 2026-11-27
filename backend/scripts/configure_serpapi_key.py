"""Install a SerpApi key without putting it in shell history or terminal output."""

import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import secrets
import sys
import time
from urllib.parse import parse_qs

from dotenv import dotenv_values, set_key


def install(key):
    paths = [
        Path(__file__).resolve().parents[1] / ".env",
        Path.home() / "Library/Application Support/herewego/backend/.env",
    ]
    if any(not path.is_file() or path.is_symlink() for path in paths):
        raise ValueError(
            "A backend settings file is missing or is a symlink; nothing changed."
        )
    if not re.fullmatch(r"[a-fA-F0-9]{64}", key):
        raise ValueError(
            "The value does not match the expected SerpApi key format; nothing changed."
        )
    for path in paths:
        set_key(path, "HEREWEGO_SERPAPI_API_KEY", key)
        set_key(path, "HEREWEGO_HOTEL_RATES_SOURCE", "serpapi")
        path.chmod(0o600)
        if dotenv_values(path).get("HEREWEGO_SERPAPI_API_KEY") != key:
            raise ValueError("Settings verification failed. No key was printed.")
    print(
        "SerpApi key saved in both private backend settings files. Key not displayed."
    )


def browser_setup():
    """One-use, loopback-only form; never part of the application's public API."""
    path = "/setup/" + secrets.token_urlsafe(32)
    finished = False

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, status, body):
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; form-action 'self'; frame-ancestors 'none'",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body.encode())

        def do_GET(self):
            if self.path != path:
                return self.respond(404, "Not found")
            self.respond(
                200,
                "<!doctype html><title>herewego private setup</title>"
                '<h1>herewego backend setup</h1><form method="post">'
                '<label>SerpApi API key <input type="password" name="key" autocomplete="off" required></label>'
                '<button type="submit">Save privately</button></form>',
            )

        def do_POST(self):
            nonlocal finished
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if self.path != path or self.headers.get("Origin") != origin:
                return self.respond(403, "Not allowed")
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 256:
                    return self.respond(400, "Invalid input")
                values = parse_qs(self.rfile.read(size).decode())
                if len(values.get("key", [])) != 1:
                    return self.respond(400, "Invalid input")
                install(values["key"][0].strip())
            except (ValueError, OSError):
                return self.respond(
                    400, "Key was not saved. Check the local settings and key format."
                )
            finished = True
            self.respond(
                200,
                "<!doctype html><title>Setup complete</title><h1>Key saved privately</h1>"
                "<p>Both backend settings files are configured. This temporary setup form is now closed.</p>",
            )

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.timeout = 2
        print(f"Open locally: http://127.0.0.1:{server.server_port}{path}", flush=True)
        deadline = time.monotonic() + 180
        while not finished and time.monotonic() < deadline:
            server.handle_request()
        if not finished:
            raise SystemExit("Setup timed out; no key was saved.")


def main():
    if sys.argv[1:] == ["--browser"]:
        return browser_setup()
    if not sys.stdin.isatty():
        raise SystemExit(
            "Run this helper in an interactive terminal with hidden input."
        )
    install(getpass.getpass("SerpApi key (hidden input): ").strip())


if __name__ == "__main__":
    main()
