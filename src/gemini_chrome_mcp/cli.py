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
  gemini-chrome ask --file prompt.txt --new     # safest for long / non-English prompts on Windows
  gemini-chrome image "Generate an image: a frog prince by a well, watercolor, vertical 9:16" -o out --name p01
  gemini-chrome image "Same character as the reference, now sad" --ref out/p01.png -o out --name p02
  gemini-chrome ask "Hard proof question" --new --model pro --thinking high
  gemini-chrome models                          # what the model picker offers on this account
  gemini-chrome chats                           # recent conversations (title + URL)
  gemini-chrome chats "JEPA"                    # search all conversations
  gemini-chrome read https://gemini.google.com/app/xxxx -n 6
  gemini-chrome batch jobs.json -o out     # [{"name":"p01","prompt":"...","ref":["a.png"],"new":true}]
"""


ASCII = False


def _print(obj):
    print(json.dumps(obj, ensure_ascii=ASCII), flush=True)


def _decode(raw: bytes) -> str:
    """Decode piped text robustly: Windows consoles default to a legacy code page (e.g. cp950)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        import locale
        return raw.decode(locale.getpreferredencoding(False), errors="replace")


def _read_prompt(a) -> str:
    if getattr(a, "file", None):
        return _decode(Path(a.file).expanduser().read_bytes()).strip()
    if a.prompt == "-":
        text = _decode(sys.stdin.buffer.read()).strip()
        if "???" in text and not any(ord(ch) > 127 for ch in text):
            raise core.GeminiError("The piped prompt looks garbled ('???'): the shell dropped non-ASCII characters "
                                   "(PowerShell 5.1 does this). Pass the prompt as an argument or use --file.")
        return text
    if a.prompt is None:
        raise core.GeminiError("Give a prompt, '-' for stdin, or --file")
    return a.prompt


def main(argv=None):
    global ASCII
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="gemini-chrome", description="Use the Gemini web app from scripts and AI agents.",
                                 epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("--ascii", action="store_true", help="escape non-ASCII in the JSON output (for consoles that garble UTF-8)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c, h in (("login", "open the Chrome window to sign in"), ("status", "check sign-in"),
                 ("models", "list the models in Gemini's model picker"), ("probe", "list page elements (debugging)")):
        sub.add_parser(c, help=h)
    lc = sub.add_parser("chats", help="list recent conversations, or search all of them")
    lc.add_argument("query", nargs="?", help="search titles and contents")
    lc.add_argument("-n", "--limit", type=int, default=20)
    rc = sub.add_parser("read", help="read the last turns of a conversation")
    rc.add_argument("chat", help="conversation URL (or /app/<id>)")
    rc.add_argument("-n", "--last", type=int, default=10, help="number of turns (user + Gemini messages)")
    rc.add_argument("--max-chars", type=int, default=4000, help="cut each message to this length (0 = no limit)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--chat", help="continue this Gemini conversation URL")
    common.add_argument("--new", action="store_true", help="start a new conversation")
    common.add_argument("--timeout", type=int, default=300)
    common.add_argument("--model", "-m", help="model from the picker: name (e.g. auto, pro), or index from `models`")
    common.add_argument("--thinking", choices=["low", "medium", "high"], help="thinking level, if the model has one")
    q = sub.add_parser("ask", parents=[common], help="send a message, get the answer as Markdown")
    q.add_argument("prompt", nargs="?", help='text, or "-" to read from stdin')
    q.add_argument("--file", "-f", help="read the prompt from a UTF-8 text file (safest for long or non-English prompts)")
    q.add_argument("--attach", nargs="*", default=[], help="files to upload")
    q.add_argument("--save", help="write the answer to a file and print only its path")
    g = sub.add_parser("image", aliases=["img"], parents=[common], help="generate image(s) and download them")
    g.add_argument("prompt", nargs="?", help='text, or "-" to read from stdin')
    g.add_argument("--file", "-f", help="read the prompt from a UTF-8 text file")
    g.add_argument("-o", "--out", help=f"output folder (default {core.IMAGE_DIR})")
    g.add_argument("--name", help="file name without extension")
    g.add_argument("--ref", nargs="*", default=[], help="reference images")
    b = sub.add_parser("batch", help="run image jobs from a JSON file")
    b.add_argument("file")
    b.add_argument("-o", "--out")
    b.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args(argv)
    ASCII = a.ascii

    try:
        if a.cmd in ("ask", "image", "img"):
            a.prompt = _read_prompt(a)
        if a.cmd == "login":
            _print(core.login())
        elif a.cmd == "status":
            _print(core.status())
        elif a.cmd == "probe":
            _print(core.probe())
        elif a.cmd == "models":
            _print(core.models())
        elif a.cmd == "chats":
            _print(core.list_chats(a.query, a.limit))
        elif a.cmd == "read":
            _print(core.read_chat(a.chat, a.last, a.max_chars))
        elif a.cmd == "ask":
            _print(core.ask(a.prompt, a.chat, a.new, a.attach, a.save, a.timeout, a.model, a.thinking))
        elif a.cmd in ("image", "img"):
            _print(core.generate_image(a.prompt, a.out, a.name, a.chat, a.new or not a.chat, a.ref, a.timeout,
                                       a.model, a.thinking))
        elif a.cmd == "batch":
            for j in json.loads(Path(a.file).read_text(encoding="utf-8-sig")):
                try:
                    r = core.generate_image(j["prompt"], a.out, j.get("name"), j.get("chat"), j.get("new", True),
                                            j.get("ref", []), a.timeout)
                except core.GeminiError as e:
                    r = {"ok": False, "error": str(e)}
                _print({"name": j.get("name"), **r})
    except core.GeminiError as e:
        _print({"ok": False, "error": str(e)})
        sys.exit(1)
    except Exception as e:  # keep the one-JSON-line contract even on unexpected failures
        _print({"ok": False, "error": f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}",
                "hint": "If Gemini's page changed, run `gemini-chrome probe` and report it."})
        sys.exit(1)


if __name__ == "__main__":
    main()
