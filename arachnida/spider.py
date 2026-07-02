#!/usr/bin/env python3
"""
spider.py - recursively download images from a website.

Usage:
    ./spider.py [-r] [-l N] [-p PATH] URL

Options:
    -r          recursively download images
    -l N        max recursion depth (default 5, only meaningful with -r)
    -p PATH     save directory (default ./data/)
"""

import argparse
import os
import sys
import time
import urllib.request
import urllib.error
from urllib.parse import urljoin, urlparse
from html.parser import HTMLParser

VALID_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp"}
USER_AGENT = "spider/1.0 (+educational project)"
REQUEST_TIMEOUT = 10
REQUEST_DELAY = 0.2  


# HTML parsing (hand-rolled logic on top of stdlib tokenizer -- no bs4)
class LinkImageParser(HTMLParser):
    """Collects <img src=...> and <a href=...> targets from a page."""

    def __init__(self):
        super().__init__()
        self.images = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attr_dict = dict(attrs)
        if tag == "img":
            src = attr_dict.get("src")
            if src:
                self.images.append(src)
        elif tag == "a":
            href = attr_dict.get("href")
            if href:
                self.links.append(href)


# Networking helpers
def fetch(url):
    """Fetch a URL, return (content_bytes, content_type) or (None, None)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            content_type = resp.headers.get("Content-Type", "")
            return resp.read(), content_type
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
            ConnectionError, ValueError) as exc:
        print(f"[!] Failed to fetch {url}: {exc}", file=sys.stderr)
        return None, None


def get_extension(url):
    path = urlparse(url).path
    return os.path.splitext(path)[1].lower()


def is_image_url(url):
    return get_extension(url) in VALID_EXTENSIONS


def normalize_url(url):
    """Strip fragments, drop obviously non-crawlable schemes."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return None
    cleaned = parsed._replace(fragment="")
    return cleaned.geturl()


# Downloading images
def safe_filename(url, save_path):
    """
    Build a filesystem-safe, collision-free filename for an image URL.
    If the plain basename already exists on disk (from a different page),
    disambiguate using a short hash of the full URL.
    """
    base = os.path.basename(urlparse(url).path)
    if not base:
        base = "image" + get_extension(url)

    candidate = os.path.join(save_path, base)
    if not os.path.exists(candidate):
        return candidate

    # collision: prefix with a short hash of the source URL
    digest = format(abs(hash(url)) % (16 ** 8), "08x")
    name, ext = os.path.splitext(base)
    return os.path.join(save_path, f"{name}_{digest}{ext}")


def download_image(url, save_path):
    data, _ = fetch(url)
    if data is None:
        return False

    dest = safe_filename(url, save_path)
    try:
        with open(dest, "wb") as f:
            f.write(data)
        print(f"[+] Saved {url} -> {dest}")
        return True
    except OSError as exc:
        print(f"[!] Could not write {dest}: {exc}", file=sys.stderr)
        return False


# Crawling
def crawl(start_url, max_depth, save_path, recursive):
    visited_pages = set()
    downloaded_images = set()
    origin_domain = urlparse(start_url).netloc

    def visit(url, depth):
        url = normalize_url(url)
        if url is None or url in visited_pages:
            return
        if depth > max_depth:
            return
        visited_pages.add(url)

        time.sleep(REQUEST_DELAY)
        data, content_type = fetch(url)
        if data is None or "text/html" not in content_type:
            return

        try:
            html = data.decode("utf-8", errors="ignore")
        except Exception:
            return

        parser = LinkImageParser()
        parser.feed(html)

        for src in parser.images:
            full = normalize_url(urljoin(url, src))
            if full and is_image_url(full) and full not in downloaded_images:
                downloaded_images.add(full)
                download_image(full, save_path)

        if recursive and depth < max_depth:
            for href in parser.links:
                full = urljoin(url, href)
                normalized = normalize_url(full)
                if normalized and urlparse(normalized).netloc == origin_domain:
                    visit(normalized, depth + 1)

    visit(start_url, 0)


# CLI
def parse_args():
    parser = argparse.ArgumentParser(
        prog="spider",
        description="Recursively download images from a website.",
    )
    parser.add_argument("url", help="URL to start crawling from")
    parser.add_argument("-r", action="store_true", dest="recursive",
                         help="recursively download images")
    parser.add_argument("-l", type=int, default=5, metavar="N", dest="max_depth",
                         help="max recursion depth (default: 5, requires -r)")
    parser.add_argument("-p", type=str, default="./data/", metavar="PATH", dest="path",
                         help="save directory (default: ./data/)")
    args = parser.parse_args()

    if not args.recursive:
        args.max_depth = 0  # 
    if args.max_depth < 0:
        parser.error("-l must be a non-negative integer")

    return args


def main():
    args = parse_args()

    if not urlparse(args.url).scheme:
        args.url = "http://" + args.url

    os.makedirs(args.path, exist_ok=True)

    print(f"[*] Starting crawl at {args.url}")
    print(f"[*] Recursive: {args.recursive} | Max depth: {args.max_depth} | Save path: {args.path}")

    crawl(args.url, args.max_depth, args.path, args.recursive)

    print("[*] Done.")


if __name__ == "__main__":
    main()
