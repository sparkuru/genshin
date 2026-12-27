# -*- coding: utf-8 -*-
"""Encode, decode, and hash text or files from one command-line interface."""

import argparse
import base64
import binascii
import hashlib
import os
import re
import shutil
import sys
import textwrap
import traceback
from pathlib import Path
from typing import Any, Sequence, TextIO
from urllib.parse import quote_plus, unquote_plus


class CLIStyle:
    """CLI tool unified style config."""

    COLORS = {
        "TITLE": 7,
        "SUB_TITLE": 2,
        "CONTENT": 3,
        "EXAMPLE": 7,
        "WARNING": 4,
        "ERROR": 2,
    }

    @staticmethod
    def color(text: str = "", color: int = COLORS["CONTENT"], *, stream: TextIO | None = None) -> str:
        """Return text wrapped in the configured ANSI color."""
        if stream is None:
            stream = sys.stdout
        if not stream.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
            return text
        color_table = {
            0: "{}",
            1: "\033[1;30m{}\033[0m",
            2: "\033[1;31m{}\033[0m",
            3: "\033[1;32m{}\033[0m",
            4: "\033[1;33m{}\033[0m",
            5: "\033[1;34m{}\033[0m",
            6: "\033[1;35m{}\033[0m",
            7: "\033[1;36m{}\033[0m",
            8: "\033[1;37m{}\033[0m",
        }
        return color_table[color].format(text)

    @staticmethod
    def color_bytes(data: bytes, color: int = COLORS["CONTENT"]) -> bytes:
        """Return bytes wrapped in ANSI color codes without changing their content."""
        prefix, suffix = CLIStyle.color("\x00", color).split("\x00")
        return prefix.encode("ascii") + data + suffix.encode("ascii")


