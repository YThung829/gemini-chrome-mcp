"""Drive the Gemini web app in a dedicated Chrome window — no screenshots, DOM only.

One call = open Gemini -> send prompt -> wait until done -> return text or download images.
Everything that waits happens here, locally, so the calling agent spends almost no tokens.
"""
from __future__ import annotations

import base64
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import sync_playwright

HOME_URL = "https://gemini.google.com/app"
DATA_DIR = Path(os.environ.get("GEMINI_CHROME_HOME", Path.home() / ".gemini-chrome-mcp")).expanduser()
PROFILE_DIR = DATA_DIR / "chrome-profile"
IMAGE_DIR = DATA_DIR / "images"
PORT = int(os.environ.get("GEMINI_CHROME_PORT", "9333"))

# Selectors have fallbacks. If Gemini changes its page, run `gemini-chrome probe` and adjust these.
SEL_INPUT = ("rich-textarea div[contenteditable='true'], div.ql-editor[contenteditable='true'], "
             "div[contenteditable='true'][role='textbox']")
SEL_SEND = ("button.send-button, button[aria-label*='Send'], button[aria-label*='傳送'], "
            "button[aria-label*='发送'], button[aria-label*='送信']")
SEL_STOP = "button[aria-label*='Stop'], button[aria-label*='停止'], button.stop"
SEL_RESP = "model-response"
SEL_FILE = "input[type='file']"
SEL_IMG_MENU = ("generated-image-overflow-menu button, button[aria-label='More options'], "
                "button[aria-label='更多選項'], button[aria-label='更多选项'], button[aria-label='その他のオプション']")
RE_DOWNLOAD = re.compile("Download|下載|下载|ダウンロード", re.I)

# Markdown converter shared by the page scripts below (headings, lists, tables, code; skips the "thinking" panel).
JS_MD = r"""
  const skip = (e) => e.matches && e.matches('model-thoughts, .thoughts-container, button, mat-icon, .response-footer, message-actions, sources-carousel-inline, .citation-carousel');
  const inline = (e) => {
    let s = '';
    for (const c of e.childNodes) {
      if (c.nodeType === 3) { s += c.textContent; continue; }
      if (c.nodeType !== 1 || skip(c)) continue;
      const t = c.tagName;
      if (t === 'B' || t === 'STRONG') s += '**' + inline(c) + '**';
      else if (t === 'I' || t === 'EM') s += '*' + inline(c) + '*';
      else if (t === 'CODE') s += '`' + c.textContent + '`';
      else if (t === 'A') s += '[' + inline(c) + '](' + c.href + ')';
      else if (t === 'BR') s += '\n';
      else s += inline(c);
    }
    return s;
  };
  const block = (e, depth) => {
    let out = [];
    for (const c of e.children) {
      if (skip(c)) continue;
      const t = c.tagName;
      if (/^H[1-6]$/.test(t)) out.push('#'.repeat(+t[1]) + ' ' + inline(c).trim());
      else if (t === 'P') out.push(inline(c).trim());
      else if (t === 'PRE' || t === 'CODE-BLOCK') { const code = c.querySelector('code') || c; out.push('```\n' + code.innerText.replace(/\n$/, '') + '\n```'); }
      else if (t === 'UL' || t === 'OL') {
        let i = 1;
        for (const li of c.children) {
          const nested = [...li.children].filter(x => x.tagName === 'UL' || x.tagName === 'OL');
          const clone = li.cloneNode(true); clone.querySelectorAll('ul,ol').forEach(x => x.remove());
          out.push('  '.repeat(depth) + (t === 'OL' ? (i++) + '. ' : '- ') + inline(clone).trim());
          for (const n of nested) out.push(block({children: [n]}, depth + 1));
        }
      }
      else if (t === 'TABLE') {
        const rows = [...c.querySelectorAll('tr')].map(tr => '| ' + [...tr.children].map(td => inline(td).trim().replace(/\|/g, '\\|')).join(' | ') + ' |');
        if (rows.length) rows.splice(1, 0, '|' + ' --- |'.repeat(c.querySelector('tr').children.length));
        out.push(rows.join('\n'));
      }
      else if (t === 'BLOCKQUOTE') out.push(block(c, depth).split('\n').map(l => '> ' + l).join('\n'));
      else if (t === 'HR') out.push('---');
      else if (t === 'IMG') {}
      else { const b = block(c, depth); if (b.trim()) out.push(b); else { const s = inline(c).trim(); if (s) out.push(s); } }
    }
    return out.filter(x => x !== '').join('\n\n');
  };
  const toMd = (r) => block(r.querySelector('message-content .markdown, .markdown, message-content') || r, 0).replace(/\n{3,}/g, '\n\n').trim();
  const done = (i) => i && i.complete && i.naturalWidth >= 256;
  const userText = (u) => {
    const lines = [...u.querySelectorAll('.query-text-line')].map(x => x.innerText);
    if (lines.length) return lines.join('\n').trim();
    const c = u.cloneNode(true); c.querySelectorAll('.cdk-visually-hidden, button, mat-icon').forEach(x => x.remove());
    return (c.innerText || '').trim();
  };
"""

