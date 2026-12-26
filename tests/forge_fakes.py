"""Test doubles for the forge adapter transports. No network, no real CLIs.

FakeCli stands in for `gh` / `glab` (the `cli` callable a backend takes);
FakeHttp stands in for the Bitbucket REST client. Both log every call and
answer from a route table keyed by "METHOD endpoint" (exact first, then the
endpoint with its query string stripped).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Done:
    returncode: int
    stdout: str
    stderr: str = ""


def _flag_value(argv: list[str], *names: str) -> str | None:
    for name in names:
        if name in argv:
            return argv[argv.index(name) + 1]
    return None


_VALUE_FLAGS = {"--method", "-X", "--hostname", "--input", "--header", "-H", "-R", "--repo", "--env", "--body"}


def _positional(argv: list[str]) -> list[str]:
    out: list[str] = []
    skip = False
    for arg in argv:
        if skip:
            skip = False
            continue
        if arg in _VALUE_FLAGS:
            skip = True
            continue
        if arg.startswith("-"):
            continue
        out.append(arg)
    return out


@dataclass
class FakeCli:
    routes: dict[str, Any] = field(default_factory=dict)
    calls: list[dict[str, Any]] = field(default_factory=list)

    def __call__(self, args: list[str], input_text: str | None = None) -> Done:
        positional = _positional(args[1:])
        if positional[:1] == ["api"]:
            method = _flag_value(args, "--method", "-X") or "GET"
            endpoint = positional[1]
        else:  # e.g. gh secret set KEY
            method = " ".join(positional[:2]).upper()
            endpoint = positional[2] if len(positional) > 2 else ""
        body = None
        input_file = _flag_value(args, "--input")
        if input_file:
            with open(input_file) as handle:
                body = json.load(handle)
        call = {
            "method": method,
            "endpoint": endpoint,
            "body": body,
            "args": list(args),
            "input": input_text,
            "host": _flag_value(args, "--hostname"),
        }
        self.calls.append(call)
        response = self.routes.get(f"{method} {endpoint}")
        if response is None:
            response = self.routes.get(f"{method} {endpoint.split('?')[0]}")
        if callable(response):
            response = response(call)
        if response is None:
            return Done(1, "", f"no fake route for {method} {endpoint}")
        if isinstance(response, Done):
            return response
        return Done(0, response if isinstance(response, str) else json.dumps(response))

    def writes(self, method: str | None = None) -> list[dict[str, Any]]:
        return [c for c in self.calls if c["method"] != "GET" and (method is None or c["method"] == method)]


class HttpFail(Exception):
    pass


@dataclass
class FakeHttp:
    routes: dict[str, Any] = field(default_factory=dict)
    calls: list[dict[str, Any]] = field(default_factory=list)

    def request(self, method: str, url: str, body: Any = None, text: bool = False) -> Any:
        self.calls.append({"method": method, "url": url, "body": body, "text": text})
        path = url.split("://", 1)[-1].split("/", 1)[-1]
        response = self.routes.get(f"{method} {path}")
        if response is None:
            response = self.routes.get(f"{method} {path.split('?')[0]}")
        if callable(response):
            response = response(self.calls[-1])
        if isinstance(response, Exception):
            raise response
        if response is None:
            from forge.base import ForgeError

            raise ForgeError(f"404 no fake route for {method} {path}")
        return response

    def writes(self, method: str | None = None) -> list[dict[str, Any]]:
        return [c for c in self.calls if c["method"] != "GET" and (method is None or c["method"] == method)]


Route = Callable[[dict[str, Any]], Any]
