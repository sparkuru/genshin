# -*- coding: utf-8 -*-
# pip install argparse

from __future__ import annotations

import argparse
import base64
import hashlib
import os
import shutil
import subprocess
import sys
import textwrap
from time import time
from typing import Any, List, Optional, TextIO

# Global debug level
DEBUG_MODE = False

# Constants
DEFAULT_PASSWORD_LENGTH = 15
DEFAULT_SALT_FILE = "salt"
DEFAULT_CHAR_SET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-#."
CHARSET_DIGITS = "0123456789"
CHARSET_LOWERCASE = "abcdefghijklmnopqrstuvwxyz"
CHARSET_UPPERCASE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CHARSET_LETTERS = CHARSET_LOWERCASE + CHARSET_UPPERCASE
CHARSET_ALNUM = CHARSET_DIGITS + CHARSET_LETTERS
CHARSET_PRESET_ORDER = ["1", "2", "3", "4", "5"]
CHARSET_PRESET_VALUES = {
    "1": CHARSET_DIGITS,
    "2": CHARSET_LETTERS,
    "3": CHARSET_LOWERCASE,
    "4": CHARSET_UPPERCASE,
    "5": CHARSET_ALNUM,
}
CHARSET_PRESET_DESCRIPTIONS = {
    "1": "digits",
    "2": "lowercase and uppercase letters",
    "3": "lowercase letters",
    "4": "uppercase letters",
    "5": "digits, lowercase, and uppercase letters",
}


class CLIStyle:
    """CLI tool unified style config"""

    COLORS = {
        "TITLE": 7,  # Cyan - Main title
        "SUB_TITLE": 2,  # Red - Subtitle
        "CONTENT": 3,  # Green - Normal content
        "EXAMPLE": 7,  # Cyan - Example
        "WARNING": 4,  # Yellow - Warning
        "ERROR": 2,  # Red - Error
        "PASSWORD": 3,  # Green - Password
        "LENGTH": 4,  # Yellow - Length
        "KEY": 5,  # Purple - Key
        "SALT": 6,  # Cyan - Salt
    }

    @staticmethod
    def color(text: str = "", color: int = COLORS["CONTENT"]) -> str:
        """Unified color processing function"""
        if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
            return text
        color_table = {
            0: "{}",  # No color
            1: "\033[1;30m{}\033[0m",  # Black bold
            2: "\033[1;31m{}\033[0m",  # Red bold
            3: "\033[1;32m{}\033[0m",  # Green bold
            4: "\033[1;33m{}\033[0m",  # Yellow bold
            5: "\033[1;35m{}\033[0m",  # Purple bold
            6: "\033[1;36m{}\033[0m",  # Cyan bold
            7: "\033[1;37m{}\033[0m",  # White bold
        }
        return color_table[color].format(text)


def debug(*args, file=None, append=True, **kwargs) -> None:
    """
    Print debug information with file and line number
    ```python
    debug(
        'Hello',    # Parameter 1
        'World',    # Parameter 2
        file='debug.log',  # Output file path
        append=False,  # Whether to append to file
        **kwargs  # Key-value parameters
    )
    ```
    """
    if not DEBUG_MODE:
        return

    import inspect

    frame = inspect.currentframe().f_back
    file_name = os.path.basename(frame.f_code.co_filename)
    line_no = frame.f_lineno

    message = f"[{file_name}:{line_no}] {' '.join(str(arg) for arg in args)}"
    if kwargs:
        message += f" {kwargs}"

    if file:
        mode = "a" if append else "w"
        with open(file, mode, encoding="utf-8") as f:
            f.write(message + "\n")
    else:
        print(message, file=sys.stderr)


def get_system_uuid() -> str:
    """
    Get system UUID based on platform
    ```python
    uuid = get_system_uuid()

    return = "123e4567-e89b-12d3-a456-426614174000"  # Example UUID
    ```
    """
    try:
        if sys.platform == "win32":
            cmd = "wmic csproduct get UUID"
            uuid = subprocess.check_output(cmd).decode().split("\n")[1].strip()
        elif sys.platform == "linux":
            cmd = "cat /proc/sys/kernel/random/uuid"
            uuid = subprocess.check_output(cmd, shell=True).decode().strip()
        else:
            raise RuntimeError("Unsupported OS")
        if not uuid:
            raise RuntimeError("Empty system UUID")
        return uuid
    except (OSError, subprocess.SubprocessError, UnicodeError, IndexError) as exc:
        raise RuntimeError(f"Error obtaining system UUID: {exc}") from exc


def safe_read_salt(salt_file: str) -> Optional[str]:
    """
    Safely read salt from file
    ```python
    salt = safe_read_salt("salt.txt")

    return = "abc123"  # None only for missing or empty files
    ```
    """
    try:
        with open(salt_file, "r", encoding="utf-8") as file:
            return file.read().strip() or None
    except FileNotFoundError:
        return None