class ColoredArgumentParser(argparse.ArgumentParser):
    """Use synopsis and example suffixes relative to the current command."""

    def __init__(
        self,
        *args: Any,
        title: str = "",
        synopsis: str = "[options]",
        no_args: str = "",
        group: str = "",
        examples: tuple[tuple[str, str], ...] = (),
        notes: tuple[str, ...] = (),
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.title = title or self.prog
        self.synopsis = synopsis
        self.no_args = no_args
        self.group = group
        self.examples = examples
        self.notes = notes

    def print_help(self, file: TextIO | None = None) -> None:
        """Choose colors for the actual destination."""
        stream = sys.stdout if file is None else file
        print(self.format_help(stream), end="", file=stream)

    def format_help(self, stream: TextIO | None = None) -> str:
        """Render registered arguments and command aliases without changing parsing."""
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

        sections = {"Commands": {}, "Arguments": {}, "Options": {}}
        for action in self._actions:
            if action.help == argparse.SUPPRESS:
                continue
            if action.nargs == argparse.PARSER and action.choices:
                summaries = {a.dest: a.help for a in action._choices_actions}
                aliases = {}
                for name, child in action.choices.items():
                    aliases.setdefault(child, []).append(name)
                for child, names in aliases.items():
                    summary = summaries.get(names[0]) or child.description
                    if summary != argparse.SUPPRESS:
                        rows = sections["Commands"].setdefault(child.group, [])
                        rows.append((", ".join(names), summary))
                continue
            options = action.option_strings
            section = "Options" if options else "Arguments"
            group = action.container.title
            if group in ("positional arguments", "options", "optional arguments"):
                group = ""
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


def read_input(value: str | None, file_path: str | None) -> bytes:
    """Read input bytes from a value, a file, or standard input."""
    if file_path:
        return Path(file_path).read_bytes()
    if value == "-":
        return sys.stdin.buffer.read()
    if value is None:
        raise ValueError("Provide TEXT, --file PATH, or '-' for standard input.")
    return value.encode("utf-8")


def decode_base64(data: bytes) -> bytes | None:
    """Return decoded Base64 bytes when data is canonical Base64, else None."""
    compact_data = b"".join(data.split())
    if not compact_data:
        return None
    padding = b"=" * (-len(compact_data) % 4)
    try:
        decoded_data = base64.b64decode(compact_data + padding, validate=True)
    except (binascii.Error, ValueError):
        return None
    if base64.b64encode(decoded_data).rstrip(b"=") != compact_data.rstrip(b"="):
        return None
    return decoded_data


def process_base64(data: bytes, direction: str) -> bytes:
    """Encode or decode Base64 data according to the selected direction."""
    decoded_data = decode_base64(data)
    if direction == "decode":
        if decoded_data is None:
            raise ValueError("Input is not valid Base64 data.")
        return decoded_data
    if direction == "auto" and decoded_data is not None and (
        b"=" in data or _is_utf8(decoded_data)
    ):
        return decoded_data
    return base64.b64encode(data)


def has_url_encoding(text: str) -> bool:
    """Return whether text contains percent-encoded URL data."""
    return bool(re.search(r"%(?:[0-9A-Fa-f]{2})", text))


def _is_utf8(data: bytes) -> bool:
    """Return whether data can be represented as UTF-8 text."""
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def process_url(text: str, function: str, direction: str) -> str:
    """Encode or decode a URL component according to the selected direction."""
    should_decode = direction == "decode" or (
        direction == "auto" and has_url_encoding(text)
    )
    if function == "urlencode" and direction == "decode":
        raise ValueError("urlencode does not accept --decode; use urldecode instead.")
    if function == "urldecode" and direction == "encode":
        raise ValueError("urldecode does not accept --encode; use urlencode instead.")
    return unquote_plus(text) if should_decode else quote_plus(text)


def has_unicode_escape(text: str) -> bool:
    """Return whether text contains a supported Unicode escape sequence."""
    return bool(re.search(r"\\(?:u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8})", text))


def encode_unicode(text: str) -> str:
    """Encode non-ASCII characters as Unicode escape sequences."""
    return text.encode("unicode_escape").decode("ascii")


def decode_unicode(text: str) -> str:
    """Decode Unicode escapes without changing ordinary non-ASCII characters."""
    pattern = re.compile(r"\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})")

    def replace_escape(match: re.Match[str]) -> str:
        """Convert one Unicode escape match to its character."""
        code_point = int(match.group(1) or match.group(2), 16)
        return chr(code_point)

    return pattern.sub(replace_escape, text)


def process_unicode(text: str, direction: str) -> str:
    """Encode or decode Unicode escapes according to the selected direction."""
    should_decode = direction == "decode" or (
        direction == "auto" and has_unicode_escape(text)
    )
    return decode_unicode(text) if should_decode else encode_unicode(text)


def calculate_hashes(data: bytes) -> str:
    """Return the requested digest values in a stable, readable format."""
    algorithms = ("md5", "sha1", "sha256", "sha512")
    return "\n".join(
        f"{algorithm.upper():<6}  {hashlib.new(algorithm, data).hexdigest()}"
        for algorithm in algorithms
    )


def colorize_hash_output(data: bytes) -> bytes:
    """Color hash labels, separators, and digest values independently."""
    colored_lines = []
    for line in data.decode("ascii").splitlines():
        algorithm, separator, digest = line[:6], line[6:8], line[8:]
        colored_lines.append(
            "".join(
                (
                    CLIStyle.color(algorithm, CLIStyle.COLORS["TITLE"]),
                    CLIStyle.color(separator, 1),
                    CLIStyle.color(digest, CLIStyle.COLORS["CONTENT"]),
                )
            )
        )
    return "\n".join(colored_lines).encode("ascii")


def write_output(
    data: bytes, output_path: str | None, plain: bool, is_hash: bool
) -> None:
    """Write raw file output or optionally colorized standard output."""
    if output_path:
        Path(output_path).write_bytes(data)
        message = f"Saved output to: {output_path}\n"
        sys.stdout.write(message if plain else CLIStyle.color(message, CLIStyle.COLORS["CONTENT"]))
        return
    if plain or not sys.stdout.isatty():
        output_data = data
    elif is_hash:
        output_data = colorize_hash_output(data)
    else:
        output_data = CLIStyle.color_bytes(data, CLIStyle.COLORS["CONTENT"])
    sys.stdout.buffer.write(output_data)


def add_input_arguments(parser: argparse.ArgumentParser) -> None:
    """Add common text and file input arguments to a subcommand parser."""
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "text",
        nargs="?",
        metavar="TEXT",
        help="Literal text, or '-' for standard input.",
    )
    input_group.add_argument(
        "-f",
        "--file",
        metavar="PATH",
        help="Read input bytes from a file.",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="PATH",
        help="Write the result to a file.",
    )
    parser.add_argument(
        "-p",
        "--plain",
        action="store_true",
        help="Disable terminal colors. Redirected output is always plain.",
    )