# State of the last response: Markdown text, finished image URLs, still-loading flag.
JS_LAST = r"""(sel) => {""" + JS_MD + r"""
  const rs = document.querySelectorAll(sel);
  if (!rs.length) return {n: 0, md: '', imgs: [], loading: false};
  const r = rs[rs.length - 1];
  const gens = [...r.querySelectorAll('generated-image')];
  const imgs = gens.map(g => g.querySelector('img')).filter(done).map(i => i.src);
  const loading = gens.some(g => !done(g.querySelector('img')))
      || !!r.querySelector('mat-progress-spinner, mat-spinner, .loading-indicator, [class*="image-loading"]');
  return {n: rs.length, md: toMd(r), imgs: [...new Set(imgs)], loading};
}"""

# All turns currently loaded in the conversation, in order.
JS_TURNS = r"""() => {""" + JS_MD + r"""
  return [...document.querySelectorAll('user-query, model-response')].map(e => e.tagName === 'USER-QUERY'
      ? {role: 'user', text: userText(e)}
      : {role: 'gemini', text: toMd(e), images: e.querySelectorAll('generated-image').length});
}"""


class GeminiError(RuntimeError):
    pass


def log(*a):
    try:
        print(*a, file=sys.stderr, flush=True)
    except UnicodeEncodeError:  # legacy console code page
        print(*(str(x).encode("ascii", "backslashreplace").decode() for x in a), file=sys.stderr, flush=True)


# ---------- queue: one Gemini job at a time, across threads and processes ----------
_thread_lock = threading.Lock()


@contextmanager
def _queue(timeout=1200):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _thread_lock:
        f = open(DATA_DIR / "queue.lock", "a+")
        t0 = time.time()
        try:
            while True:
                try:
                    if os.name == "nt":
                        import msvcrt
                        f.seek(0)
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.time() - t0 > timeout:
                        raise GeminiError("Waited too long for another Gemini job to finish")
                    time.sleep(1)
            yield
        finally:
            try:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_UN)
            except OSError:
                pass
            f.close()


