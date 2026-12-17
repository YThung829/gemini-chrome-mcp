"""Command line: every command prints exactly one JSON line (batch: one per job)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, core

EXAMPLES = """examples:
  gemini-chrome login
  gemini-chrome status
  gemini-chrome ask "Summarise self-attention in 3 bullets" --new
  gemini-chrome ask "Follow-up question" --chat https://gemini.google.com/app/xxxx
  gemini-chrome ask "Review this draft" --attach draft.pdf --save review.md
  echo "long prompt" | gemini-chrome ask - --new
  gemini-chrome image "Generate an image: a frog prince by a well, watercolor, vertical 9:16" -o out --name p01
  gemini-chrome image "Same character as the reference, now sad" --ref out/p01.png -o out --name p02
  gemini-chrome batch jobs.json -o out     # [{"name":"p01","prompt":"...","ref":["a.png"],"new":true}]
"""


def _print(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="gemini-chrome", description="Use the Gemini web app from scripts and AI agents.",
                                 epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c, h in (("login", "open the Chrome window to sign in"), ("status", "check sign-in"),
                 ("probe", "list page elements (debugging)")):
        sub.add_parser(c, help=h)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--chat", help="continue this Gemini conversation URL")
    common.add_argument("--new", action="store_true", help="start a new conversation")
    common.add_argument("--timeout", type=int, default=300)
    q = sub.add_parser("ask", parents=[common], help="send a message, get the answer as Markdown")
    q.add_argument("prompt", help='text, or "-" to read from stdin')
    q.add_argument("--attach", nargs="*", default=[], help="files to upload")
    q.add_argument("--save", help="write the answer to a file and print only its path")
    g = sub.add_parser("image", aliases=["img"], parents=[common], help="generate image(s) and download them")
    g.add_argument("prompt", help='text, or "-" to read from stdin')
    g.add_argument("-o", "--out", help=f"output folder (default {core.IMAGE_DIR})")
    g.add_argument("--name", help="file name without extension")
    g.add_argument("--ref", nargs="*", default=[], help="reference images")
    b = sub.add_parser("batch", help="run image jobs from a JSON file")
    b.add_argument("file")
    b.add_argument("-o", "--out")
    b.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args(argv)
    if getattr(a, "prompt", None) == "-":
        a.prompt = sys.stdin.read()

    try:
        if a.cmd == "login":
            _print(core.login())
        elif a.cmd == "status":
            _print(core.status())
        elif a.cmd == "probe":
            _print(core.probe())
        elif a.cmd == "ask":
            _print(core.ask(a.prompt, a.chat, a.new, a.attach, a.save, a.timeout))
        elif a.cmd in ("image", "img"):
            _print(core.generate_image(a.prompt, a.out, a.name, a.chat, a.new or not a.chat, a.ref, a.timeout))
        elif a.cmd == "batch":
            for j in json.loads(Path(a.file).read_text(encoding="utf-8")):
                try:
                    r = core.generate_image(j["prompt"], a.out, j.get("name"), j.get("chat"), j.get("new", True),
                                            j.get("ref", []), a.timeout)
                except core.GeminiError as e:
                    r = {"ok": False, "error": str(e)}
                _print({"name": j.get("name"), **r})
    except core.GeminiError as e:
        _print({"ok": False, "error": str(e)})
        sys.exit(1)


if __name__ == "__main__":
    main()
