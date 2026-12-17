# gemini-chrome-mcp

[English](README.md) | **繁體中文**

**讓 Claude Code、Cursor 或任何支援 MCP 的 AI 工具，透過你自己 Chrome 裡登入的 Gemini 網頁版，使用 Gemini 對話和 Nano Banana 生圖。**
不需要 API 金鑰，不截圖。每次呼叫只回傳一行精簡的 JSON，幾乎不花 AI 工具的 token。

> **非官方工具。** 本專案與 Google 無關，未經 Google 認可或贊助。「Gemini」是 Google LLC 的商標。請參閱[免責聲明](#免責聲明)。

## 為什麼用它

| | 操作瀏覽器的 MCP（截圖或頁面快照） | 逆向工程的網頁 API | **gemini-chrome-mcp** |
|---|---|---|---|
| 每次請求的 token | 數千（每一步都要經過模型） | 低 | **低：一次呼叫、一行 JSON** |
| 等待生圖完成 | 模型要反覆檢查、重讀頁面 | — | **在本機等待，不花 token** |
| 需要 API 金鑰 | 不需要 | 不需要 | **不需要** |
| 怎麼跟 Gemini 溝通 | 真的瀏覽器 | 模擬私有的通訊格式 | **真的瀏覽器、你真實的登入** |
| Google 改內部實作時會不會壞 | 有時會 | 常常會 | **只有頁面結構改變時才需要調整，選擇器集中在一處** |

功能：

- **問 Gemini 任何問題**，回答會轉成乾淨的 Markdown（標題、清單、表格、程式碼都保留）。
- **延續對話**：每個結果都附 `chat_url`，傳回去就會接著同一個對話，保留上下文。
- **找舊對話、讀對話內容**：列出最近的對話、用關鍵字搜尋所有對話，或讀出任何一個對話最近幾則訊息。在新的 AI session 接續之前的討論很方便。
- **選模型與思考程度**：每次請求都可以指定 Gemini 模型挑選器裡的模型。
- **附加檔案**（PDF、圖片）請 Gemini 審閱或分析。
- **生圖**並**以原尺寸存檔**（例如 1512×2688），支援**參考圖**，讓角色或風格在一系列圖片裡保持一致。
- **適合多個 AI 同時使用**：多個 session 的呼叫會自動排隊。
- **絕不覆蓋既有檔案**。

## 運作方式

```
你的 AI 工具 ──一次工具呼叫──▶ gemini-chrome-mcp（在你的電腦上執行）
                                ├─ 開啟或沿用一個專用的 Chrome 視窗（獨立設定檔，只需登入一次）
                                ├─ 在 gemini.google.com 輸入 prompt 並送出（Chrome DevTools Protocol）
                                ├─ 在本機等待 Gemini 完成（不經過模型、不花 token）
                                └─ 從頁面讀出回答，或下載原尺寸圖片
你的 AI 工具 ◀──一行 JSON── {"answer": "...", "images": ["/path/img.png"], "chat_url": "..."}
```

MCP server 是由你的 MCP 用戶端在本機啟動的程式。沒有任何架在雲端的服務，你的帳號、prompt 和圖片都不會經過任何第三方。

## 需求

- Google Chrome
- Python 3.10 以上（或 [uv](https://docs.astral.sh/uv/)）
- 可以使用 Gemini 的 Google 帳號

## 安裝

### Claude Code

```bash
claude mcp add gemini-chrome -- uvx --from git+https://github.com/YThung829/gemini-chrome-mcp gemini-chrome-mcp
```

### Claude Desktop、Cursor、Cline、Windsurf 等（JSON 設定）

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

### 用 pip

```bash
pip install git+https://github.com/YThung829/gemini-chrome-mcp
```

會安裝兩個指令：`gemini-chrome-mcp`（MCP server）和 `gemini-chrome`（指令工具）。

### 第一次使用：登入一次

請 AI 呼叫 `gemini_login`，或執行 `gemini-chrome login`。會開啟一個顯示 Gemini 的 Chrome 視窗，請在裡面登入你的 Google 帳號。登入狀態存在獨立的 Chrome 設定檔（`~/.gemini-chrome-mcp/chrome-profile`），跟你平常用的 Chrome 分開。這個視窗隨時可以關掉，下次呼叫時會自動重新開啟，而且還是登入狀態。

## 工具

| 工具 | 功能 |
|---|---|
| `gemini_ask(prompt, chat_url?, new_chat?, attachments?, save_to?, model?, thinking?, timeout?)` | 送出訊息，取回 Markdown 格式的回答。`save_to` 會把長回答存成檔案，只回傳路徑。 |
| `gemini_generate_image(prompt, output_dir?, name?, chat_url?, new_chat?, reference_images?, model?, timeout?)` | 生成圖片並以原尺寸存檔，回傳檔案路徑。 |
| `gemini_list_chats(query?, limit?)` | 最近的對話（標題＋`chat_url`），或用關鍵字搜尋所有對話（附內文片段和日期）。 |
| `gemini_read_chat(chat_url, last?, max_chars?)` | 讀出某個對話最近幾則訊息（使用者和 Gemini），每則限制在 `max_chars` 字以內。 |
| `gemini_models()` | 你帳號的模型挑選器裡有哪些模型：名稱、說明、是否已選用、你的方案能不能用。 |
| `gemini_status()` | 視窗是否已開啟、已登入、可以使用？ |
| `gemini_login()` | 開啟視窗讓使用者登入。 |

`model` 可以用名稱的任何一部分比對（例如 `"auto"`、`"pro"`），也可以用 `gemini_models` 列出的編號。`thinking` 可以是 `low`、`medium` 或 `high`（模型有這個設定時才有效）。就像在網頁上手動選擇一樣，選了之後後續的請求會一直沿用。

回傳範例：

```json
{"ok": true, "seconds": 8, "chat_url": "https://gemini.google.com/app/45bb…", "answer": "- **全局關聯計算**：…"}
{"ok": true, "images": ["/home/me/out/p01.jpeg"], "text": "", "seconds": 34, "chat_url": "https://gemini.google.com/app/56a7…"}
```

小技巧：

- 生圖的 prompt 用「生成一張圖片：」開頭，並寫明比例（例如「直式 9:16」）。
- 要讓一系列圖片的角色一致，先生成第一張，之後每一張都把它當成 `reference_images` 傳入。
- 一般所需時間：文字 5–20 秒，圖片 30–60 秒。

## 常見用法

**在新的 AI session 接續之前的討論**

1. `gemini_list_chats(query="attention")`：找到那個對話和它的 `chat_url`
2. `gemini_read_chat(chat_url, last=6)`：回顧上次討論到哪
3. `gemini_ask("下一個問題…", chat_url=...)`：在同一個對話裡繼續

**寫作時請 Gemini 給第二意見（例如論文）**

`gemini_ask("檢查第三章的邏輯漏洞", attachments=["thesis.pdf"], save_to="notes/gemini_review.md", model="pro", thinking="high")`：審閱意見會存成檔案，AI 只會拿到檔案路徑。

**角色一致的系列插圖**

先生成第 1 頁，之後每一頁都把它當成 `reference_images` 傳入。

## 指令工具

每個指令都只輸出一行 JSON，所以也可以在 shell 腳本或不支援 MCP 的 AI 工具裡使用。

```bash
gemini-chrome status
gemini-chrome ask "用三點說明 self-attention" --new
gemini-chrome ask "追問" --chat https://gemini.google.com/app/xxxx
gemini-chrome ask "請審閱這份草稿" --attach draft.pdf --save review.md
echo "很長的 prompt" | gemini-chrome ask - --new
gemini-chrome ask --file prompt.txt --new   # 長的或非英文的 prompt 最可靠的方式
gemini-chrome image "生成一張圖片：古井邊的青蛙王子，水彩風格，直式 9:16" -o out --name p01
gemini-chrome image "同一個角色（參考附圖），現在在哭" --ref out/p01.jpeg -o out --name p02
gemini-chrome ask "一個困難的問題" --new --model pro --thinking high
gemini-chrome models                   # 你帳號的模型挑選器有哪些模型
gemini-chrome chats                    # 最近的對話
gemini-chrome chats "attention"        # 搜尋所有對話
gemini-chrome read https://gemini.google.com/app/xxxx -n 6
gemini-chrome batch jobs.json -o out   # [{"name": "p01", "prompt": "...", "ref": ["a.png"]}]
gemini-chrome probe                    # 除錯：列出工具在頁面上看得到的元素
```

### Claude Code skill（選用）

如果你比較想用 skill 而不是 MCP server，把 [`skills/gemini/SKILL.md`](skills/gemini/SKILL.md) 複製到 `~/.claude/skills/gemini/SKILL.md`。之後只要說「問 Gemini」或「用 Gemini 生圖」，Claude Code 就會使用指令工具。

## 設定

| 環境變數 | 預設值 | 說明 |
|---|---|---|
| `GEMINI_CHROME_HOME` | `~/.gemini-chrome-mcp` | Chrome 設定檔、預設圖片資料夾、排隊鎖定檔的位置 |
| `GEMINI_CHROME_PATH` | 自動偵測 | Chrome 執行檔的路徑 |
| `GEMINI_CHROME_PORT` | `9333` | Chrome 遠端除錯連接埠（只綁定 127.0.0.1） |

## 疑難排解

- **`not signed in or page not loaded`**：執行 `gemini-chrome login`，在視窗裡登入。
- **Gemini 更新後某個功能不能用了**：執行 `gemini-chrome probe`，再調整 [`core.py`](src/gemini_chrome_mcp/core.py) 開頭的 `SEL_*` 選擇器。歡迎回報 issue 或送 pull request。
- **Windows 上非英文的 prompt 變成亂碼**：用管線傳入的文字會優先以 UTF-8 解碼，但 PowerShell 5.1 會在文字送進工具之前就把非英文字元丟掉（這時工具會明確報錯）。請改用參數直接傳入，或用 `--file prompt.txt`（UTF-8、UTF-16、有 BOM 都可以）。如果是終端機把*輸出*顯示成亂碼，加上 `--ascii`。MCP 用戶端不受影響。
- **介面語言**：選擇器支援英文、繁體中文、簡體中文和日文。其他語言可能需要在 `core.py` 加上對應的文字。

## 安全性

- 專用的 Chrome 設定檔裡有你的 Google 登入狀態。請保護好 `~/.gemini-chrome-mcp`，絕對不要 commit 它。
- 除錯連接埠只聽 `127.0.0.1`，但視窗開著的時候，你電腦上的任何程式都可以連上它。不用時請把視窗關掉。
- 工具從不經手你的密碼：登入是你自己在視窗裡完成的。

## 免責聲明

本專案是獨立的非官方工具，僅供個人使用。它在你自己的瀏覽器、用你自己的帳號自動操作 Gemini 網頁介面。自動化使用可能不符合 Google 服務條款；**使用方式由你自行負責，你的帳號可能會被限制使用頻率或停權。** 請適度、僅限個人使用。需要正式支援的程式化介面，請使用官方的 [Gemini API](https://ai.google.dev/)。Gemini 生成的圖片可能帶有 Google 的 SynthID 浮水印。本軟體依「現狀」提供，不提供任何保證（請參閱 [LICENSE](LICENSE)）。

## 授權

[MIT](LICENSE)
