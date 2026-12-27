# -*- coding: utf-8 -*-
# pip install beautifulsoup4 requests

"""
telegraph-parser.py

Usage:
  python telegraph-parser.py "https://telegra.ph/xxx"

Features:
  1) Fetch a telegra.ph page
  2) Parse title as directory name
  3) Extract all <img> src and download them in document order

Notice:
  - For lawful use only. Ensure you have the right to access and use the target page.
"""

import argparse
import html
import math
import os
import re
import shutil
import sys
import textwrap
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict, List, TYPE_CHECKING, TextIO, Tuple
from urllib.parse import urljoin, urlparse

if TYPE_CHECKING:
    from bs4 import BeautifulSoup

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def sanitize_filename(name: str, replacement: str = "_") -> str:
    """Sanitize a title string so it can be safely used as a directory name."""
    # Unescape HTML entities
    name = html.unescape(name).strip()
    # Replace illegal path characters
    name = re.sub(r"[\\/:*?\"<>|]", replacement, name)
    # Collapse invisible whitespaces
    name = re.sub(r"\s+", " ", name).strip()
    # Limit length to avoid excessively long paths
    return name[:180] if len(name) > 180 else name


def fetch_page(url: str, timeout: float, headers: dict[str, str]) -> str:
    import requests

    with requests.get(url, timeout=timeout, headers=headers) as resp:
        resp.raise_for_status()
        return resp.text


def _extract_time_text(soup: "BeautifulSoup") -> str:
    """Best-effort time extraction from telegraph-like pages."""
    meta = soup.select_one('meta[property="article:published_time"]') or soup.select_one('meta[name="article:published_time"]')
    if meta and meta.get("content"):
        return meta.get("content").strip()
    time_tag = soup.select_one(".tl_article_header time") or soup.find("time")
    if time_tag:
        if time_tag.get("datetime"):
            return time_tag.get("datetime").strip()
        if time_tag.text:
            return time_tag.text.strip()
    return ""


def parse_title_and_images(html_text: str, base_url: str) -> Tuple[str, List[str], str]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_text, "html.parser")

    title_text = ""
    title_tag = soup.find("title")
    if title_tag and title_tag.text:
        title_text = title_tag.text
    else:
        header_h1 = soup.select_one(".tl_article_header h1")
        title_text = header_h1.text if header_h1 else "telegraph"

    article = soup.select_one("#_tl_editor") or soup.select_one(".tl_article_content")
    if not article:
        article = soup

    parsed_base = urlparse(base_url)
    base_scheme_netloc = f"{parsed_base.scheme}://{parsed_base.netloc}"

    image_urls: List[str] = []
    for img in article.find_all("img"):
        src = (img.get("src") or "").strip()
        if not src:
            continue
        if src.startswith("//"):
            src = "https:" + src
        elif src.startswith("/"):
            src = urljoin(base_scheme_netloc, src)
        elif not src.startswith(("http://", "https://")):
            src = urljoin(base_url, src)
        image_urls.append(src)

    time_text = _extract_time_text(soup)
    return title_text, image_urls, time_text


def ensure_directory(base_dir: Path, title: str) -> Path:
    safe = sanitize_filename(title)
    # Remove trailing brand suffix like " – Telegraph" if present
    safe = re.sub(r"\s*[–-]\s*Telegraph\s*$", "", safe, flags=re.IGNORECASE)
    if safe in {"", ".", ".."}:
        safe = "telegraph"
    target = base_dir / safe
    target.mkdir(parents=True, exist_ok=True)
    return target


def download_with_retry(url: str, dest_path: Path, timeout: float, headers: dict[str, str], retries: int, backoff: float) -> Path:
    import requests

    if retries < 1:
        raise ValueError("At least one download attempt is required")
    attempt = 1
    while True:
        tmp_path = None
        try:
            with requests.get(url, stream=True, timeout=timeout, headers=headers) as r:
                r.raise_for_status()
                content_type = r.headers.get("Content-Type", "")
                ext = guess_extension_from_content_type(content_type)
                if ext and dest_path.suffix.lower() != ext:
                    dest_path = dest_path.with_suffix(ext)
                with NamedTemporaryFile(dir=dest_path.parent, suffix=".part", delete=False) as f:
                    tmp_path = Path(f.name)
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                os.replace(tmp_path, dest_path)
                tmp_path = None
                return dest_path
        except requests.RequestException:
            if attempt == retries:
                raise
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
        time.sleep(backoff * attempt)
        attempt += 1


def guess_extension_from_content_type(content_type: str) -> str:
    ct = content_type.split(";")[0].strip().lower()
    mapping = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "image/bmp": ".bmp",
        "application/octet-stream": "",  # unknown
    }
    return mapping.get(ct, "")


