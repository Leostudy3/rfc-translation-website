#!/usr/bin/env python3
"""
RFC 中文翻译 - 纯标准库实现
运行: python3 app.py
访问: http://localhost:8000
"""

import os
import re
import json
import time
import hmac
import hashlib
import ssl
import urllib.request
import urllib.error
import urllib.parse
import http.server
import socketserver
import email.utils
import mimetypes
from typing import List, Dict, Optional
from datetime import datetime, timezone
from pathlib import Path

# ── Config ──

# Unverified SSL context (same as curl -k)
_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE
_https_handler = urllib.request.HTTPSHandler(context=_ssl_ctx)
_opener = urllib.request.build_opener(_https_handler)
urllib.request.install_opener(_opener)

PORT = 8010
BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
CACHE_DIR = BASE_DIR / "cache"
CACHE_RFC_DIR = CACHE_DIR / "rfc"
CACHE_TRANSLATION_DIR = CACHE_DIR / "translation"
CACHE_RFC_INDEX = CACHE_DIR / "rfc_index.json"

RFC_TEXT_URL = "https://www.rfc-editor.org/rfc/rfc{num}.txt"
RFC_INDEX_URL = "https://www.rfc-editor.org/rfc-index.txt"

CACHE_RFC_DIR.mkdir(parents=True, exist_ok=True)
CACHE_TRANSLATION_DIR.mkdir(parents=True, exist_ok=True)

# ── Load .env ──

def load_env():
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip())

load_env()

TENCENT_SECRET_ID = os.environ.get("TENCENT_SECRET_ID") or ""
TENCENT_SECRET_KEY = os.environ.get("TENCENT_SECRET_KEY") or ""

# 硅基流动
SILICONFLOW_API_KEY = os.environ.get("SILICONFLOW_API_KEY") or ""
SILICONFLOW_MODEL = os.environ.get("SILICONFLOW_MODEL", "Qwen/Qwen2.5-14B-Instruct")


# ── RFC Text Fetching ──

def fetch_rfc_text(num: int) -> str:
    cache_file = CACHE_RFC_DIR / f"rfc{num}.txt"
    if cache_file.exists():
        return cache_file.read_text("utf-8")

    url = RFC_TEXT_URL.format(num=num)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        text = resp.read().decode("utf-8", errors="replace")

    cache_file.write_text(text, "utf-8")
    return text


# ── RFC Metadata ──

def parse_rfc_metadata(num: int, text: str) -> dict:
    lines = text.splitlines()
    meta = {"num": num, "title": f"RFC {num}", "authors": [], "status": "", "date": ""}

    in_header = False
    header = []
    # Only search for header in first 50 lines (avoid ASCII art ---)
    for line in lines[:50]:
        if line.strip().startswith("---"):
            if not in_header:
                in_header = True
                continue
            else:
                break
        if in_header:
            header.append(line)
    # Also cap header at 40 lines as safety
    if len(header) > 40:
        header = header[:40]

    title_lines = []
    for line in header:
        s = line.strip()
        if not s:
            continue
        if s.startswith("Category:"):
            meta["status"] = s.replace("Category:", "").strip()
        elif re.match(r"^[A-Z][a-z]+ \d{4}$", s):
            meta["date"] = s
        elif re.search(r"\([^)]*\)", s) and "," in s and meta["status"]:
            meta["authors"].append(s)
        else:
            title_lines.append(s)

    if title_lines:
        title = " ".join(title_lines).strip()
        if title:
            meta["title"] = title

    return meta


# ── Paragraph Splitting ──

# Section heading pattern: "2.  Clarified Instructions" or "5.1.  Title"
_SECTION_RE = re.compile(r"^\d+(\.\d+)?\.\s+[A-Z]")


def split_long_paragraph(text: str, max_chars: int = 350) -> List[str]:
    """Split a long paragraph at sentence boundaries."""
    if len(text) <= max_chars:
        return [text]

    parts = []
    # Split at ". [A-Z]" or ".\n" sentence boundaries
    sentences = re.split(r"(?<=\.)\s+(?=[A-Z\"\(])", text)
    current = ""
    for s in sentences:
        if len(current) + len(s) > max_chars and current:
            parts.append(current.strip())
            current = s
        else:
            current += (" " if current else "") + s
    if current:
        parts.append(current.strip())
    return parts if parts else [text]


