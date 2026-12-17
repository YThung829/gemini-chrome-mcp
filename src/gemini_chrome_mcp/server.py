"""MCP server (stdio): exposes Gemini web chat and image generation as tools."""
from __future__ import annotations

import json

import anyio

from . import core

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

INSTRUCTIONS = (
    "Talk to the user's own Gemini (gemini.google.com) through a dedicated Chrome window. "
    "Each call returns a compact JSON result; no screenshots are involved. "
    "Keep the returned chat_url and pass it back to continue the same Gemini conversation. "
    "If a call reports that Gemini is not signed in, call gemini_login and ask the user to sign in "
    "in the window that opens — never type credentials yourself."
)

mcp = _Server("gemini-chrome", instructions=INSTRUCTIONS)


async def _run(fn, *args) -> str:
    try:
        res = await anyio.to_thread.run_sync(fn, *args)  # Playwright's sync API must stay off the event loop
    except core.GeminiError as e:
        res = {"ok": False, "error": str(e)}
    except Exception as e:  # never crash the server; report it compactly
        res = {"ok": False, "error": f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"}
    return json.dumps(res, ensure_ascii=False, separators=(",", ":"))  # compact: fewer tokens


@mcp.tool()
async def gemini_status() -> str:
    """Check whether the Gemini window is open, signed in and ready."""
    return await _run(core.status)


@mcp.tool()
async def gemini_login() -> str:
    """Open the dedicated Chrome window on Gemini so the user can sign in (one time)."""
    return await _run(core.login)


@mcp.tool()
async def gemini_ask(prompt: str, chat_url: str | None = None, new_chat: bool = False,
                     attachments: list[str] | None = None, save_to: str | None = None,
                     model: str | None = None, thinking: str | None = None, timeout: int = 300) -> str:
    """Send a message to Gemini and return its answer as Markdown.

    chat_url: continue an earlier conversation (use the chat_url from a previous result).
    new_chat: start a fresh conversation. attachments: local file paths to upload (PDF, images...).
    save_to: write the answer to this file and return only its path (saves tokens for long answers).
    model: pick a model from Gemini's picker by name or index (see gemini_models); "auto" = automatic.
    thinking: "low" | "medium" | "high", if the selected model supports it. The choice stays selected afterwards.
    """
    return await _run(lambda: core.ask(prompt, chat_url, new_chat, attachments or [], save_to, timeout, model, thinking))


@mcp.tool()
async def gemini_generate_image(prompt: str, output_dir: str | None = None, name: str | None = None,
                                chat_url: str | None = None, new_chat: bool = True,
                                reference_images: list[str] | None = None, model: str | None = None,
                                timeout: int = 300) -> str:
    """Generate image(s) with Gemini (Nano Banana) and save them at full size; returns file paths.

    Tip: begin the prompt with "Generate an image:" and state the aspect ratio (e.g. "vertical 9:16").
    reference_images: local images to keep a character or style consistent.
    Existing files are never overwritten.
    """
    return await _run(lambda: core.generate_image(prompt, output_dir, name, chat_url, new_chat,
                                                  reference_images or [], timeout, model))


@mcp.tool()
async def gemini_list_chats(query: str | None = None, limit: int = 20) -> str:
    """List recent Gemini conversations (title + chat_url), or search all conversations by keyword.

    Use the returned chat_url with gemini_read_chat or gemini_ask to pick up an old discussion.
    """
    return await _run(lambda: core.list_chats(query, limit))


@mcp.tool()
async def gemini_read_chat(chat_url: str, last: int = 10, max_chars: int = 4000) -> str:
    """Read the last `last` messages (user and Gemini turns) of a conversation as text/Markdown.

    max_chars cuts each message to keep the result small (0 = no limit).
    """
    return await _run(lambda: core.read_chat(chat_url, last, max_chars))


@mcp.tool()
async def gemini_models() -> str:
    """List the models in Gemini's model picker for this account (name, description, selected, available)."""
    return await _run(core.models)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