def safe_write_salt(salt_file: str, salt: str) -> bool:
    """
    Safely write salt to file
    ```python
    success = safe_write_salt("salt.txt", "abc123")

    return = True  # Success or False if error
    ```
    """
    try:
        with open(salt_file, "w", encoding="utf-8") as file:
            file.write(salt)
        return True
    except (OSError, UnicodeError) as e:
        debug("Error writing salt file", path=salt_file, error=str(e))
        return False


def generate_salt(uuid: str, key: str) -> str:
    """
    Generate salt from UUID and key
    ```python
    salt = generate_salt("uuid", "key")

    return = "abc123"  # Generated salt
    ```
    """
    salt_sha256_obj = hashlib.sha256(uuid.encode())
    salt_sha256_obj.update(key.encode())
    return salt_sha256_obj.hexdigest()[:16]


def get_salt(uuid: str, key: str, salt_file: str = DEFAULT_SALT_FILE) -> str:
    """
    Get or generate salt
    ```python
    salt = get_salt("uuid", "key", "salt.txt")

    return = "abc123"  # Salt value
    ```
    """
    salt = safe_read_salt(salt_file)
    if salt is not None:
        return salt

    salt = generate_salt(uuid, key)
    if not safe_write_salt(salt_file, salt):
        raise OSError(f"Failed to save salt file: {salt_file}")
    return salt


def generate_password(
    seed: str,
    length: int,
    salt_file: Optional[str] = None,
    char_set: Optional[str] = None,
    must_contain: Optional[str] = None,
) -> str:
    """
    Generate password using seed and salt
    ```python
    password = generate_password("seed", 15, "salt.txt", "abc123")

    return = "aB3#xY7"  # Generated password
    ```
    """
    if salt_file is not None:
        system_uuid = get_system_uuid()
        salt = get_salt(system_uuid, seed, salt_file)
        salt = base64.b64encode(salt.encode()).decode("utf-8")
    else:
        salt = seed

    # Ensure must_contain characters are in the character set
    if must_contain:
        if char_set:
            # Add missing required characters to the character set
            missing_chars = [c for c in must_contain if c not in char_set]
            if missing_chars:
                char_set += "".join(missing_chars)
        else:
            # If no custom character set, add required characters to default set
            char_set = DEFAULT_CHAR_SET
            missing_chars = [c for c in must_contain if c not in char_set]
            if missing_chars:
                char_set += "".join(missing_chars)
    else:
        # If no must_contain, use provided char_set or default
        char_set = char_set if char_set else DEFAULT_CHAR_SET

    # Generate a deterministic sequence of passwords until we find one with all required characters
    attempt = 0
    while True:
        password = ""
        current_seed = f"{seed}_{attempt}"  # Use attempt as part of the seed
        valid_chars = char_set
        char_set_length = len(valid_chars)

        # Debug output for character set
        if DEBUG_MODE:
            debug(f"Using character set: {valid_chars}")

        while len(password) < length:
            # Generate hash
            hash_bytes = hashlib.sha256(current_seed.encode()).digest()
            hash_bytes = hashlib.pbkdf2_hmac("sha256", hash_bytes, salt.encode(), 10000)

            # Convert hash bytes to indices in our character set
            for byte in hash_bytes:
                if len(password) >= length:
                    break
                # Use modulo to get an index within our character set
                index = byte % char_set_length
                password += valid_chars[index]

            current_seed = hash_bytes.hex()

        # Check if password contains all required characters
        if must_contain:
            if all(char in password for char in must_contain):
                return password
            if DEBUG_MODE:
                debug(f"Attempt {attempt + 1}: Password missing required characters")
        else:
            return password

        attempt += 1
        if attempt >= 1000:  # Increased max attempts since we're deterministic now
            raise ValueError(
                "Failed to generate password with required characters after maximum attempts"
            )


def dedupe_chars(chars: str) -> str:
    """
    Remove duplicate characters while preserving order
    ```python
    chars = dedupe_chars("aabbcc")

    return = "abc"
    ```
    """
    return "".join(dict.fromkeys(chars))


def format_charset_preset_help() -> str:
    """
    Format charset preset help text
    ```python
    help_text = format_charset_preset_help()

    return = "1=digits; 2=lowercase and uppercase letters"
    ```
    """
    return "; ".join(
        f"{key}={CHARSET_PRESET_DESCRIPTIONS[key]}"
        for key in CHARSET_PRESET_ORDER
    )