def split_paragraphs(text: str) -> List[dict]:
    """Split RFC into typed paragraphs: {type, content}.

    type: "heading" for section titles, "text" for body paragraphs.
    """
    lines = text.splitlines()

    start = 0
    for i, line in enumerate(lines):
        if "[Page 1]" in line:
            start = i + 1
            break

    content = lines[start:]

    # Group lines into paragraphs
    raw_paras = []
    buf = []
    for line in content:
        stripped = line.strip()
        if re.match(r"^\s*RFC \d+\s*$", line) or re.match(r"^\[Page \d+\]$", stripped):
            continue
        if stripped == "":
            if buf:
                raw_paras.append("\n".join(buf).strip())
                buf = []
        else:
            buf.append(line)

    if buf:
        raw_paras.append("\n".join(buf).strip())

    # Filter and classify
    result = []
    for p in raw_paras:
        if len(p) < 20:
            continue
        alpha = sum(1 for c in p if c.isalpha())
        if alpha / max(len(p), 1) < 0.3:
            continue
        # Skip page header lines (title page, form feeds, etc.)
        stripped_p = p.strip()
        if stripped_p.startswith("\f") or re.match(r"^\f?RFC \d+", stripped_p):
            continue

        first_line = p.split("\n")[0].strip()

        if _SECTION_RE.match(first_line):
            result.append({"type": "heading", "content": p})
        else:
            # Normalize RFC line wrapping: "\n   " -> " "
            text = re.sub(r"\n\s*", " ", p)
            text = re.sub(r"  +", " ", text).strip()
            # Split long paragraphs
            chunks = split_long_paragraph(text)
            for chunk in chunks:
                result.append({"type": "text", "content": chunk})

    # STEP 3: Merge consecutive text paragraphs where the second is a continuation
    _CONTINUATION_RE = re.compile(
        r"^(For other|In addition|However|Also|In particular|Moreover|Furthermore|\
Additionally|Likewise|Similarly)\b",
        re.IGNORECASE)
    merged = []
    for p in result:
        if (merged and merged[-1]["type"] == "text" and p["type"] == "text"
                and _CONTINUATION_RE.match(p["content"])):
            merged[-1]["content"] += " " + p["content"]
        else:
            merged.append(p)

    return merged


# ── 硅基流动 LLM 翻译 ──

def siliconflow_translate(text: str) -> str:
    """Translate via SiliconFlow LLM API (OpenAI-compatible)."""
    if not SILICONFLOW_API_KEY:
        return "[请先配置 .env 中的 SILICONFLOW_API_KEY]"

    payload = json.dumps({
        "model": SILICONFLOW_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a professional technical translator specializing in RFC documents. "
                    "Translate the following English text to Simplified Chinese. "
                    "Preserve all RFC references (e.g. [RFCxxxx]), code snippets, numbers, "
                    "and technical terms. Return ONLY the translation, no explanations, "
                    "no notes, no English original."
                )
            },
            {"role": "user", "content": text[:3000]}
        ],
        "temperature": 0.1,
        "max_tokens": 4096
    }, ensure_ascii=False, separators=(",", ":"))

    req = urllib.request.Request(
        "https://api.siliconflow.cn/v1/chat/completions",
        data=payload.encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + SILICONFLOW_API_KEY,
        }
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print("SILICONFLOW ERROR: HTTP {} {}".format(e.code, body[:200]))
        return "[翻译失败: HTTP {}]".format(e.code)
    except urllib.error.URLError as e:
        print("SILICONFLOW ERROR: {} {}".format(type(e).__name__, str(e.reason)[:100]))
        return "[翻译失败: 网络错误 - 请检查代理或 API 密钥]"
    except Exception as e:
        print("SILICONFLOW ERROR: {} {}".format(type(e).__name__, str(e)[:100]))
        return "[翻译失败: {}]".format(str(e)[:80])


def translate_paragraphs(paragraphs: List[str]) -> List[str]:
    results = []
    for i, para in enumerate(paragraphs):
        results.append(siliconflow_translate(para))
        if i < len(paragraphs) - 1:
            time.sleep(0.3)
    return results


def load_translation_cache(num: int) -> Optional[dict]:
    cache_file = CACHE_TRANSLATION_DIR / f"rfc{num}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text("utf-8"))
    return None


def save_translation_cache(num: int, data: dict):
    cache_file = CACHE_TRANSLATION_DIR / f"rfc{num}.json"
    cache_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


# ── RFC Index & Search ──

