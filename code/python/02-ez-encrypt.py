# -*- coding: utf-8 -*-
# pip install argparse cryptography
# don't need to specify the salt file when decrypt, because the salt is in the file, it conform to the standard.

from __future__ import annotations

import argparse
import base64
import binascii
import os
import shutil
import subprocess
import sys
import textwrap
from getpass import getpass
from typing import Any, Callable, List, Optional, TextIO, Tuple


def color(text: str = "", color: int = 1) -> str:
    """
    Returns the corresponding console ANSI color
    """
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
        return text
    color_table = {
        0: "\033[1;30m{}\033[0m",  # 黑色加粗
        1: "\033[1;31m{}\033[0m",  # 红色加粗
        2: "\033[1;32m{}\033[0m",  # 绿色加粗
        3: "\033[1;33m{}\033[0m",  # 黄色加粗
        4: "\033[1;34m{}\033[0m",  # 蓝色加粗
        5: "\033[1;35m{}\033[0m",  # 紫色加粗
        6: "\033[1;36m{}\033[0m",  # 青色加粗
        7: "\033[1;37m{}\033[0m",  # 白色加粗
    }
    return color_table[color].format(text)


def derive_key(password: str, salt: bytes) -> bytes:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=10000,
        backend=default_backend(),
    )
    return kdf.derive(password.encode())


def pad_salt(salt: bytes, desired_length: int = 16) -> bytes:
    if len(salt) < desired_length:
        salt += b"\x00" * (desired_length - len(salt))
    elif len(salt) > desired_length:
        salt = salt[:desired_length]
    return salt


def encrypt_file(input_path: str, output_path: str, password: str, salt: bytes) -> None:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    salt = pad_salt(salt)
    key = derive_key(password, salt)
    initialization_vector = salt[:16]
    cipher = Cipher(
        algorithms.AES(key), modes.CBC(initialization_vector), backend=default_backend()
    )
    encryptor = cipher.encryptor()

    with open(input_path, "rb") as f:
        data = f.read()

    # AES byte padding
    padding_length = 16 - len(data) % 16
    data += bytes([padding_length] * padding_length)

    cipher_text = encryptor.update(data) + encryptor.finalize()

    # Base64 encode the cipher text
    encoded_cipher_text = base64.b64encode(cipher_text)

    # Base64 encode the entire content (salt + cipher_text)
    full_content = salt + encoded_cipher_text
    encoded_full_content = base64.b64encode(full_content)

    with open(output_path, "wb") as f:
        f.write(encoded_full_content)


def decrypt_file(input_path: str, output_path: str, password: str) -> None:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    file_size = os.path.getsize(input_path)
    if (
        file_size < 4
    ):  # Minimum base64 encoded size for salt (16 bytes -> ~24 base64 chars)
        raise ValueError(
            f"{color('File size abnormal, might not be a valid encrypted file', 1)}"
        )

    with open(input_path, "rb") as f:
        try:
            # Read the entire base64 encoded content
            encoded_content = f.read()

            if not encoded_content:
                raise ValueError(
                    f"{color('Invalid file format, might not be a valid encrypted file', 1)}"
                )

            # Base64 decode the entire content
            try:
                decoded_content = base64.b64decode(encoded_content)
            except binascii.Error:
                raise ValueError(
                    f"{color('Invalid base64 encoding, might not be a valid encrypted file', 1)}"
                )

            # Extract salt (first 16 bytes) and encoded cipher text
            if len(decoded_content) < 16:
                raise ValueError(
                    f"{color('Invalid file format, insufficient data for salt', 1)}"
                )

            salt_read = decoded_content[:16]
            encoded_cipher_text = decoded_content[16:]

            if not encoded_cipher_text:
                raise ValueError(
                    f"{color('Invalid file format, no cipher text found', 1)}"
                )

            # Base64 decode the cipher text
            try:
                cipher_text = base64.b64decode(encoded_cipher_text)
            except binascii.Error:
                raise ValueError(
                    f"{color('Invalid base64 encoding in cipher text', 1)}"
                )

            salt_read = pad_salt(salt_read)
            key = derive_key(password, salt_read)
            initialization_vector = salt_read[:16]
            cipher = Cipher(
                algorithms.AES(key),
                modes.CBC(initialization_vector),
                backend=default_backend(),
            )
            decryptor = cipher.decryptor()
            data = decryptor.update(cipher_text) + decryptor.finalize()

            if not data:
                raise ValueError("Invalid file format, empty cipher text")
            padding_length = data[-1]
            if padding_length > 16 or padding_length < 1:
                raise ValueError(f"{color('Decryption failed: invalid padding', 1)}")

            data = data[:-padding_length]
        except ValueError as exc:
            raise ValueError(f"Cannot decrypt {input_path}: {exc}") from exc

        with open(output_path, "wb") as f:
            f.write(data)


