# gemini-chrome-mcp

**Use Gemini — chat and Nano Banana image generation — from Claude Code, Cursor or any MCP client, through your own Gemini web account in Chrome.**
No API key. No screenshots. One tool call returns one compact JSON result, so it costs your agent almost no tokens.

> **Unofficial.** Not affiliated with, endorsed by or sponsored by Google. "Gemini" is a trademark of Google LLC. See [Disclaimer](#disclaimer).

[中文說明](#中文說明)

## Why

| | Browser-driving MCPs (screenshots / page snapshots) | Reverse-engineered web APIs | **gemini-chrome-mcp** |
|---|---|---|---|
| Tokens per request | thousands (every step goes through the model) | low | **low — one call, one JSON line** |
| Waiting for image generation | the model polls and re-reads the page | — | **handled locally, costs nothing** |
| Needs an API key | no | no | **no** |
| How it talks to Gemini | real browser | private RPC format | **real browser, your real login** |
| Breaks when Google changes internals | sometimes | often | **only if the page structure changes; selectors are in one place** |

What you get:

- **Ask Gemini** anything and get the answer back as clean Markdown (headings, lists, tables, code).
- **Continue conversations**: every result includes a `chat_url`; pass it back to keep the context.
- **Find and read old conversations**: list recent chats, search all of them by keyword, and read the last messages of any chat — handy for picking up a discussion in a new agent session.
- **Choose the model and thinking level** from Gemini's model picker per request.
- **Attach files** (PDFs, images) for review or analysis.
- **Generate images** with Gemini and save them **at full resolution** (e.g. 1512×2688), with **reference images** to keep a character or style consistent across a series.
- **Safe for parallel agents**: calls from several sessions are queued automatically.
- **Never overwrites files**.

## How it works

```
your agent ──one tool call──▶ gemini-chrome-mcp (runs on your machine)
                               ├─ starts / reuses a dedicated Chrome window (its own profile, you sign in once)
                               ├─ types the prompt into gemini.google.com and sends it (Chrome DevTools Protocol)
                               ├─ waits locally until Gemini is done (no model involved, no tokens)
                               └─ reads the answer from the page / downloads the full-size image
your agent ◀──one JSON line── {"answer": "...", "images": ["/path/img.png"], "chat_url": "..."}
```

The MCP server is a local program started by your MCP client. Nothing is hosted, and your account, prompts and images never pass through any third party.

## Requirements

- Google Chrome
- Python 3.10+ (or [uv](https://docs.astral.sh/uv/))
- A Google account with access to Gemini

## Install

### Claude Code

```bash
claude mcp add gemini-chrome -- uvx --from git+https://github.com/YThung829/gemini-chrome-mcp gemini-chrome-mcp
```

### Claude Desktop, Cursor, Cline, Windsurf … (JSON config)

```json
{
  "mcpServers": {
    "gemini-chrome": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/YThung829/gemini-chrome-mcp", "gemini-chrome-mcp"]
    }
  }
}
```

### With pip

```bash
pip install git+https://github.com/YThung829/gemini-chrome-mcp
```

This installs two commands: `gemini-chrome-mcp` (the MCP server) and `gemini-chrome` (a CLI).

### First run: sign in once

Ask your agent to call `gemini_login`, or run `gemini-chrome login`. A Chrome window opens on Gemini — sign in to your Google account there. The login is kept in a separate Chrome profile (`~/.gemini-chrome-mcp/chrome-profile`), apart from your everyday Chrome. You can close the window at any time; it reopens, still signed in, on the next call.

## Tools

| Tool | What it does |
|---|---|
| `gemini_ask(prompt, chat_url?, new_chat?, attachments?, save_to?, model?, thinking?, timeout?)` | Send a message, get the answer as Markdown. `save_to` writes long answers to a file and returns only the path. |
| `gemini_generate_image(prompt, output_dir?, name?, chat_url?, new_chat?, reference_images?, model?, timeout?)` | Generate image(s) and save them at full size; returns file paths. |
| `gemini_list_chats(query?, limit?)` | Recent conversations (title + `chat_url`), or a keyword search across all conversations (with snippet and date). |
| `gemini_read_chat(chat_url, last?, max_chars?)` | The last messages of a conversation (user and Gemini), each cut to `max_chars`. |
| `gemini_models()` | The models in Gemini's picker for your account: label, sublabel, selected, available on your plan. |
| `gemini_status()` | Is the window open, signed in and ready? |
| `gemini_login()` | Open the window so the user can sign in. |

`model` matches the picker by name (any part of the label or sublabel, e.g. `"auto"`, `"pro"`) or by index from `gemini_models`. `thinking` is `low`, `medium` or `high` where the model offers it. Like a manual choice in the web UI, the selection stays in effect for later requests.

Example results:

```json
{"ok": true, "seconds": 8, "chat_url": "https://gemini.google.com/app/45bb…", "answer": "- **Global context**: …"}
{"ok": true, "images": ["/home/me/out/p01.jpeg"], "text": "", "seconds": 34, "chat_url": "https://gemini.google.com/app/56a7…"}
```

Tips:

- Start image prompts with "Generate an image:" and state the aspect ratio ("vertical 9:16").
- For a consistent character across a series, generate the first image, then pass it as `reference_images` for the next ones.
- Typical times: text 5–20 s, image 30–60 s.

## CLI

Every command prints exactly one JSON line, so it also works from shell scripts or agents without MCP.

```bash
gemini-chrome status
gemini-chrome ask "Summarise self-attention in 3 bullets" --new
gemini-chrome ask "Follow-up question" --chat https://gemini.google.com/app/xxxx
gemini-chrome ask "Review this draft" --attach draft.pdf --save review.md
echo "a very long prompt" | gemini-chrome ask - --new
gemini-chrome ask --file prompt.txt --new   # safest for long or non-English prompts
gemini-chrome image "Generate an image: a frog prince by a well, watercolor, vertical 9:16" -o out --name p01
gemini-chrome image "The same character as the reference, now crying" --ref out/p01.jpeg -o out --name p02
gemini-chrome ask "A hard question" --new --model pro --thinking high
gemini-chrome models                   # what the model picker offers on your account
gemini-chrome chats                    # recent conversations
gemini-chrome chats "attention"        # search all conversations
gemini-chrome read https://gemini.google.com/app/xxxx -n 6
gemini-chrome batch jobs.json -o out   # [{"name": "p01", "prompt": "...", "ref": ["a.png"]}]
gemini-chrome probe                    # debugging: what the tool can see on the page
```

### Claude Code skill (optional)

If you prefer a skill to an MCP server, copy [`skills/gemini/SKILL.md`](skills/gemini/SKILL.md) to `~/.claude/skills/gemini/SKILL.md`. Claude Code then uses the CLI whenever you say "ask Gemini" or "generate this with Gemini".

## Configuration

| Environment variable | Default | Meaning |
|---|---|---|
| `GEMINI_CHROME_HOME` | `~/.gemini-chrome-mcp` | Chrome profile, default image folder, queue lock |
| `GEMINI_CHROME_PATH` | auto-detected | Path to the Chrome executable |
| `GEMINI_CHROME_PORT` | `9333` | Chrome remote-debugging port (bound to 127.0.0.1) |

## Troubleshooting

- **`not signed in or page not loaded`**: run `gemini-chrome login` and sign in in the window.
- **Something stopped working after a Gemini update**: run `gemini-chrome probe`, then adjust the `SEL_*` selectors at the top of [`core.py`](src/gemini_chrome_mcp/core.py). Issues and pull requests are welcome.
- **Garbled non-English prompts on Windows**: piped text is decoded as UTF-8 first, but PowerShell 5.1 drops non-ASCII characters before they reach the tool (you get an explicit error). Pass the prompt as an argument or with `--file prompt.txt` (UTF-8, UTF-16 or BOM all work). If your console garbles the *output*, add `--ascii`. MCP clients are not affected.
- **The interface language**: selectors cover English, Traditional/Simplified Chinese and Japanese. Others may need an extra label in `core.py`.

## Security notes

- The dedicated Chrome profile holds your Google session. Keep `~/.gemini-chrome-mcp` private and never commit it.
- The debugging port listens on `127.0.0.1` only, but any program on your machine could connect to it while the window is open. Close the window when you don't need it.
- The tool never handles your password: you sign in yourself in the window.

## Disclaimer

This is an independent, unofficial project for personal use. It automates the Gemini web interface in your own browser with your own account. Automated use may conflict with Google's Terms of Service; **you are responsible for how you use it, and your account could be rate-limited or restricted.** Keep usage moderate and personal. If you need a supported, programmatic interface, use the official [Gemini API](https://ai.google.dev/). Images generated by Gemini may carry Google's SynthID watermark. Provided as-is, without warranty (see [LICENSE](LICENSE)).

---

## 中文說明

讓 Claude Code、Cursor 等支援 MCP 的 AI 工具，透過**你自己 Chrome 裡登入的 Gemini 網頁版**來問問題和生圖（Nano Banana）。

- **不用 API 金鑰**，用你自己的網頁版額度。
- **不截圖、很省 token**：一次呼叫只回一行 JSON；等待 Gemini 生成的過程在本機完成，不花 token。
- **原尺寸圖片下載**，支援**參考圖**，讓角色在一系列圖片裡保持一致。
- **延續對話**：結果裡的 `chat_url` 傳回去，就會接著同一個 Gemini 對話。也可以附 PDF 或圖片請 Gemini 審閱。
- **找舊對話、讀對話內容**：列出最近的對話、用關鍵字搜尋全部對話，或讀出某個對話最近幾則問答，方便在新的 session 接續之前的討論。
- **選模型與思考程度**：每次呼叫可以指定 Gemini 模型挑選器裡的模型，以及低／中／高思考程度。
- **多個 session 同時呼叫會自動排隊**；**不會覆蓋既有檔案**。

**安裝**（Claude Code）：

```bash
claude mcp add gemini-chrome -- uvx --from git+https://github.com/YThung829/gemini-chrome-mcp gemini-chrome-mcp
```

第一次使用時呼叫 `gemini_login`（或執行 `gemini-chrome login`），在跳出來的 Chrome 視窗裡登入 Google，只需要登入一次。這個視窗使用獨立的設定檔，不會影響你平常用的 Chrome。

**注意**：本專案為非官方工具，與 Google 無關。以程式自動操作 Gemini 網頁可能不符合 Google 服務條款，請適度、僅限個人使用，風險自負；需要正式支援的用法請使用官方 Gemini API。

## License

[MIT](LICENSE)