def parse_charset_presets(presets: Optional[List[str]]) -> Optional[str]:
    """
    Parse charset preset options into a character set
    ```python
    char_set = parse_charset_presets(["1,3"])

    return = "0123456789abcdefghijklmnopqrstuvwxyz"
    ```
    """
    if not presets:
        return None

    chars = ""
    for preset_group in presets:
        for preset in preset_group.split(","):
            preset = preset.strip()
            if not preset:
                continue
            if preset not in CHARSET_PRESET_VALUES:
                raise ValueError(
                    f"Invalid charset preset '{preset}'. Use {format_charset_preset_help()}"
                )
            chars += CHARSET_PRESET_VALUES[preset]

    if not chars:
        raise ValueError(f"No charset preset selected. Use {format_charset_preset_help()}")

    return dedupe_chars(chars)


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
    """
    Main program entry point
    ```python
    exit_code = main()

    return = 0  # Success or non-zero for error
    ```
    """
    parser = ColoredArgumentParser(
        title="Password Generator",
        description="Generate a password from a seed and a character set.",
        synopsis="[options]",
        no_args=f"Uses the current timestamp to generate a {DEFAULT_PASSWORD_LENGTH}-character password.",
        examples=(
            ("Use a key with the default settings", "-k mykey"),
            ("Set the length", "-k mykey -l 20"),
            ("Use a salt file", "-k mykey -s custom_salt.txt"),
            ("Choose a custom character set", "-k mykey --char abc123"),
            ("Use digits only", "-k mykey --charset 1"),
            ("Combine digits and lowercase letters", "-k mykey --charset 1,3"),
            (
                "Add symbols and require an exclamation mark",
                "-k mykey --charset_append '!@#$%^&*' --must '!'",
            ),
        ),
        notes=(
            "Key examples include 192.168.1.100:3306/root and file/a_7z_file.7z.",
            "Choose either --char or --charset. Separate presets with commas or spaces.",
            f"Presets: {format_charset_preset_help()}.",
        ),
    )
    parser.add_argument(
        "-k",
        "--key",
        type=str,
        group="Generation",
        help="Set the seed (default: current timestamp)",
    )
    parser.add_argument(
        "-l",
        "--length",
        type=int,
        default=DEFAULT_PASSWORD_LENGTH,
        group="Generation",
        help="Set a positive length (default: %(default)s)",
    )
    parser.add_argument(
        "-s",
        "--salt",
        type=str,
        metavar="FILE",
        group="Generation",
        help="Read or create a salt file (default: none)",
    )
    parser.add_argument(
        "--char",
        type=str,
        metavar="CHARS",
        group="Characters",
        help="Set the available characters",
    )
    parser.add_argument(
        "--charset",
        nargs="+",
        metavar="PRESET",
        group="Characters",
        help="Combine numbered presets listed below",
    )
    parser.add_argument(
        "--charset_append",
        type=str,
        metavar="CHARS",
        group="Characters",
        help="Extend the selected or default character set",
    )
    parser.add_argument(
        "--must",
        type=str,
        metavar="CHARS",
        group="Characters",
        help="Include each of these characters at least once",
    )
    parser.add_argument(
        "--log", action="store_true", group="Diagnostics", help="Enable debug logging"
    )

    args = parser.parse_args()
    if sys.platform == "win32":
        from colorama import init as colorama_init

        colorama_init(autoreset=True)

    if args.length < 1:
        parser.error("--length must be positive")
    if args.must and len(set(args.must)) > args.length:
        parser.error("--length is too short for the distinct --must characters")

    # Set global debug mode
    global DEBUG_MODE
    previous_debug = DEBUG_MODE
    DEBUG_MODE = args.log

    try:
        # Generate password
        key_seed = args.key if args.key else str(time())

        # Handle character set
        if args.char and args.charset:
            parser.error("Use either --char or --charset, not both")

        char_set = args.char
        if args.charset:
            try:
                char_set = parse_charset_presets(args.charset)
            except ValueError as exc:
                parser.error(str(exc))

        if args.charset_append:
            if char_set:
                char_set = char_set + args.charset_append
            else:
                char_set = DEFAULT_CHAR_SET + args.charset_append
            char_set = dedupe_chars(char_set)
            if DEBUG_MODE:
                debug(f"Final character set: {char_set}")

        password = generate_password(
            key_seed, args.length, args.salt, char_set, args.must
        )

        # Display results
        print("Generated password with:")
        print(f"| password: {CLIStyle.color(password, CLIStyle.COLORS['PASSWORD'])}")
        print(
            f"| length: {CLIStyle.color(str(len(password)), CLIStyle.COLORS['LENGTH'])}"
        )
        print(f"| key: {CLIStyle.color(key_seed, CLIStyle.COLORS['KEY'])}")
        print(
            f"| salt_file: {CLIStyle.color(args.salt if args.salt else 'None', CLIStyle.COLORS['SALT'])}"
        )

        return 0

    except KeyboardInterrupt:
        print("Operation cancelled by user", file=sys.stderr)
        return 130
    except Exception as e:
        if DEBUG_MODE:
            import traceback

            traceback.print_exc()
        print(f"Error: {e}", file=sys.stderr)
        return 1
    finally:
        DEBUG_MODE = previous_debug


if __name__ == "__main__":
    sys.exit(main())
