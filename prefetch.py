#!/usr/bin/env python3
"""
RFC 预缓存脚本 — 批量下载 RFC 原文到本地缓存。

翻译保持按需触发（腾讯 TMT 有费用限制），只预下载原文。

用法:
    # 缓存 RFC 1-100
    python3 prefetch.py --start 1 --end 100

    # 从上次中断处继续
    python3 prefetch.py --start 1 --end 9960 --resume

    # 只下载指定编号
    python3 prefetch.py --nums 7936,7937,7938

    # 后台慢慢跑（每 3 秒一个，不抢带宽）
    python3 prefetch.py --start 1 --end 9960 --delay 3
"""

import os
import sys
import json
import time
import re
import ssl
import urllib.request
import urllib.error
from pathlib import Path

# ── SSL (same as app.py: curl -k) ──
_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE
_https_handler = urllib.request.HTTPSHandler(context=_ssl_ctx)
_opener = urllib.request.build_opener(_https_handler)
urllib.request.install_opener(_opener)

# ── Config (复用 app.py 的路径) ──
BASE_DIR = Path(__file__).parent
CACHE_RFC_DIR = BASE_DIR / "cache" / "rfc"
CACHE_RFC_INDEX = BASE_DIR / "cache" / "rfc_index.json"

RFC_TEXT_URL = "https://www.rfc-editor.org/rfc/rfc{num}.txt"
RFC_INDEX_URL = "https://www.rfc-editor.org/rfc-index.txt"

CACHE_RFC_DIR.mkdir(parents=True, exist_ok=True)

# Progress tracking file
PROGRESS_FILE = BASE_DIR / "cache" / "prefetch_progress.json"


RC = "\033[0m"   # reset
GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
RED = "\033[91m"
BOLD = "\033[1m"


def get_cached_rfcs() -> set:
    """Return set of already-cached RFC numbers."""
    cached = set()
    for f in CACHE_RFC_DIR.glob("rfc*.txt"):
        m = re.match(r"rfc(\d+)\.txt", f.name)
        if m:
            cached.add(int(m.group(1)))
    return cached


def fetch_rfc_text(num: int) -> bool:
    """Download and cache a single RFC. Returns True on success."""
    dest = CACHE_RFC_DIR / f"rfc{num}.txt"
    if dest.exists():
        return True  # already cached

    url = RFC_TEXT_URL.format(num=num)
    req = urllib.request.Request(url, headers={"User-Agent": "RFC-Prefetch/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8", errors="replace")
        dest.write_text(text, "utf-8")
        return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None  # RFC doesn't exist
        return False
    except Exception as e:
        return False


def get_rfc_range() -> tuple:
    """Determine the range of valid RFCs from the index."""
    # Use a known upper bound: current max RFC is ~9960
    # Check if index is cached
    if CACHE_RFC_INDEX.exists():
        index = json.loads(CACHE_RFC_INDEX.read_text("utf-8"))
        nums = [e["num"] for e in index]
        if nums:
            return min(nums), max(nums)
    return 1, 9960


def load_progress() -> dict:
    if PROGRESS_FILE.exists():
        return json.loads(PROGRESS_FILE.read_text("utf-8"))
    return {"last": 0, "total": 0, "success": 0, "skipped": 0, "not_found": 0}


def save_progress(p: dict):
    PROGRESS_FILE.write_text(json.dumps(p, indent=2), "utf-8")


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Pre-cache RFC text files locally"
    )
    parser.add_argument("--start", type=int, default=1, help="Start RFC number")
    parser.add_argument("--end", type=int, default=None, help="End RFC number")
    parser.add_argument("--nums", type=str, help="Comma-separated list: 7936,7937")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="Seconds between requests (default: 1.0)")
    parser.add_argument("--resume", action="store_true",
                        help="Resume from last progress (--start is ignored)")
    parser.add_argument("--status", action="store_true",
                        help="Show cache status and exit")

    args = parser.parse_args()

    # Status mode
    if args.status:
        cached = get_cached_rfcs()
        total = args.end or 9960
        print(f"RFC cache status:")
        print(f"  Cached: {len(cached)} / ~{total} RFCs")
        if cached:
            print(f"  Range: {min(cached)} - {max(cached)}")
            print(f"  Gaps: {total - len(cached)} remaining")
        return

    # Load progress if resuming
    progress = load_progress() if args.resume else {"last": 0, "total": 0,
                                                     "success": 0, "skipped": 0,
                                                     "not_found": 0}
    start = progress["last"] + 1 if args.resume else args.start

    # Determine range
    if args.nums:
        nums = [int(n.strip()) for n in args.nums.split(",")]
    else:
        end = args.end or 9960
        nums = range(start, end + 1)

    cached = get_cached_rfcs()
    progress["total"] = len(nums)

    print(f"{BOLD}RFC Prefetch{RC}")
    print(f"  Target: {len(nums)} RFCs")
    print(f"  Already cached: {len(cached & set(nums))}")
    print(f"  Remaining: {len(nums) - len(cached & set(nums))}")
    print()

    count = 0
    for i, num in enumerate(nums, 1):
        if num in cached:
            progress["skipped"] += 1
            continue

        result = fetch_rfc_text(num)

        if result is True:
            progress["success"] += 1
            status = f"{GREEN}OK{RC}"
        elif result is None:
            progress["not_found"] += 1
            status = f"{YELLOW}404{RC}"
        else:
            progress["skipped"] += 1
            status = f"{RED}FAIL{RC}"

        progress["last"] = num

        # Print status line
        elapsed = i * args.delay if i > 1 else 0
        eta_min = (len(nums) - i) * args.delay / 60
        print(f"  [{i}/{len(nums)}] RFC {num:>5}  {status}  "
              f"(cached: {progress['success']}, ETA: {eta_min:.0f}min)")

        # Save progress every 50 RFCs
        if count % 50 == 0:
            save_progress(progress)

        if result is True:
            cached.add(num)

        if i < len(nums):
            time.sleep(args.delay)
        count += 1

    save_progress(progress)

    print()
    print(f"{BOLD}Done!{RC}")
    print(f"  Newly cached: {progress['success']}")
    print(f"  Already had:  {progress['skipped']}")
    print(f"  Not found:    {progress['not_found']}")
    print(f"  Total:        {progress['success'] + progress['skipped'] + progress['not_found']}")


if __name__ == "__main__":
    main()
