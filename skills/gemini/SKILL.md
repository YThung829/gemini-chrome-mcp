---
name: gemini
description: Talk to the user's Gemini (web app, their own Google account) without screenshots — ask Gemini questions, get a second opinion, have it review drafts or files, or generate images with Gemini (Nano Banana) and save them to disk, optionally with reference images for a consistent character. Use when the user says to ask/consult Gemini, let Claude and Gemini discuss, or generate images with Gemini.
---

# Gemini via gemini-chrome

Run the `gemini-chrome` CLI (from the gemini-chrome-mcp package). Each command drives the user's Gemini page in a dedicated Chrome window and prints **one JSON line**. Never take screenshots or drive the page with browser tools for this.

```bash
gemini-chrome status                                    # {"ready":true,"logged_in":true,...}
gemini-chrome ask "question" --new                      # {"ok","answer"(markdown),"chat_url","seconds"}
gemini-chrome ask "follow-up" --chat <chat_url>         # continue the same Gemini conversation
gemini-chrome ask "review this" --attach draft.pdf --save notes/review.md   # long answer -> file, prints path only
gemini-chrome ask --file prompt.txt --new              # long or non-English prompts: write a UTF-8 file first (most reliable on Windows)
gemini-chrome image "Generate an image: ..., vertical 9:16" -o <dir> --name p01      # {"ok","images":[path]}
gemini-chrome image "Same character as the reference, ..." --ref <dir>/p01.jpeg -o <dir> --name p02
gemini-chrome chats                                     # recent conversations: [{"title","url"}]
gemini-chrome chats "keyword"                           # search all conversations (title, snippet, date, url)
gemini-chrome read <chat_url> -n 6                      # last 6 messages of a conversation (to recall context)
gemini-chrome models                                    # models in the picker (label, sublabel, selected, available)
gemini-chrome ask "..." --chat <url> --model pro --thinking high   # pick model / thinking level (stays selected)
gemini-chrome batch jobs.json -o <dir>                  # [{"name","prompt","ref":[...]}] one JSON line per job
```

- To resume an earlier discussion, find it with `chats "keyword"`, skim it with `read`, then continue with `ask --chat`.
- Keep each project's `chat_url` (e.g. in a notes file) and pass `--chat` to stay in one thread; `--new` for unrelated topics.
- Images: begin with "Generate an image:" and give the aspect ratio. Files are saved at full size and never overwritten.
- Typical time: text 5–20 s, image 30–60 s. Parallel calls queue automatically.
- Treat Gemini's answers as another model's opinion; verify facts and citations.
- `ok:false` about sign-in → run `gemini-chrome login` and ask the user to sign in in that window. Never type credentials.
- If the page changed and something breaks, run `gemini-chrome probe` and report the output.