def build_headers(user_agent: str | None) -> dict[str, str]:
    headers = {
        "User-Agent": user_agent or DEFAULT_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
        "Pragma": "no-cache",
        "Cache-Control": "no-cache",
    }
    return headers


def rewrite_html_with_local_images(html_text: str, url_to_local_name: Dict[str, str], base_url: str) -> str:
    """Replace <img src> with local filenames if present in mapping."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_text, "html.parser")
    article = soup.select_one("#_tl_editor") or soup.select_one(".tl_article_content") or soup
    
    parsed_base = urlparse(base_url)
    base_scheme_netloc = f"{parsed_base.scheme}://{parsed_base.netloc}"
    
    for img in article.find_all("img"):
        src = (img.get("src") or "").strip()
        if not src:
            continue
        if src.startswith("//"):
            src = "https:" + src
        elif src.startswith("/"):
            src = urljoin(base_scheme_netloc, src)
        elif not src.startswith(("http://", "https://")):
            src = urljoin(base_url, src)
        local = url_to_local_name.get(src)
        if local:
            img["src"] = local
    return str(soup)


class ColoredArgumentParser(argparse.ArgumentParser):
    """Use synopsis and example suffixes relative to the current command."""

    def __init__(
        self,
        *args: Any,
        title: str = "",
        synopsis: str = "[options]",
        no_args: str = "",
        examples: tuple[tuple[str, str], ...] = (),
        notes: tuple[str, ...] = (),
        **kwargs: Any,
    ) -> None:
        self.entries: list[tuple[str, argparse.Action]] = []
        super().__init__(*args, **kwargs)
        self.title = title or self.prog
        self.synopsis = synopsis
        self.no_args = no_args
        self.examples = examples
        self.notes = notes

    def add_argument(
        self, *args: Any, group: str = "General", **kwargs: Any
    ) -> argparse.Action:
        """Keep the registered action with its help group."""
        action = super().add_argument(*args, **kwargs)
        self.entries.append((group, action))
        return action

    def print_help(self, file: TextIO | None = None) -> None:
        """Choose colors for the actual destination."""
        stream = sys.stdout if file is None else file
        print(self.format_help(stream), end="", file=stream)

    def format_help(self, stream: TextIO | None = None) -> str:
        """Render registered arguments without changing parsing."""
        width = shutil.get_terminal_size().columns
        stream = sys.stdout if stream is None else stream
        color = (
            stream.isatty()
            and "NO_COLOR" not in os.environ
            and os.getenv("TERM") != "dumb"
        )

        def paint(text: str, code: int = 36) -> str:
            return f"\033[{code}m{text}\033[0m" if color else text

        lines = [paint(self.title, 1)]

        def paragraph(text: str, indent: int = 2, prefix: str = "") -> None:
            wrapped = textwrap.wrap(
                text,
                max(1, width - indent),
                break_long_words=False,
                break_on_hyphens=False,
            )
            for index, line in enumerate(wrapped):
                padding = prefix if prefix and not index else " " * indent
                lines.append(padding + line)

        def heading(name: str) -> None:
            lines.extend(("", paint(name, 1)))

        invocation = f"python3 {self.prog}"
        paragraph(self.description or "", 0)
        heading("Usage")
        usage = f"{invocation} {self.synopsis}".rstrip()
        for line in textwrap.wrap(
            usage, max(1, width - 2), break_long_words=False, break_on_hyphens=False
        ):
            lines.append("  " + paint(line))
        if self.no_args:
            paragraph(f"No arguments: {self.no_args}")

        sections = {"Arguments": {}, "Options": {}}
        for group, action in self.entries:
            if action.help == argparse.SUPPRESS:
                continue
            options = action.option_strings
            section = "Options" if options else "Arguments"
            value = action.metavar or action.dest.upper()
            if isinstance(value, tuple):
                value = " ".join(value)
            elif action.nargs == "?":
                value = f"[{value}]"
            elif action.nargs in ("+", "*"):
                value = f"{value} ..."
                if action.nargs == "*":
                    value = f"[{value}]"
            label = ", ".join(options)
            if action.nargs != 0:
                label = f"{label} {value}".strip()
            summary = action.help or ""
            if "%(" in summary:
                summary = summary % dict(vars(action), prog=self.prog)
            sections[section].setdefault(group, []).append((label, summary))

        for section, groups in sections.items():
            if not groups:
                continue
            heading(section)
            for index, (group, rows) in enumerate(groups.items()):
                if index:
                    lines.append("")
                if group:
                    lines.append("  " + paint(group, 1))
                for label, summary in rows:
                    prefix = "    " + paint(label)
                    if width < 56 or len(label) >= 17 or not summary:
                        lines.append(prefix)
                        paragraph(summary or "", 6)
                    else:
                        paragraph(summary, 21, prefix + " " * (17 - len(label)))

        if self.examples:
            heading("Examples")
            for caption, suffix in self.examples:
                paragraph(caption)
                lines.append("    " + paint(f"{invocation} {suffix}".rstrip()))
        if self.notes or self.epilog:
            heading("Notes")
            for note in self.notes:
                paragraph(note)
            if self.epilog:
                paragraph(self.epilog)
        return "\n".join(lines) + "\n"


def main() -> int:
    """Download an article and signal partial failures to the caller."""
    parser = ColoredArgumentParser(
        title="Telegraph Parser",
        description="Save a telegra.ph article and its images in page order.",
        synopsis="[options] URL",
        no_args="Reports a missing URL (exit 2).",
        examples=(
            (
                "Save an article in the current directory",
                "https://telegra.ph/Example-01-01",
            ),
            (
                "Set the output directory and timeout",
                "--out articles --timeout 30 https://telegra.ph/Example-01-01",
            ),
        ),
        notes=(
            "The article title names the folder containing index.html, readme.txt and the images.",
            "Only access and save content you have permission to use.",
        ),
    )
    parser.add_argument(
        "url", metavar="URL", group="Article", help="Address of the telegra.ph article"
    )
    parser.add_argument(
        "--out",
        dest="out_dir",
        default=".",
        metavar="DIR",
        group="Output",
        help="Choose the root directory (default: current directory)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        metavar="SEC",
        group="Requests",
        help="Set the request timeout in seconds (default: %(default)g)",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=3,
        metavar="N",
        group="Requests",
        help="Limit attempts per image, including the first (default: %(default)s)",
    )
    parser.add_argument(
        "--backoff",
        type=float,
        default=1.5,
        metavar="SEC",
        group="Requests",
        help="Wait this many seconds times the attempt number before retrying (default: %(default)s)",
    )
    parser.add_argument(
        "--ua",
        dest="ua",
        default=None,
        group="Requests",
        metavar="TEXT",
        help="Set the User-Agent header",
    )

    args = parser.parse_args()

    if args.retries < 1:
        parser.error("--retries must be at least 1")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be finite and positive")
    if not math.isfinite(args.backoff) or args.backoff < 0:
        parser.error("--backoff must be finite and nonnegative")

    headers = build_headers(args.ua)

    try:
        html_text = fetch_page(args.url, timeout=args.timeout, headers=headers)
    except (OSError, ValueError) as e:
        print(f"[Error] Failed to fetch page: {e}", file=sys.stderr)
        return 2

    try:
        title_text, image_urls, time_text = parse_title_and_images(html_text, args.url)
        target_dir = ensure_directory(Path(args.out_dir), title_text)
    except (OSError, ValueError) as e:
        print(f"[Error] Failed to prepare article: {e}", file=sys.stderr)
        return 1
    if not image_urls:
        print("[Warning] No images found on the page.", file=sys.stderr)

    failed = False

    # Persist in order: 0001.jpg, 0002.jpg, ...
    width = max(4, len(str(len(image_urls))))
    url_to_local: Dict[str, str] = {}
    for index, img_url in enumerate(image_urls, start=1):
        stem = str(index).zfill(width)
        # Try to guess extension from URL first
        url_ext_match = re.search(r"\.(jpg|jpeg|png|webp|gif|bmp)(?:\?|#|$)", img_url, re.IGNORECASE)
        ext = f".{url_ext_match.group(1).lower()}" if url_ext_match else ".jpg"
        dest = target_dir / f"{stem}{ext}"
        try:
            print(f"[Download] {index}/{len(image_urls)} -> {dest.name}", file=sys.stderr)
            final_path = download_with_retry(img_url, dest, timeout=args.timeout, headers=headers, retries=args.retries, backoff=args.backoff)
            url_to_local[img_url] = final_path.name
        except (OSError, ValueError) as e:
            failed = True
            print(f"[Failed] {img_url} -> {e}", file=sys.stderr)

    # Write readme.txt with url/title/time
    try:
        readme_path = target_dir / "readme.txt"
        with open(readme_path, "w", encoding="utf-8") as f:
            f.write(f"url: {args.url}\n")
            f.write(f"title: {title_text}\n")
            f.write(f"time: {time_text}\n")
    except (OSError, ValueError) as e:
        failed = True
        print(f"[Failed] write readme.txt -> {e}", file=sys.stderr)

    # Save rewritten HTML with local image paths
    try:
        rewritten = rewrite_html_with_local_images(html_text, url_to_local, args.url)
        with open(target_dir / "index.html", "w", encoding="utf-8") as f:
            f.write(rewritten)
    except (OSError, ValueError) as e:
        failed = True
        print(f"[Failed] write index.html -> {e}", file=sys.stderr)

    status = "Completed with errors" if failed else "Done"
    print(f"{status}. Found {len(image_urls)} images, output to: {target_dir}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())