def add_direction_arguments(parser: argparse.ArgumentParser) -> None:
    """Add explicit direction choices for automatic transformations."""
    direction_group = parser.add_mutually_exclusive_group()
    direction_group.add_argument(
        "--encode",
        action="store_const",
        const="encode",
        dest="direction",
        help="Force encoding.",
    )
    direction_group.add_argument(
        "--decode",
        action="store_const",
        const="decode",
        dest="direction",
        help="Force decoding.",
    )
    parser.set_defaults(direction="auto")


def create_parser() -> argparse.ArgumentParser:
    """Create the command-line parser and all supported subcommands."""
    parser = ColoredArgumentParser(
        title="EZ Encoder",
        description="Encode, decode or hash text and files.",
        synopsis="[--log] FUNCTION ...",
        no_args="Show this help and exit.",
        examples=(
            ("Encode text", "base64 'hello world'"),
            ("Hash a file", "hash --file archive.tar.gz"),
        ),
        notes=("Run FUNCTION --help to view command-specific options.",),
    )
    parser.add_argument(
        "--log", action="store_true", help="Show tracebacks for unexpected errors."
    )
    subparsers = parser.add_subparsers(
        dest="function", required=True, metavar="FUNCTION"
    )
    synopsis = "[options] (TEXT | -f PATH)"

    for name, description, examples, hint in (
        (
            "base64",
            "Encode data or decode canonical Base64 automatically.",
            [
                ("Encode text", "'hello world'"),
                ("Decode to a file", "SGVsbG8= -o hello.txt"),
            ],
            "Use --encode or --decode when input is ambiguous.",
        ),
        (
            "urlencode",
            "Encode URL components or automatically decode percent-encoded input.",
            [("Encode a query", "'name=Ada Lovelace'")],
            "Use --encode for literal percent escapes. Only urldecode accepts --decode.",
        ),
        (
            "urldecode",
            "Decode percent escapes or automatically encode ordinary text.",
            [("Decode a query", "'name%3DAda+Lovelace'")],
            "Use --decode to decode plus signs as spaces. Only urlencode accepts --encode.",
        ),
        (
            "unicode",
            "Escape non-ASCII text or decode Unicode escapes automatically.",
            [("Encode text", "'café'"), ("Decode escapes", r"'\u4f60\u597d'")],
            "Use --encode or --decode when input is ambiguous.",
        ),
    ):
        command_parser = subparsers.add_parser(
            name,
            group="Encoding and decoding",
            description=description,
            help=description,
            synopsis=synopsis,
            examples=tuple(examples),
            notes=(hint,),
        )
        add_input_arguments(command_parser)
        add_direction_arguments(command_parser)

    hash_parser = subparsers.add_parser(
        "hash",
        group="Checksums",
        description="Calculate MD5, SHA-1, SHA-256, and SHA-512.",
        synopsis=synopsis,
        examples=(
            ("Hash text", "'hello world'"),
            ("Hash a file", "--file archive.tar.gz"),
        ),
    )
    add_input_arguments(hash_parser)
    return parser


def run_command(arguments: argparse.Namespace) -> bytes:
    """Run the selected command and return its raw output bytes."""
    input_data = read_input(arguments.text, arguments.file)
    if arguments.function == "hash":
        return calculate_hashes(input_data).encode("utf-8")
    if arguments.function == "base64":
        return process_base64(input_data, arguments.direction)

    try:
        input_text = input_data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{arguments.function} requires UTF-8 text input.") from error

    if arguments.function in ("urlencode", "urldecode"):
        return process_url(input_text, arguments.function, arguments.direction).encode("utf-8")
    return process_unicode(input_text, arguments.direction).encode("utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, run the selected operation, and write the result."""
    parser = create_parser()
    command_arguments = list(sys.argv[1:] if argv is None else argv)
    if not command_arguments:
        parser.print_help()
        return 0
    arguments = parser.parse_args(command_arguments)
    try:
        output_data = run_command(arguments)
        write_output(
            output_data,
            arguments.output,
            arguments.plain,
            arguments.function == "hash",
        )
    except FileNotFoundError as error:
        sys.stderr.write(CLIStyle.color(f"Error: File not found: {error.filename}\n", CLIStyle.COLORS["ERROR"], stream=sys.stderr))
        return 1
    except (OSError, ValueError) as error:
        sys.stderr.write(CLIStyle.color(f"Error: {error}\n", CLIStyle.COLORS["ERROR"], stream=sys.stderr))
        return 1
    except Exception as error:
        if arguments.log:
            traceback.print_exc()
        sys.stderr.write(CLIStyle.color(f"Error: {error}\n", CLIStyle.COLORS["ERROR"], stream=sys.stderr))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
