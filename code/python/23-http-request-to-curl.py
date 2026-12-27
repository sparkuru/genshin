# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import textwrap
from typing import Any, Optional, TextIO


def parse_http_request(request_text: str) -> Optional[dict]:
    """
    Parse HTTP request text into structured data
    ```python
    parse_http_request(
        "GET /api/test HTTP/1.1\\nHost: example.com\\n..."
    )
    
    return = {
        "method": "GET",
        "url": "https://example.com/api/test",
        "headers": {"Host": "example.com", ...},
        "body": ""
    }
    ```
    """
    lines = request_text.strip().split('\n')
    
    if not lines:
        return None
    
    first_line = lines[0].strip()
    match = re.match(r'(\w+)\s+(.+?)\s+HTTP', first_line)
    if not match:
        return None
    
    method = match.group(1)
    path = match.group(2)
    
    headers = {}
    body_start = None
    
    for i, line in enumerate(lines[1:], 1):
        if not line.strip():
            body_start = i + 1
            break
        
        if ':' in line:
            key, value = line.split(':', 1)
            headers[key.strip()] = value.strip()
    
    body = ''
    if body_start and body_start < len(lines):
        body = '\n'.join(lines[body_start:]).strip()
    
    host = headers.get('Host', '')
    protocol = 'https' if 'https' in headers.get('Referer', '').lower() else 'http'
    url = f"{protocol}://{host}{path}"
    
    return {
        'method': method,
        'url': url,
        'headers': headers,
        'body': body
    }


def to_curl(parsed_request: dict, insecure: bool = False, single_line: bool = False) -> Optional[str]:
    """
    Convert parsed request to curl command
    ```python
    to_curl({
        "method": "GET",
        "url": "https://example.com/api/test",
        "headers": {"Cookie": "token=abc"},
        "body": ""
    }, insecure=True, single_line=False)
    
    return = "curl -X GET -k -H \"Cookie: token=abc\" \"https://example.com/api/test\""
    ```
    """
    if not parsed_request:
        return None
    
    curl_parts = ['curl']
    
    curl_parts.append(f"-X {parsed_request['method']}")
    
    if insecure:
        curl_parts.append('-k')
    
    skip_headers = {'Host', 'Content-Length'}
    for key, value in parsed_request['headers'].items():
        if key not in skip_headers:
            escaped_value = value.replace('"', '\\"')
            curl_parts.append(f'-H "{key}: {escaped_value}"')
    
    if parsed_request['body']:
        escaped_body = parsed_request['body'].replace("'", "'\\''")
        curl_parts.append(f"--data '{escaped_body}'")
    
    curl_parts.append(f'"{parsed_request["url"]}"')
    
    if single_line:
        return ' '.join(curl_parts)
    else:
        return ' \\\n  '.join(curl_parts)


def read_input(input_file: Optional[str] = None) -> str:
    """
    Read request text from file or stdin
    ```python
    read_input("/tmp/request.txt")
    return = "GET /api/test HTTP/1.1\\n..."
    ```
    """
    if input_file:
        with open(input_file, "r", encoding="utf-8") as f:
            return f.read()
    if sys.stdin.isatty():
        print("Paste HTTP request below (press Ctrl+D when done):", file=sys.stderr)
    return sys.stdin.read()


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
    script_name = os.path.basename(sys.argv[0])
    parser = ColoredArgumentParser(
        title="HTTP Request to curl",
        description="Convert a raw HTTP request to a curl command.",
        synopsis="[options] [FILE]",
        no_args="Reads a request from stdin. Press Ctrl+D after pasting in a terminal.",
        examples=(
            ("Read a request file", "request.txt"),
            (
                "Skip certificate verification for a self-signed certificate",
                "-k request.txt",
            ),
            ("Print a single line", "-s request.txt"),
            ("Combine both flags", "-k -s request.txt"),
            ("Paste a request and press Ctrl+D", ""),
            ("Redirect a file to stdin", "< request.txt"),
        ),
        notes=(
            "Use a raw request from Burp Suite or browser developer tools.",
            "The Host header supplies the host. A Referer containing https selects HTTPS, otherwise HTTP is used.",
            f"Pipe clipboard text with xclip -o | python3 {script_name}",
        ),
    )
    parser.add_argument(
        "input_file",
        nargs="?",
        metavar="FILE",
        group="Input",
        help="Read a raw HTTP request from a file (default: stdin)",
    )
    parser.add_argument(
        "-k",
        "--insecure",
        action="store_true",
        group="curl output",
        help="Add -k to skip TLS certificate verification",
    )
    parser.add_argument(
        "-s",
        "--single-line",
        action="store_true",
        group="curl output",
        help="Print one line (default: multiple lines)",
    )
    parser.add_argument(
        "--log",
        action="store_true",
        group="Diagnostics",
        help="Show a traceback on unexpected errors",
    )

    args = parser.parse_args()
    
    try:
        request_text = read_input(args.input_file)
        
        parsed = parse_http_request(request_text)
        
        if not parsed:
            print("Error: Invalid request format", file=sys.stderr)
            return 1
        
        curl_cmd = to_curl(parsed, insecure=args.insecure, single_line=args.single_line)
        
        if curl_cmd:
            print(curl_cmd)
            return 0
        else:
            print("Error: Failed to convert to curl", file=sys.stderr)
            return 1
            
    except KeyboardInterrupt:
        print("Operation cancelled by user", file=sys.stderr)
        return 130
    except Exception as e:
        if args.log:
            import traceback
            traceback.print_exc()
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