def process_directory(
    directory: str,
    func: Callable[..., None],
    output_dir: str,
    password: str,
    recursive: bool,
    salt: Optional[bytes] = None,
) -> Tuple[List[str], List[str]]:
    """Return processed files and visited subdirectories for optional cleanup."""
    processed, subdirs = [], []

    def walk_error(error: OSError) -> None:
        raise error

    source = os.path.normcase(os.path.realpath(directory))
    target = os.path.normcase(os.path.realpath(output_dir))
    if source == target or target.startswith(os.path.join(source, "")):
        raise ValueError("Output directory must be outside the input directory")
    for root, dirs, files in os.walk(directory, onerror=walk_error):
        relative = os.path.relpath(root, directory)
        if relative != ".":
            subdirs.append(root)
        os.makedirs(os.path.join(output_dir, relative), exist_ok=True)
        for file in files:
            input_path = os.path.join(root, file)
            rel_path = os.path.relpath(input_path, directory)
            output_path = os.path.join(output_dir, rel_path)
            if os.path.exists(output_path) and os.path.samefile(input_path, output_path):
                raise ValueError("Input and output refer to the same file")
            if func == encrypt_file:
                func(input_path, output_path, password, salt)
            else:  # decrypt_file
                func(input_path, output_path, password)
            processed.append(input_path)
        if not recursive:
            break
    return processed, subdirs


def get_system_uuid() -> str:
    try:
        if sys.platform == "win32":
            cmd = "wmic csproduct get UUID"
            uuid = subprocess.check_output(cmd).decode().split("\n")[1].strip()
        elif sys.platform == "linux":
            cmd = "cat /proc/sys/kernel/random/uuid"
            uuid = subprocess.check_output(cmd, shell=True).decode().strip()
        elif sys.platform == "darwin":
            cmd = "system_profiler SPHardwareDataType | awk '/UUID/ { print $3; }'"
            uuid = subprocess.check_output(cmd, shell=True).decode().strip()
        else:
            raise RuntimeError("Unsupported OS")
        if not uuid:
            raise RuntimeError("Empty system UUID")
        return uuid
    except (OSError, subprocess.SubprocessError, UnicodeError, IndexError) as exc:
        raise RuntimeError(f"Error obtaining system UUID: {exc}") from exc


