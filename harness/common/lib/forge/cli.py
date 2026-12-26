#!/usr/bin/env python3
"""devkit forge CLI - the shell-facing side of the forge adapter.

The forge is taken from the PR URL when one is given, else from
.devkit/config.json / the origin remote (see devkit_config.py).

  remote                                   forge, host, repo of this checkout
  meta PR_URL                              PR metadata as JSON
  threads PR_URL                           comment threads as JSON
  comment PR_URL BODY                      post one general PR comment
  post-inline PR_URL FILE LINE BODY        one diff-anchored comment, write-once
  reply PR_URL THREAD_ID BODY MODE         reply write-once; MODE resolve|reopen|keep
  create-issue --title T --body-file F [--label L ...]
                                           file an issue where `tracker` says
  ci-var list KEY                          scopes holding KEY (never values)
  ci-var set KEY --scope S [--masked]      create or update; VALUE read from stdin
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

if __package__ in (None, ""):
    # Run as `python3 <lib>/forge/cli.py`: make <lib> importable.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forge import forge_for_repo, get_forge, parse_pr_url  # noqa: E402
from forge.base import ForgeError  # noqa: E402
from forge.issues import create_issue  # noqa: E402
from forge.ops import post_inline_once, reply_once  # noqa: E402


def _pr(url: str):
    ref = parse_pr_url(url)
    return get_forge(ref.forge, ref.host), ref


def cmd_remote(args: argparse.Namespace) -> int:
    _, repo, _ = forge_for_repo()
    print(f"{repo.forge}\t{repo.host}\t{repo.repo}")
    return 0


def cmd_meta(args: argparse.Namespace) -> int:
    backend, ref = _pr(args.pr_url)
    print(json.dumps(asdict(backend.pr_meta(ref)), indent=2))
    return 0


def cmd_threads(args: argparse.Namespace) -> int:
    backend, ref = _pr(args.pr_url)
    print(json.dumps([asdict(t) for t in backend.list_threads(ref)], indent=2))
    return 0


def cmd_comment(args: argparse.Namespace) -> int:
    backend, ref = _pr(args.pr_url)
    backend.post_comment(ref, args.body)
    print("OK    comment posted")
    return 0


def cmd_post_inline(args: argparse.Namespace) -> int:
    backend, ref = _pr(args.pr_url)
    return post_inline_once(backend, ref, args.file, args.line, args.body)


def cmd_reply(args: argparse.Namespace) -> int:
    backend, ref = _pr(args.pr_url)
    return reply_once(backend, ref, args.thread_id, args.body, args.mode)


def cmd_create_issue(args: argparse.Namespace) -> int:
    backend, repo, config = forge_for_repo()
    body = Path(args.body_file).read_text() if args.body_file else (args.body or "")
    print(create_issue(config, backend, repo, args.title, body, args.label or []))
    return 0


def cmd_ci_var(args: argparse.Namespace) -> int:
    backend, repo, _ = forge_for_repo()
    existing = backend.ci_variables(repo, args.key)
    if args.action == "list":
        for scope, record in sorted(existing.items()):
            print(f"{scope}\t{'masked' if record.get('masked') else 'plain'}")
        return 0
    value = sys.stdin.read()
    if value.endswith("\n"):
        value = value[:-1]
    current = existing.get(args.scope)
    if current is None:
        backend.ci_create(repo, args.key, value, args.scope, {"masked": args.masked})
    else:
        backend.ci_update(repo, args.key, args.scope, value, masked=bool(current.get("masked") or args.masked))
    print(f"OK    {args.key} set in scope {args.scope} ({backend.name})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("remote").set_defaults(handler=cmd_remote)
    for name, handler in (("meta", cmd_meta), ("threads", cmd_threads)):
        cmd = sub.add_parser(name)
        cmd.add_argument("pr_url")
        cmd.set_defaults(handler=handler)
    comment = sub.add_parser("comment")
    comment.add_argument("pr_url")
    comment.add_argument("body")
    comment.set_defaults(handler=cmd_comment)
    inline = sub.add_parser("post-inline")
    inline.add_argument("pr_url")
    inline.add_argument("file")
    inline.add_argument("line", type=int)
    inline.add_argument("body")
    inline.set_defaults(handler=cmd_post_inline)
    reply = sub.add_parser("reply")
    reply.add_argument("pr_url")
    reply.add_argument("thread_id")
    reply.add_argument("body")
    reply.add_argument("mode")
    reply.set_defaults(handler=cmd_reply)
    issue = sub.add_parser("create-issue")
    issue.add_argument("--title", required=True)
    issue.add_argument("--body")
    issue.add_argument("--body-file")
    issue.add_argument("--label", action="append")
    issue.set_defaults(handler=cmd_create_issue)
    ci_var = sub.add_parser("ci-var")
    ci_var.add_argument("action", choices=["list", "set"])
    ci_var.add_argument("key")
    ci_var.add_argument("--scope", default="*")
    ci_var.add_argument("--masked", action="store_true")
    ci_var.set_defaults(handler=cmd_ci_var)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except ForgeError as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
