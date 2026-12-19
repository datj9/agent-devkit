"""Transports the backends talk through: a CLI runner (gh, glab) and an HTTP
client (Bitbucket REST). Both are injectable so tests never touch the network.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from typing import Any, Callable, Protocol

from .base import ForgeError, ForgeResponseError, parse_json_pages


class CliResult(Protocol):
    returncode: int
    stdout: str
    stderr: str


CliRunner = Callable[[list[str], "str | None"], CliResult]


def run_cli(args: list[str], input_text: str | None = None) -> CliResult:
    try:
        # No input -> /dev/null, never the caller's stdin: a CLI that reads stdin
        # would otherwise swallow a value piped to the devkit for a later call.
        if input_text is None:
            return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
        return subprocess.run(args, input=input_text, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise ForgeError(f"{args[0]} is not installed or not on PATH") from exc


def call_json_api(
    cli: CliRunner,
    base_args: list[str],
    method: str,
    endpoint: str,
    body: Any = None,
    paginate: bool = False,
) -> Any:
    """Run `<cli> api` and parse its JSON. Raises ForgeError on failure.

    The exit code is checked FIRST and on its own: a rejected call still prints
    a parseable JSON error body on stdout, so parsing alone reports success and
    a failed read turns into "no existing comments", which switches the
    read-before-write dedupe off.
    """
    args = [*base_args, "--method", method]
    if paginate:
        args.append("--paginate")
    body_path = None
    if body is not None:
        handle, body_path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(handle, "w") as body_file:
            json.dump(body, body_file)
        args += ["--header", "Content-Type: application/json", "--input", body_path]
    args.append(endpoint)
    try:
        done = cli(args, None)
    finally:
        if body_path:
            os.unlink(body_path)
    label = f"{base_args[0]} api {method} {endpoint.split('?')[0]}"
    if done.returncode != 0:
        detail = f"{(done.stderr or '').strip()[:200]} {(done.stdout or '').strip()[:200]}".strip()
        raise ForgeError(f"{label} exited {done.returncode}: {detail}")
    if not (done.stdout or "").strip():
        return None
    try:
        return parse_json_pages(done.stdout)
    except json.JSONDecodeError as exc:
        raise ForgeResponseError(f"{label} returned unparseable output: {done.stdout[:200]}") from exc


class UrlHttp:
    """Minimal JSON-over-HTTPS client with one fixed Authorization header."""

    def __init__(self, auth: Callable[[], str], timeout: float = 30.0) -> None:
        self._auth = auth
        self._timeout = timeout

    def request(self, method: str, url: str, body: Any = None, text: bool = False) -> Any:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Authorization", self._auth())
        request.add_header("Accept", "text/plain" if text else "application/json")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                payload = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise ForgeError(f"{method} {url.split('?')[0]} -> HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ForgeError(f"{method} {url.split('?')[0]} failed: {exc.reason}") from exc
        if text:
            return payload
        if not payload.strip():
            return None
        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ForgeResponseError(f"{method} {url.split('?')[0]} returned unparseable output") from exc