def get_salt(key: str, salt_file: str = "salt", is_use_salt: bool = False) -> bytes:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import hashes

    if is_use_salt and os.path.exists(salt_file):
        with open(salt_file, "rb") as file:
            salt = file.read()
            if salt != b"":
                return salt

    uuid = get_system_uuid() if is_use_salt else key
    salt_sha256_obj = hashes.Hash(hashes.SHA256(), backend=default_backend())
    salt_sha256_obj.update(uuid.encode())
    salt_sha256_obj.update(key.encode())
    salt = salt_sha256_obj.finalize()

    if is_use_salt:
        with open(salt_file, "wb") as file:
            file.write(salt[:16])
    return salt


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
    """Parse the CLI and report operational failures."""
    parser = ColoredArgumentParser(
        title="EZ Encrypt",
        description="Encrypt or decrypt files and directories.",
        synopsis="{enc,dec} -i PATH [options]",
        no_args="Reports missing MODE and -i/--input (exit 2).",
        examples=(
            ("Encrypt a file", "enc -i secret.txt"),
            ("Decrypt a file", "dec -i secret.txt.enc"),
            ("Encrypt a directory recursively", "enc -i secret_folder -r"),
            ("Use a custom salt file", "enc -i secret.txt -s my_salt"),
            (
                "Choose an output directory",
                "enc -i secret.txt --output-dir ./encrypted",
            ),
            (
                "Encrypt and delete the source without confirmation",
                "enc -i secret.txt --delete --yes",
            ),
            (
                "Write a directory tree under ./encrypted",
                "enc -i secret_folder -r --output-dir ./encrypted",
            ),
        ),
        notes=(
            "Choose either --output or --output-dir.",
            "Decryption reads the salt from the encrypted file.",
            "Omit --key to enter it at the prompt. Command-line keys may be visible to others.",
        ),
    )
    parser.add_argument(
        "mode",
        choices=["enc", "dec"],
        metavar="MODE",
        group="Operation",
        help="Use enc to encrypt or dec to decrypt",
    )
    parser.add_argument(
        "-i",
        "--input",
        required=True,
        metavar="PATH",
        group="Files",
        help="Input file or directory (required)",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="PATH",
        group="Files",
        help="Set the output file or directory path",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        group="Files",
        help="Include subdirectories",
    )
    parser.add_argument(
        "-d",
        "--delete",
        action="store_true",
        group="Source removal",
        help="Delete processed sources",
    )
    parser.add_argument(
        "--output-dir",
        metavar="DIR",
        group="Files",
        help="Place the output under this directory",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        group="Source removal",
        help="Skip deletion confirmations",
    )
    parser.add_argument(
        "-s",
        "--salt",
        metavar="FILE",
        group="Key and salt",
        help="Read salt from a file or generate it from the key and system UUID if missing or empty",
    )
    parser.add_argument(
        "-k",
        "--key",
        metavar="KEY",
        group="Key and salt",
        help="Use a key file or a literal key",
    )

    args = vars(parser.parse_args())
    if sys.platform == "win32":
        from colorama import init as colorama_init

        colorama_init(autoreset=True)
    if not os.path.exists(args["input"]):
        parser.error("Invalid input file or directory")
    if args["output"] is not None and args["output_dir"] is not None:
        parser.error("Cannot specify both --output and --output-dir options")
    try:
        return _run(args)
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        print(f"Error: {exc or 'Input ended unexpectedly'}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


def _remove_suffix(path: str, suffix: str) -> str:
    return path[:-len(suffix)] if path.endswith(suffix) else path


def _run(args: dict) -> int:
    # Check if key is specified and get its value
    if args["key"] is None:
        password = getpass(color("Please enter key: ", 3))
    else:
        if os.path.exists(args["key"]):
            with open(args["key"], "r") as f:
                password = f.read().strip()
        else:
            password = args["key"]

    if args["mode"] == "dec":
        salt = None
    elif args["salt"] is not None:
        salt = get_salt(password, args["salt"], is_use_salt=True)
    else:
        salt = get_salt(password, is_use_salt=False)

    if os.path.isdir(args["input"]):
        args["input"] = os.path.normpath(args["input"])
        if args["output_dir"] is not None:
            # Use specified output directory
            args["output"] = os.path.join(
                args["output_dir"], os.path.basename(args["input"])
            )
        elif args["output"] is None:
            if args["mode"] == "enc":
                args["output"] = args["input"] + "_enc"
            else:
                base = _remove_suffix(args["input"], "_enc")
                args["output"] = base + "_dec" if not base or os.path.exists(base) else base
        processed, subdirs = process_directory(
            args["input"],
            encrypt_file if args["mode"] == "enc" else decrypt_file,
            args["output"],
            password,
            args["recursive"],
            salt,
        )
    else:
        if args["output_dir"] is not None:
            # Use specified output directory
            if not os.path.exists(args["output_dir"]):
                os.makedirs(args["output_dir"])
            base_name = os.path.basename(args["input"])
            if args["mode"] == "enc":
                output_name = base_name + ".enc"
            else:
                output_name = _remove_suffix(base_name, ".enc")
            args["output"] = os.path.join(args["output_dir"], output_name)
        elif args["output"] is None:
            args["output"] = (
                args["input"] + ".enc"
                if args["mode"] == "enc"
                else _remove_suffix(args["input"], ".enc")
            )
        if os.path.exists(args["output"]) and os.path.samefile(args["input"], args["output"]):
            raise ValueError("Specify an output file different from the input")
        if args["mode"] == "enc":
            encrypt_file(args["input"], args["output"], password, salt)
        else:
            decrypt_file(args["input"], args["output"], password)
        processed, subdirs = [args["input"]], []

    if args["delete"]:
        # Check if output is in the same directory as input (potential risk)
        input_dir = (
            os.path.dirname(os.path.abspath(args["input"]))
            if os.path.isfile(args["input"])
            else os.path.abspath(args["input"])
        )
        output_dir = (
            os.path.dirname(os.path.abspath(args["output"]))
            if os.path.isfile(args["output"])
            else os.path.abspath(args["output"])
        )

        same_directory = input_dir == output_dir

        if same_directory and not args["yes"]:
            print(
                color(
                    "Warning: Source and output are in the same directory. Source file(s) will be deleted after processing.",
                    4,
                )
            )
            response = input(color("Continue? (Y/n): ", 3)).strip().lower()
            if response and response != "y":
                print(color("Operation cancelled", 3))
                return 0

        if not args["yes"]:
            operation = "encryption" if args["mode"] == "enc" else "decryption"
            response = input(color(f"Delete source file after {operation}? (Y/n): ", 3))
            if response.strip().lower() not in ("", "y"):
                print(color("Deletion cancelled", 3))
                return 0
        for path in processed:
            os.remove(path)
        for path in reversed(subdirs):
            os.rmdir(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