# ---------- Chrome ----------
def find_chrome() -> str:
    env = os.environ.get("GEMINI_CHROME_PATH")
    if env:
        return env
    system = platform.system()
    candidates = []
    if system == "Windows":
        for base in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
            if base:
                candidates.append(Path(base) / "Google/Chrome/Application/chrome.exe")
    elif system == "Darwin":
        candidates += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                       Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    for c in candidates:
        if c.exists():
            return str(c)
    for name in ("google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    raise GeminiError("Google Chrome not found. Install it or set GEMINI_CHROME_PATH.")


def _port_open():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def ensure_chrome():
    if _port_open():
        return
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([find_chrome(), f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE_DIR}",
                      "--no-first-run", "--no-default-browser-check", HOME_URL],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if _port_open():
            time.sleep(1.5)
            return
        time.sleep(0.5)
    raise GeminiError(f"Chrome did not open its debugging port {PORT}")


@contextmanager
def session():
    """Yield the Gemini page in the dedicated Chrome (started if needed). Chrome stays open afterwards."""
    with _queue(), sync_playwright() as pw:
        ensure_chrome()
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        try:
            ctx = browser.contexts[0]
            page = next((p for p in ctx.pages if "gemini.google.com" in p.url), None)
            if page is None:
                page = next((p for p in ctx.pages if p.url in ("about:blank", "chrome://newtab/")), None) or ctx.new_page()
                page.goto(HOME_URL, wait_until="domcontentloaded")
            yield page
        finally:
            browser.close()  # disconnects only; the Chrome window keeps running


def _ready(page, wait=20):
    try:
        page.locator(SEL_INPUT).first.wait_for(state="visible", timeout=wait * 1000)
        return True
    except Exception:
        return False


def _logged_in(page):
    if "accounts.google.com" in page.url:
        return False
    return page.locator("a[href*='ServiceLogin'], a[aria-label*='Sign in'], a[aria-label*='登入'], a[aria-label*='登录']").count() == 0


def _busy(page):
    stop = page.locator(SEL_STOP)
    return any(stop.nth(i).is_visible() for i in range(stop.count()))


def _last(page):
    return page.evaluate(JS_LAST, SEL_RESP)


# ---------- send and wait ----------
def _attach(page, files):
    files = [str(Path(f).expanduser().resolve()) for f in files]
    for f in files:
        if not Path(f).exists():
            raise GeminiError(f"Attachment not found: {f}")
    fi = page.locator(SEL_FILE)
    if fi.count():
        fi.first.set_input_files(files)
    else:
        with page.expect_file_chooser(timeout=15000) as fc:
            for sel in ("button[aria-label*='Upload']", "button[aria-label*='Add files']", "button[aria-label*='上傳']",
                        "button[aria-label*='新增檔案']", "button.upload-card-button"):
                b = page.locator(sel)
                if b.count() and b.first.is_visible():
                    b.first.click()
                    time.sleep(0.8)
                    item = page.locator("[role='menuitem']").filter(has_text=re.compile("Upload|上傳|上传|アップロード"))
                    if item.count():
                        item.first.click()
                    break
        fc.value.set_files(files)
    for _ in range(60):
        if page.evaluate("() => !document.querySelector('[class*=\"uploading\"], mat-progress-bar')"):
            break
        time.sleep(0.5)
    time.sleep(1.5)


def _goto_chat(page, chat_url=None, new_chat=False):
    if chat_url:
        chat_url = _abs(chat_url)
        if page.url.split("?")[0].split("#")[0] != chat_url.split("?")[0].split("#")[0]:
            page.goto(chat_url, wait_until="domcontentloaded")
    elif new_chat or "/app" not in page.url:
        page.goto(HOME_URL, wait_until="domcontentloaded")


def _send(page, prompt, chat_url=None, new_chat=False, attachments=(), timeout=300, want_image=False,
          model=None, thinking=None):
    _goto_chat(page, chat_url, new_chat)
    if not _ready(page):
        raise GeminiError("Gemini input box not found — not signed in or page not loaded. Run login/status.")
    time.sleep(1)
    picked = _select_model(page, model, thinking) if (model or thinking) else None
    if attachments:
        _attach(page, attachments)
    n0 = _last(page)["n"]
    box = page.locator(SEL_INPUT).first
    box.click()
    box.fill(prompt)
    time.sleep(0.4)
    btn = page.locator(SEL_SEND)
    if btn.count() and btn.first.is_enabled():
        btn.first.click()
    else:
        box.press("Enter")

    t0, stable, sig0, info = time.time(), 0, None, None
    while time.time() - t0 < timeout:
        time.sleep(2)
        info = _last(page)
        if info["n"] <= n0:
            continue
        working = _busy(page) or info["loading"]
        sig = (len(info["md"]), tuple(info["imgs"]))
        stable = stable + 1 if (sig == sig0 and not working) else 0
        sig0 = sig
        if stable >= 2 and (info["md"] or info["imgs"]) and (info["imgs"] or not want_image):
            break
        if want_image and stable >= 8 and time.time() - t0 > 90:  # text-only reply (e.g. refusal)
            break
    else:
        if not info or info["n"] <= n0:
            raise GeminiError(f"No response within {timeout}s")
    meta = {"seconds": round(time.time() - t0), "chat_url": page.url}
    if picked:
        meta.update(picked)
    return info, meta


# ---------- models ----------
SEL_MODE_BTN = "button[data-test-id='bard-mode-menu-button']"
THINKING_LEVELS = {"low": 0, "medium": 1, "high": 2}


def _abs(url):
    return url if url.startswith("http") else "https://gemini.google.com" + url


def _open_mode_menu(page):
    btn = page.locator(SEL_MODE_BTN).first
    btn.click()
    menu = page.locator(f"#{btn.get_attribute('aria-controls')}") if btn.get_attribute("aria-controls") else page.locator("gem-menu").last
    menu.wait_for(state="visible", timeout=10000)
    return btn, menu


def _close_menus(page):
    for _ in range(3):
        if not page.locator("gem-menu").count():
            break
        page.keyboard.press("Escape")
        time.sleep(0.3)


def _read_modes(page):
    btn, menu = _open_mode_menu(page)
    opts = page.evaluate("""(id) => {
        const m = document.getElementById(id) || [...document.querySelectorAll('gem-menu')].pop();
        return [...m.querySelectorAll("gem-menu-item[role=menuitemradio][data-test-id^='bard-mode-option']")].map((e, i) => {
            const txt = (sel) => ((e.querySelector(sel) || {}).innerText || '').trim();
            const dt = e.getAttribute('data-test-id') || '';
            const label = txt('.label') || (e.innerText || '').trim().split('\\n')[0];
            return {index: i, label, sublabel: txt('.sublabel'),
                    selected: e.getAttribute('aria-checked') === 'true', available: !dt.includes('upsell')};
        });
    }""", btn.get_attribute("aria-controls") or "")
    return btn, menu, opts


def _select_model(page, model=None, thinking=None):
    btn, menu, opts = _read_modes(page)
    try:
        chosen = next((o for o in opts if o["selected"]), None)
        if model:
            key = str(model).strip().lower()
            if key.isdigit():
                cand = [o for o in opts if o["index"] == int(key)]
            elif key == "auto":
                cand = opts[:1]
            else:
                cand = [o for o in opts if key in (o["label"] + " " + o["sublabel"]).lower()]
            if not cand:
                raise GeminiError(f"Model '{model}' not found. Available: " + ", ".join(f"{o['index']}: {o['label']} {o['sublabel']}".strip() for o in opts))
            o = cand[0]
            if not o["available"]:
                raise GeminiError(f"Model '{o['label']} {o['sublabel']}' is not included in this Google account's plan")
            if not o["selected"]:
                menu.locator("gem-menu-item[role=menuitemradio][data-test-id^='bard-mode-option']").nth(o["index"]).click()
                time.sleep(0.8)
            chosen = o
        if thinking:
            lvl = THINKING_LEVELS.get(str(thinking).lower())
            if lvl is None:
                raise GeminiError("thinking must be low, medium or high")
            if not page.locator("gem-menu").count():
                _open_mode_menu(page)
            sub_trigger = page.locator("gem-menu").last.locator("gem-menu-item[role=menuitem]")
            if not sub_trigger.count():
                raise GeminiError(f"The selected model ({chosen['sublabel'] or chosen['label']}) has no thinking-level setting")
            sub_trigger.last.click()
            time.sleep(0.8)
            levels = page.locator("gem-menu").last.locator("gem-menu-item[role=menuitemradio]:not([data-test-id])")
            if levels.count() < 3:
                raise GeminiError("Thinking level is not adjustable for this model")
            levels.nth(lvl).click()
            time.sleep(0.6)
    finally:
        _close_menus(page)
    res = {"model": f"{chosen['label']} {chosen['sublabel']}".strip() if chosen else None}
    if thinking:
        res["thinking"] = str(thinking).lower()
    return res


# ---------- conversations ----------
def _sidebar(page, limit):
    js = """(n) => [...document.querySelectorAll("conversations-list gem-nav-list-item a[href^='/app/']")].slice(0, n)
                 .map(a => ({title: (a.innerText || '').trim().split('\\n')[0], url: 'https://gemini.google.com' + a.getAttribute('href')}))"""
    items, prev = page.evaluate(js, limit), -1
    while len(items) < limit and len(items) != prev:  # scroll the sidebar to load older chats
        prev = len(items)
        page.evaluate("""() => { const a = [...document.querySelectorAll("conversations-list gem-nav-list-item a")].pop();
                                 if (a) a.scrollIntoView({block: 'end'}); }""")
        time.sleep(1.5)
        items = page.evaluate(js, limit)
    return items


def _search(page, query, limit):
    page.goto("https://gemini.google.com/search", wait_until="domcontentloaded")
    box = page.locator("input[enterkeyhint='search'], input[aria-label*='Search'], input[aria-label*='搜尋'], input[aria-label*='搜索']").first
    box.wait_for(state="visible", timeout=15000)
    box.fill(query)
    js = """(n) => [...document.querySelectorAll("a[href^='/app/']")].filter(a => !a.closest('conversations-list')).slice(0, n).map(a => {
        let lines = (a.innerText || '').split('\\n').map(x => x.trim()).filter(Boolean);
        if (lines.length && /^[a-z_]+$/.test(lines[0])) lines = lines.slice(1);      // icon ligature, e.g. chat_bubble
        const date = lines.length > 2 && lines[lines.length - 1].length <= 16 ? lines.pop() : '';
        return {title: lines[0] || '', snippet: lines.slice(1).join(' ').slice(0, 160), date,
                url: 'https://gemini.google.com' + a.getAttribute('href').split('#')[0]};
    })"""
    res, prev, t0 = [], None, time.time()
    while time.time() - t0 < 20:  # wait until results settle
        time.sleep(1.5)
        res = page.evaluate(js, limit)
        if res and res == prev:
            break
        prev = res
    return res


# ---------- images ----------
def _download(page, idx, src, stem: Path):
    """Full-size file via the image's Download menu; fall back to reading the displayed blob."""
    try:
        gi = page.locator(SEL_RESP).last.locator("generated-image").nth(idx)
        gi.hover()
        time.sleep(0.4)
        gi.locator(SEL_IMG_MENU).first.click()
        time.sleep(0.6)
        item = page.locator(".mat-mdc-menu-panel [role=menuitem]").filter(has_text=RE_DOWNLOAD)
        with page.expect_download(timeout=60000) as d:
            item.first.click()
        dl = d.value
        p = stem.with_suffix(Path(dl.suggested_filename).suffix or ".png")
        dl.save_as(str(p))
        return p
    except Exception as e:
        log("menu download failed, reading blob instead:", e)
        page.keyboard.press("Escape")
    b64 = page.evaluate("""async (src) => {
        const r = await fetch(src); const buf = new Uint8Array(await r.arrayBuffer());
        let s = ''; for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
        return [btoa(s), r.headers.get('content-type') || ''];
    }""", src)
    if b64 and b64[0]:
        ct = b64[1]
        p = stem.with_suffix(".jpg" if "jpeg" in ct else ".webp" if "webp" in ct else ".png")
        p.write_bytes(base64.b64decode(b64[0]))
        return p
    return None


def _free_stem(out_dir: Path, name: str) -> Path:
    stem = out_dir / name
    while any(stem.with_suffix(e).exists() for e in (".png", ".jpg", ".jpeg", ".webp")):  # never overwrite
        stem = stem.with_name(stem.name + "_new")
    return stem


# ---------- public API ----------
def status() -> dict:
    with session() as page:
        return {"ready": _ready(page, 15), "logged_in": _logged_in(page), "url": page.url}


def login() -> dict:
    with session() as page:
        page.bring_to_front()
        return {"message": "A dedicated Chrome window is open on Gemini. Sign in to your Google account there "
                           "(you only need to do this once), then call status."}


def ask(prompt, chat_url=None, new_chat=False, attachments=(), save_to=None, timeout=300,
        model=None, thinking=None) -> dict:
    with session() as page:
        info, meta = _send(page, prompt, chat_url, new_chat, attachments, timeout, model=model, thinking=thinking)
    res = {"ok": bool(info["md"]), **meta}
    if save_to:
        p = Path(save_to).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(info["md"], encoding="utf-8")
        res.update(saved_to=str(p.resolve()), chars=len(info["md"]))
    else:
        res["answer"] = info["md"]
    return res


def generate_image(prompt, output_dir=None, name=None, chat_url=None, new_chat=False,
                   reference_images=(), timeout=300, model=None, thinking=None) -> dict:
    out = Path(output_dir).expanduser() if output_dir else IMAGE_DIR
    out.mkdir(parents=True, exist_ok=True)
    name = name or time.strftime("gemini_%Y%m%d_%H%M%S")
    with session() as page:
        info, meta = _send(page, prompt, chat_url, new_chat, reference_images, timeout, want_image=True,
                           model=model, thinking=thinking)
        saved = []
        for i, src in enumerate(info["imgs"]):
            p = _download(page, i, src, _free_stem(out, name if len(info["imgs"]) == 1 else f"{name}_{i + 1}"))
            if p:
                saved.append(str(p.resolve()))
    return {"ok": bool(saved), "images": saved, "text": re.sub(r"\s+", " ", info["md"])[:200], **meta}


def models() -> dict:
    """Models offered in the Gemini model picker for this account, and which one is selected."""
    with session() as page:
        _goto_chat(page)
        if not _ready(page):
            raise GeminiError("Gemini page not ready — not signed in? Run login/status.")
        try:
            _, _, opts = _read_modes(page)
        finally:
            _close_menus(page)
    return {"models": opts, "thinking_levels": list(THINKING_LEVELS)}


def list_chats(query=None, limit=20) -> dict:
    """Recent conversations from the sidebar, or a search across all conversations (titles and contents)."""
    with session() as page:
        back = page.url
        _goto_chat(page)
        if not _ready(page):
            raise GeminiError("Gemini page not ready — not signed in? Run login/status.")
        if query:
            chats = _search(page, query, limit)
            page.goto(back if "/app" in back else HOME_URL, wait_until="domcontentloaded")
        else:
            chats = _sidebar(page, limit)
    return {"ok": True, "count": len(chats), "chats": chats}


def read_chat(chat_url, last=10, max_chars=4000) -> dict:
    """The last `last` turns of a conversation (user and Gemini), as text/Markdown.

    Each Gemini answer is cut to max_chars (0 = no limit) to keep the result small.
    """
    with session() as page:
        _goto_chat(page, chat_url)
        page.locator("user-query, model-response").first.wait_for(timeout=20000)
        time.sleep(1)
        count = lambda: page.evaluate("() => document.querySelectorAll('user-query, model-response').length")
        prev = -1
        while count() < last and count() != prev:  # older turns load when scrolling up
            prev = count()
            page.evaluate("() => document.querySelector('user-query, model-response').scrollIntoView({block: 'start'})")
            time.sleep(1.5)
        turns = page.evaluate(JS_TURNS)
        title = page.title().rsplit(" - ", 1)[0]
    turns = turns[-last:] if last else turns
    for t in turns:
        if max_chars and len(t["text"]) > max_chars:
            t["text"] = t["text"][:max_chars] + f"… [truncated, {len(t['text'])} chars]"
    return {"ok": True, "title": title, "chat_url": _abs(chat_url), "turns": turns}


def probe() -> dict:
    with session() as page:
        return page.evaluate("""(s) => {
            const q = (sel) => [...document.querySelectorAll(sel)].slice(0, 6).map(e =>
                e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\\s+/).slice(0,3).join('.') : '')
                + (e.getAttribute('aria-label') ? `[${e.getAttribute('aria-label')}]` : ''));
            return {url: location.href, input: q(s.input), send: q(s.send), stop: q(s.stop),
                    responses: document.querySelectorAll(s.resp).length, file: q(s.file),
                    buttons: [...document.querySelectorAll('main button[aria-label], rich-textarea ~ * button[aria-label]')]
                             .map(b => b.getAttribute('aria-label')).slice(0, 30)};
        }""", {"input": SEL_INPUT, "send": SEL_SEND, "stop": SEL_STOP, "resp": SEL_RESP, "file": SEL_FILE})