def fetch_rfc_index() -> List[dict]:
    if CACHE_RFC_INDEX.exists():
        return json.loads(CACHE_RFC_INDEX.read_text("utf-8"))

    req = urllib.request.Request(RFC_INDEX_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        text = resp.read().decode("utf-8", errors="replace")

    entries = []
    for line in text.splitlines():
        m = re.match(r"^\s*(\d{4})\s+(.+)", line)
        if m:
            num = int(m.group(1))
            title = m.group(2).strip().rstrip(".")
            entries.append({"num": num, "title": title})

    # Deduplicate
    seen = set()
    unique = []
    for e in entries:
        if e["num"] not in seen:
            seen.add(e["num"])
            unique.append(e)

    CACHE_RFC_INDEX.write_text(json.dumps(unique, ensure_ascii=False), "utf-8")
    return unique


# ── HTML Templates ──

def render_template(name: str, **kwargs) -> str:
    path = TEMPLATES_DIR / name
    html = path.read_text("utf-8")
    for key, val in kwargs.items():
        html = html.replace("{{ " + key + " }}", str(val))
    return html


def render_json(data) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def serve_static(path: str) -> tuple:  # (Optional[bytes], str, int)
    """Return (content, mime_type, status)."""
    filepath = STATIC_DIR / path
    if not filepath.exists() or filepath.is_dir():
        return None, "", 404
    content = filepath.read_bytes()
    mime = mimetypes.guess_type(str(filepath))[0] or "application/octet-stream"
    return content, mime, 200


# ── HTTP Server ──

class RFCRequestHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        query = self.path.split("?", 1)[1] if "?" in self.path else ""

        try:
            if path == "/":
                self._serve_home()
            elif path.startswith("/static/"):
                self._serve_static(path[8:])
            elif re.match(r"^/rfc/\d+$", path):
                num = int(path.split("/")[-1])
                self._serve_reader(num)
            elif path == "/api/check-config":
                self._serve_config()
            elif path == "/api/search":
                q = self._get_query_param(query, "q")
                self._serve_search(q)
            elif re.match(r"^/api/rfc/\d+$", path):
                num = int(path.split("/")[-1])
                self._serve_api_rfc(num)
            else:
                self._send_json({"error": "Not found"}, 404)
        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def _get_query_param(self, query: str, name: str) -> str:
        for part in query.split("&"):
            if "=" in part:
                k, v = part.split("=", 1)
                if k == name:
                    return urllib.parse.unquote_plus(v)
        return ""

    def _send_html(self, html: str, status=200):
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, subpath):
        content, mime, status = serve_static(subpath)
        if status == 404:
            self._send_json({"error": "Not found"}, 404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "max-age=3600")
        self.end_headers()
        self.wfile.write(content)

    def _serve_home(self):
        html = render_template("index.html")
        self._send_html(html)

    def _serve_reader(self, num: int):
        html = render_template("reader.html", num=num)
        self._send_html(html)

    def _serve_config(self):
        configured = bool(SILICONFLOW_API_KEY)
        self._send_json({
            "configured": configured,
            "key_prefix": SILICONFLOW_API_KEY[:8] + "..." if configured else "",
            "model": SILICONFLOW_MODEL,
        })

    def _serve_search(self, q: str):
        if not q:
            self._send_json({"results": []})
            return

        index = fetch_rfc_index()
        ql = q.lower()

        results = []
        for entry in index:
            if ql in entry["title"].lower() or ql in str(entry["num"]):
                results.append(entry)
            if len(results) >= 50:
                break

        self._send_json({"results": results})

    def _serve_api_rfc(self, num: int):
        try:
            text = fetch_rfc_text(num)
        except urllib.error.HTTPError:
            self._send_json({"error": f"RFC {num} not found"}, 404)
            return

        metadata = parse_rfc_metadata(num, text)
        paragraphs = split_paragraphs(text)
        para_texts = [p["content"] for p in paragraphs]

        cached = load_translation_cache(num)
        if cached and cached.get("para_count") == len(para_texts):
            translations = cached["translations"]
        else:
            translations = translate_paragraphs(para_texts)
            save_translation_cache(num, {
                "para_count": len(para_texts),
                "translations": translations,
            })

        self._send_json({
            "num": num,
            "metadata": metadata,
            "paragraphs": paragraphs,
            "translations": translations,
        })


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True


def main():
    server = ThreadedHTTPServer(("0.0.0.0", PORT), RFCRequestHandler)
    configured = "是" if SILICONFLOW_API_KEY else "否"
    print("=" * 50)
    print("  RFC 中文翻译服务器")
    print("=" * 50)
    print(f"  地址:     http://localhost:{PORT}")
    print(f"  硅基流动: {'已配置' if SILICONFLOW_API_KEY else '未配置'}")
    if not SILICONFLOW_API_KEY:
        print("  提示:     请创建 .env 文件填入 SILICONFLOW_API_KEY")
        print(f"           参考 {BASE_DIR / '.env.example'}")
    print("=" * 50)
    print("  按 Ctrl+C 停止服务器")
    print()
    server.serve_forever()


if __name__ == "__main__":
    main()
