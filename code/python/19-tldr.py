# -*- coding: utf-8 -*-
# pip install toml
# get *.tldr from https://github.com/sparkuru/tldr.git

import argparse
import os
import re
import shlex
import shutil
import sys
import textwrap
from typing import Any, Dict, List, Optional, TextIO, Tuple

DEBUG_MODE = False
TLDR_EXTENSION = ".tldr"
DEFAULT_CONFIG_DIR = os.path.expanduser("~/.config/tldr")
COMMAND_NAMES = {
    "help",
    "list",
    "ls",
    "add",
}
GLOBAL_OPTIONS_WITH_VALUE = {
    "--config-dir",
}
GLOBAL_OPTIONS_WITHOUT_VALUE = {
    "--log",
}
SHELL_ASSIGNMENT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SHELL_COMMAND_WRAPPERS = {
    "command",
    "doas",
    "env",
    "exec",
    "nice",
    "nohup",
    "sudo",
    "time",
}
SHELL_WRAPPER_OPTIONS_WITH_VALUE = {
    "doas": {"-u"},
    "env": {"-C", "--chdir", "-S", "--split-string", "-u", "--unset"},
    "exec": {"-a", "--argv0"},
    "nice": {"-n", "--adjustment"},
    "sudo": {
        "-C",
        "--chdir",
        "--close-from",
        "-D",
        "-g",
        "--group",
        "-p",
        "--prompt",
        "-R",
        "--chroot",
        "-r",
        "--role",
        "-t",
        "--type",
        "-u",
        "--user",
    },
    "time": {"-f", "--format", "-o", "--output"},
}


class CLIStyle:
    """CLI styling and color management"""

    COLORS = {
        "TITLE": 7,
        "SUB_TITLE": 2,
        "CONTENT": 3,
        "EXAMPLE": 7,
        "WARNING": 4,
        "ERROR": 2,
    }

    _COLOR_TABLE = {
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

    @staticmethod
    def color(
        text: str = "", color_code: Optional[int] = None, *, stream: Optional[TextIO] = None
    ) -> str:
        if stream is None:
            stream = sys.stdout
        if not stream.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
            return text
        if color_code is None:
            color_code = CLIStyle.COLORS["CONTENT"]
        return CLIStyle._COLOR_TABLE[color_code].format(text)


def _diagnostic(message: str, *, warning: bool = False) -> None:
    color = CLIStyle.COLORS["WARNING" if warning else "ERROR"]
    print(CLIStyle.color(message, color, stream=sys.stderr), file=sys.stderr)


def debug(
    *args: Any, file: Optional[str] = None, append: bool = True, **kwargs: Any
) -> None:
    """
    Debug logging with file and line number information

    Args:
        *args: Arguments to log
        file: Output file path, None for console output
        append: Whether to append to file
        **kwargs: Key-value parameters to log
    """
    if not DEBUG_MODE:
        return

    import inspect

    frame = inspect.currentframe().f_back
    filename = os.path.basename(frame.f_code.co_filename)
    line_number = frame.f_lineno

    debug_info = f"[{filename}:{line_number}]"
    message_parts = [str(arg) for arg in args]

    if kwargs:
        kwargs_str = ", ".join([f"{k}={v}" for k, v in kwargs.items()])
        message_parts.append(f"({kwargs_str})")

    prefix = debug_info if file else CLIStyle.color(debug_info, 6, stream=sys.stderr)
    message = f"{prefix} {' '.join(message_parts)}"

    if file:
        mode = "a" if append else "w"
        with open(file, mode, encoding="utf-8") as f:
            f.write(message + "\n")
    else:
        print(message, file=sys.stderr)


def _load_toml() -> Any:
    """Only reading and writing configurations requires the TOML package."""
    try:
        import toml
    except ModuleNotFoundError as exc:
        if exc.name != "toml":
            raise
        raise RuntimeError("Install TOML support: pip install toml") from exc
    return toml


def _write_config(path: str, config: Dict[str, Any]) -> None:
    """Serialize before opening the destination to avoid truncation on encode errors."""
    content = _load_toml().dumps(config)
    with open(path, "w", encoding="utf-8") as output:
        output.write(content)


def resolve_config_dir(config_dir: Optional[str] = None) -> str:
    """Resolve the effective config directory, falling back to the default"""
    return config_dir or DEFAULT_CONFIG_DIR


def normalize_args_for_target_fallback(args: List[str]) -> List[str]:
    """Treat the first non-command positional argument as help COMMAND."""
    if not args:
        return args

    normalized_args = []
    index = 0
    while index < len(args):
        arg = args[index]

        if arg == "--":
            return args

        if arg in GLOBAL_OPTIONS_WITH_VALUE:
            normalized_args.append(arg)
            if index + 1 >= len(args):
                return args
            normalized_args.append(args[index + 1])
            index += 2
            continue

        if any(arg.startswith(f"{option}=") for option in GLOBAL_OPTIONS_WITH_VALUE):
            normalized_args.append(arg)
            index += 1
            continue

        if arg in GLOBAL_OPTIONS_WITHOUT_VALUE:
            normalized_args.append(arg)
            index += 1
            continue

        if arg.startswith("-") or arg in COMMAND_NAMES:
            return args

        return [*normalized_args, "help", *args[index:]]

    return args


class ColoredArgumentParser(argparse.ArgumentParser):
    """Use synopsis and example suffixes relative to the current command."""

    def __init__(
        self,
        *args: Any,
        title: str = "",
        synopsis: str = "[options]",
        no_args: str = "",
        group: str = "",
        examples: Tuple[Tuple[str, str], ...] = (),
        notes: Tuple[str, ...] = (),
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.title = title or self.prog
        self.synopsis = synopsis
        self.no_args = no_args
        self.group = group
        self.examples = examples
        self.notes = notes

    def print_help(self, file: Optional[TextIO] = None) -> None:
        """Choose colors for the actual destination."""
        stream = sys.stdout if file is None else file
        print(self.format_help(stream), end="", file=stream)

    def format_help(self, stream: Optional[TextIO] = None) -> str:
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


class TLDRParser:
    """TLDR configuration file parser and formatter"""

    def __init__(self, config_dir: Optional[str] = None) -> None:
        """Initialize parser with configuration directory"""
        self.config_dir = resolve_config_dir(config_dir)
        debug("Initialized TLDRParser", config_dir=self.config_dir)

    @staticmethod
    def _tokenize_shell_command(
        command: str,
    ) -> List[Tuple[str, int, int, str]]:
        """Tokenize shell syntax while preserving source positions."""
        tokens: List[Tuple[str, int, int, str]] = []
        token_start: Optional[int] = None
        quote: Optional[str] = None
        index = 0

        while index < len(command):
            char = command[index]

            if quote:
                if char == "\\" and quote == '"':
                    index += 2 if index + 1 < len(command) else 1
                elif char == quote:
                    quote = None
                    index += 1
                else:
                    index += 1
                continue

            if char in ("'", '"'):
                if token_start is None:
                    token_start = index
                quote = char
                index += 1
                continue

            if char == "\\":
                if token_start is None:
                    token_start = index
                index += 2 if index + 1 < len(command) else 1
                continue

            if char == "\n":
                if token_start is not None:
                    tokens.append((command[token_start:index], token_start, index, "word"))
                    token_start = None
                tokens.append((char, index, index + 1, "separator"))
                index += 1
                continue

            if char.isspace():
                if token_start is not None:
                    tokens.append((command[token_start:index], token_start, index, "word"))
                    token_start = None
                index += 1
                continue

            if char in ";|&()":
                if token_start is not None:
                    tokens.append((command[token_start:index], token_start, index, "word"))
                    token_start = None

                operator_end = index + 1
                if command[index : index + 2] in ("&&", "||", "|&"):
                    operator_end = index + 2
                tokens.append((command[index:operator_end], index, operator_end, "separator"))
                index = operator_end
                continue

            if char in "<>":
                if token_start is not None:
                    tokens.append((command[token_start:index], token_start, index, "word"))
                    token_start = None

                operator_end = index + 1
                while operator_end < len(command) and command[operator_end] in "<>":
                    operator_end += 1
                if operator_end < len(command) and command[operator_end] == "&":
                    operator_end += 1
                    if operator_end < len(command) and command[operator_end] == "-":
                        operator_end += 1
                tokens.append(
                    (command[index:operator_end], index, operator_end, "redirection")
                )
                index = operator_end
                continue

            if token_start is None:
                token_start = index
            index += 1

        if token_start is not None:
            tokens.append((command[token_start:], token_start, len(command), "word"))

        return tokens

    @staticmethod
    def _decode_shell_word(token: str) -> str:
        """Decode one shell word for exact command-name comparison."""
        try:
            words = shlex.split(token, posix=True)
        except ValueError:
            return token
        return words[0] if len(words) == 1 else token

    @staticmethod
    def _matches_command(token: str, target_command: str) -> bool:
        """Return whether a shell word names the target command."""
        token_value = TLDRParser._decode_shell_word(token)
        target_value = target_command.strip()
        if not token_value or not target_value:
            return False
        if token_value == target_value:
            return True
        return "/" not in target_value and os.path.basename(token_value) == target_value

    @staticmethod
    def _is_redirection_file_descriptor(
        tokens: List[Tuple[str, int, int, str]], index: int
    ) -> bool:
        """Return whether a numeric word prefixes a shell redirection."""
        token, _, token_end, token_type = tokens[index]
        if token_type != "word" or not token.isdigit() or index + 1 >= len(tokens):
            return False

        _, next_start, _, next_type = tokens[index + 1]
        return next_type == "redirection" and token_end == next_start

    @staticmethod
    def _wrapper_option_requires_value(wrapper: str, token: str) -> bool:
        """Return whether a wrapper option consumes the next shell word."""
        for option in SHELL_WRAPPER_OPTIONS_WITH_VALUE.get(wrapper, set()):
            if token == option:
                return True
        return False

    @classmethod
    def _find_command_spans(
        cls, command: str, target_command: str
    ) -> List[Tuple[int, int]]:
        """Find matching executable spans in a shell command line."""
        tokens = cls._tokenize_shell_command(command)
        spans: List[Tuple[int, int]] = []
        at_command_start = True
        skip_redirection_word = False
        wrapper_name: Optional[str] = None
        skip_wrapper_word = False

        for index, (token, start, end, token_type) in enumerate(tokens):
            if token_type == "separator":
                at_command_start = True
                skip_redirection_word = False
                wrapper_name = None
                skip_wrapper_word = False
                continue

            if token_type == "redirection":
                skip_redirection_word = True
                continue

            if token_type != "word":
                continue

            if cls._is_redirection_file_descriptor(tokens, index):
                continue

            if skip_redirection_word:
                skip_redirection_word = False
                continue

            if not at_command_start:
                continue

            token_value = cls._decode_shell_word(token)
            if SHELL_ASSIGNMENT_PATTERN.match(token_value):
                continue

            if wrapper_name and skip_wrapper_word:
                skip_wrapper_word = False
                continue

            if wrapper_name and token_value == "--":
                continue

            if wrapper_name and token_value.startswith("-"):
                skip_wrapper_word = cls._wrapper_option_requires_value(
                    wrapper_name, token_value
                )
                continue

            if cls._matches_command(token, target_command):
                spans.append((start, end))
                at_command_start = False
                continue

            wrapper_candidate = os.path.basename(token_value)
            if wrapper_candidate in SHELL_COMMAND_WRAPPERS:
                wrapper_name = wrapper_candidate
                continue

            at_command_start = False

        return spans

    def format_command(
        self, command: str, target_command: Optional[str] = None
    ) -> str:
        """Format a command and highlight only its matching executable."""
        if not command:
            return ""

        target = target_command or ""
        spans = self._find_command_spans(command, target)
        if not spans:
            formatted = CLIStyle.color(command, CLIStyle.COLORS["EXAMPLE"])
            return f"`{formatted}`"

        formatted_parts: List[str] = []
        cursor = 0
        for start, end in spans:
            if cursor < start:
                formatted_parts.append(
                    CLIStyle.color(command[cursor:start], CLIStyle.COLORS["EXAMPLE"])
                )
            formatted_parts.append(
                CLIStyle.color(command[start:end], CLIStyle.COLORS["WARNING"])
            )
            cursor = end

        if cursor < len(command):
            formatted_parts.append(
                CLIStyle.color(command[cursor:], CLIStyle.COLORS["EXAMPLE"])
            )

        return f"`{''.join(formatted_parts)}`"

    def find_config_file(self, command: str) -> Optional[str]:
        """Locate configuration file for specified command"""
        config_file = os.path.join(self.config_dir, f"{command}{TLDR_EXTENSION}")
        debug("Looking for config file", path=config_file)

        if os.path.exists(config_file):
            return config_file

        local_config = f"{command}{TLDR_EXTENSION}"
        if os.path.exists(local_config):
            debug("Found local config file", path=local_config)
            return local_config

        return None

    def parse_config(self, config_file: str) -> Optional[Dict[str, Any]]:
        """Parse TOML configuration file and validate structure"""
        try:
            debug("Parsing config file", path=config_file)
            with open(config_file, "r", encoding="utf-8") as f:
                config = _load_toml().load(f)

            if "meta" not in config:
                _diagnostic(f"Error: Missing 'meta' section in {config_file}")
                return None

            if not isinstance(config["meta"], dict):
                raise ValueError("'meta' must be a table")
            for section in ("hit", "examples"):
                entries = config.get(section, [])
                if not isinstance(entries, list) or not all(
                    isinstance(entry, dict) for entry in entries
                ):
                    raise ValueError(f"'{section}' must be an array of tables")

            if "examples" not in config:
                _diagnostic(
                    f"Warning: No 'examples' section in {config_file}", warning=True
                )
                config["examples"] = []

            debug("Config parsed successfully", examples_count=len(config["examples"]))
            return config

        except (OSError, ValueError, RuntimeError) as e:
            _diagnostic(f"Error parsing config file {config_file}: {e}")
            return None

    def format_output(self, config: Dict[str, Any]) -> str:
        """Format configuration data for terminal display"""
        meta = config.get("meta", {})
        hit = config.get("hit", [])
        examples = config.get("examples", [])

        output = []

        name = meta.get("name", "Unknown")
        description = meta.get("description", "No description available")
        url = meta.get("url", "")

        output.append(
            CLIStyle.color(f"{name}: {description}", CLIStyle.COLORS["TITLE"])
        )
        if url:
            output.append(CLIStyle.color(f"url: {url}", CLIStyle.COLORS["CONTENT"]))
        output.append("")

        if hit:
            output.append(CLIStyle.color("hit:", CLIStyle.COLORS["SUB_TITLE"]))
            output.append("")
            for i, example in enumerate(hit, 1):
                command = example.get("command", "")
                desc = example.get("description", "")

                output.append(
                    CLIStyle.color(f"{i}. {desc}", CLIStyle.COLORS["CONTENT"])
                )
                output.append("  " + self.format_command(command, name))
                output.append("")

        output.append(CLIStyle.color("usage:", CLIStyle.COLORS["SUB_TITLE"]))
        output.append("")

        for i, example in enumerate(examples, 1):
            title = example.get("title", f"Example {i}")
            command = example.get("command", "")
            desc = example.get("description", "")

            output.append(CLIStyle.color(f"{i}. {title}", CLIStyle.COLORS["CONTENT"]))
            if desc:
                output.append(CLIStyle.color(f"   {desc}", CLIStyle.COLORS["CONTENT"]))
            output.append(self.format_command(command, name))
            output.append("")

        return "\n".join(output)


class TLDRTool:
    """Main TLDR application interface"""

    def __init__(self, config_dir: Optional[str] = None) -> None:
        """Initialize TLDR tool with parser"""
        self.parser = TLDRParser(config_dir)
        debug("Initialized TLDRTool")

    def _get_all_commands(self) -> List[str]:
        """Get sorted list of all available command names"""
        if not os.path.exists(self.parser.config_dir):
            return []
        return sorted(
            f[: -len(TLDR_EXTENSION)]
            for f in os.listdir(self.parser.config_dir)
            if f.endswith(TLDR_EXTENSION)
        )

    def _search_commands(self, query: str) -> List[str]:
        """Filter available commands by substring"""
        return [cmd for cmd in self._get_all_commands() if query in cmd]

    @staticmethod
    def _highlight_match(name: str, query: str) -> str:
        """Highlight matching substring in command name (grep-like)"""
        idx = name.find(query)
        if idx == -1:
            return CLIStyle.color(name, CLIStyle.COLORS["CONTENT"])
        before = CLIStyle.color(name[:idx], CLIStyle.COLORS["CONTENT"])
        match = CLIStyle.color(query, CLIStyle.COLORS["WARNING"])
        after = CLIStyle.color(name[idx + len(query) :], CLIStyle.COLORS["CONTENT"])
        return before + match + after

    def _display_matching_commands(self, query: str, matches: List[str]) -> None:
        """Display matching commands with highlighted query"""
        print(CLIStyle.color(f"Commands matching '{query}':", CLIStyle.COLORS["TITLE"]))
        for cmd in matches:
            print(f"  - {self._highlight_match(cmd, query)}")

    def _print_resolve(self, query: str, resolved: str) -> None:
        """Print auto-resolve message with highlighted match"""
        query_hl = CLIStyle.color(query, CLIStyle.COLORS["WARNING"])
        resolved_hl = self._highlight_match(resolved, query)
        arrow = CLIStyle.color("->", CLIStyle.COLORS["CONTENT"])
        quote = CLIStyle.color("'", CLIStyle.COLORS["CONTENT"])
        print(f"{quote}{query_hl}{quote} {arrow} {resolved_hl}")

    def _create_default_config(self, command: str, config_file: str) -> None:
        """Create default TLDR configuration file"""
        default_config = {
            "meta": {
                "name": command,
                "description": f"Quick reference for {command}",
                "url": "",
            },
            "hit": [],
            "examples": [],
        }

        os.makedirs(os.path.dirname(config_file), exist_ok=True)

        _write_config(config_file, default_config)

        debug("Created default config file", path=config_file)

    def add_example(self, command: str, cmd: str, desc: str = "") -> bool:
        """Add command example to configuration file"""
        debug("Adding example", command=command, cmd=cmd)

        config_file = self.parser.find_config_file(command)

        if not config_file:
            config_file = os.path.join(
                self.parser.config_dir, f"{command}{TLDR_EXTENSION}"
            )
            _diagnostic(
                f"Configuration file not found, creating: {config_file}", warning=True
            )
            self._create_default_config(command, config_file)

        try:
            config = self.parser.parse_config(config_file)
            if not config:
                return False

            if "hit" not in config:
                config["hit"] = []

            new_example = {
                "command": cmd,
                "description": desc,
            }

            config["hit"].append(new_example)

            _write_config(config_file, config)

            print(
                CLIStyle.color(
                    f"Successfully added example to {command}{TLDR_EXTENSION}",
                    CLIStyle.COLORS["CONTENT"],
                )
            )
            return True

        except Exception as e:
            _diagnostic(f"Error adding example: {str(e)}")
            return False

    def delete_hit(self, command: str, index: int) -> bool:
        """Delete hit entry at specified index"""
        debug("Deleting hit entry", command=command, index=index)

        config_file = self.parser.find_config_file(command)
        if not config_file:
            _diagnostic(f"Error: No configuration found for command '{command}'")
            return False

        try:
            config = self.parser.parse_config(config_file)
            if not config:
                return False

            if "hit" not in config or not config["hit"]:
                _diagnostic("No hit entries found", warning=True)
                return False

            if index < 1 or index > len(config["hit"]):
                _diagnostic(
                    f"Invalid index: {index}. Valid range: 1-{len(config['hit'])}"
                )
                return False

            config["hit"].pop(index - 1)

            _write_config(config_file, config)

            print(
                CLIStyle.color(
                    f"Successfully deleted hit entry {index}",
                    CLIStyle.COLORS["CONTENT"],
                )
            )
            return True

        except Exception as e:
            _diagnostic(f"Error deleting entry: {str(e)}")
            return False

    def show_help(self, command: str, delete_index: Optional[int] = None) -> bool:
        """Display help information for specified command, with substring matching fallback"""
        debug("Showing help for command", command=command)

        config_file = self.parser.find_config_file(command)

        if not config_file:
            matches = self._search_commands(command)
            if len(matches) == 1:
                self._print_resolve(command, matches[0])
                return self.show_help(matches[0], delete_index)
            if matches:
                self._display_matching_commands(command, matches)
                return True

            _diagnostic(f"No configuration found for '{command}'")
            _diagnostic(
                f"Looking for: {command}{TLDR_EXTENSION} in {self.parser.config_dir} or current directory"
            )
            return False

        if delete_index is not None:
            return self.delete_hit(command, delete_index)

        config = self.parser.parse_config(config_file)
        if not config:
            return False

        config_path = os.path.abspath(config_file)
        print(
            CLIStyle.color(
                f"> load config from: {config_path}", CLIStyle.COLORS["CONTENT"]
            )
        )
        output = self.parser.format_output(config)
        print(output)
        return True

    def list_available(self, query: Optional[str] = None) -> None:
        """Display available TLDR configurations, optionally filtered by substring"""
        debug("Listing available configurations", query=query)

        if not os.path.exists(self.parser.config_dir):
            print(
                CLIStyle.color(
                    f"Configuration directory does not exist: {self.parser.config_dir}",
                    CLIStyle.COLORS["WARNING"],
                )
            )
            return

        if query:
            matches = self._search_commands(query)
            if not matches:
                print(
                    CLIStyle.color(
                        f"No commands matching '{query}'", CLIStyle.COLORS["WARNING"]
                    )
                )
                return
            self._display_matching_commands(query, matches)
            return

        commands = self._get_all_commands()
        if not commands:
            print(
                CLIStyle.color(
                    "No TLDR configurations found", CLIStyle.COLORS["WARNING"]
                )
            )
            return

        print(
            CLIStyle.color("Available TLDR configurations:", CLIStyle.COLORS["TITLE"])
        )
        for cmd in commands:
            print(CLIStyle.color(f"  - {cmd}", CLIStyle.COLORS["CONTENT"]))


def main() -> int:
    """Application entry point and command line interface"""
    if sys.platform == "win32":
        try:
            from colorama import init as colorama_init
        except ModuleNotFoundError:
            pass
        else:
            colorama_init(autoreset=True)

    pre_parser = argparse.ArgumentParser(add_help=False)
    pre_parser.add_argument("--config-dir", type=str)
    pre_args, _ = pre_parser.parse_known_args()

    examples = [
        ("List available configurations", ""),
        ("Look up a command directly", "7z"),
        ("Show examples for git", "help git"),
        ("List commands containing i", "ls i"),
        ("Save a command example", 'add git -c "git status" -d "Show changes"'),
        ("Use a custom directory", "--config-dir ./refs help ip"),
        ("Show the current directory setting", "--show-config"),
    ]
    notes = [
        f"Config directory: {resolve_config_dir(pre_args.config_dir)}",
        "The default directory is ~/.config/tldr. Store each command in a TOML file named <command>.tldr.",
        "An unrecognized command name is shorthand for help COMMAND.",
    ]

    parser = ColoredArgumentParser(
        title="TLDR",
        description="Look up and save command examples in local TOML files.",
        synopsis="[options] [COMMAND ...]",
        no_args="List available configurations.",
        examples=tuple(examples),
        notes=tuple(notes),
    )

    parser.add_argument("--log", action="store_true", help="Enable debug logging")
    parser.add_argument(
        "--config-dir",
        type=str,
        metavar="DIR",
        help="Custom configuration directory",
    )
    parser.add_argument(
        "--show-config",
        action="store_true",
        help="Display current configuration directory",
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    help_parser = subparsers.add_parser(
        "help",
        group="Lookup",
        help="Show examples for a command",
        description="Look up a command by name or substring.",
        synopsis="COMMAND [--delete INDEX]",
        examples=(
            ("Show examples for ip", "ip"),
            ("Search by substring", "i"),
            ("Delete the third entry", "uv --delete 3"),
        ),
        notes=(
            "A unique substring match opens the command. Multiple matches are listed.",
        ),
    )
    help_parser.add_argument(
        "target_command",
        metavar="COMMAND",
        help="Command to show help for",
    )
    help_parser.add_argument(
        "--delete",
        type=int,
        metavar="INDEX",
        help="Delete the entry at this index (starting at 1)",
    )

    for name in ("list", "ls"):
        list_parser = subparsers.add_parser(
            name,
            group="Lookup",
            help="List available configurations (alias: ls)"
            if name == "list"
            else argparse.SUPPRESS,
            description="List configured commands, optionally filtered by substring.",
            synopsis="[PATTERN]",
            examples=(
                ("List all commands", ""),
                ("Find commands containing git", "git"),
            ),
        )
        list_parser.add_argument(
            "query",
            nargs="?",
            default=None,
            metavar="PATTERN",
            help="Filter commands by substring",
        )

    add_parser = subparsers.add_parser(
        "add",
        group="Editing",
        help="Save a command example",
        description="Add an example to a command's configuration.",
        synopsis="NAME --cmd COMMAND [--desc DESCRIPTION]",
        examples=(
            ("Save a git example", 'git -c "git status" -d "Show changes"'),
            (
                "Save an image conversion example",
                'magick --cmd "magick -resize 256x256 src.png dst.ico" --desc "Resize and convert"',
            ),
        ),
    )
    add_parser.add_argument(
        "--cmd",
        "-c",
        required=True,
        metavar="COMMAND",
        help="Command to add",
    )
    add_parser.add_argument(
        "--desc",
        "-d",
        default="",
        metavar="DESCRIPTION",
        help="Command description",
    )
    add_parser.add_argument(
        "command_name",
        metavar="NAME",
        help="Target command name (e.g., magick, git)",
    )

    args = parser.parse_args(normalize_args_for_target_fallback(sys.argv[1:]))

    global DEBUG_MODE
    DEBUG_MODE = args.log

    if args.show_config:
        config_dir = resolve_config_dir(args.config_dir)
        print(CLIStyle.color("Configuration directory:", CLIStyle.COLORS["TITLE"]))
        print(CLIStyle.color(f"  {config_dir}", CLIStyle.COLORS["CONTENT"]))
        if os.path.exists(config_dir):
            print(CLIStyle.color("  (exists)", CLIStyle.COLORS["CONTENT"]))
        else:
            print(CLIStyle.color("  (not exists)", CLIStyle.COLORS["WARNING"]))
        return 0

    try:
        tldr_tool = TLDRTool(args.config_dir)

        if not args.command:
            tldr_tool.list_available()
            return 0
        elif args.command == "help":
            success = tldr_tool.show_help(args.target_command, args.delete)
            return 0 if success else 1
        elif args.command in ("list", "ls"):
            tldr_tool.list_available(args.query)
            return 0
        elif args.command == "add":
            success = tldr_tool.add_example(args.command_name, args.cmd, args.desc)
            return 0 if success else 1
        else:
            _diagnostic(f"Unknown command: {args.command}")
            return 1

    except KeyboardInterrupt:
        _diagnostic("\nOperation cancelled by user", warning=True)
        return 130
    except Exception as e:
        if DEBUG_MODE:
            import traceback

            traceback.print_exc()
        _diagnostic(f"\nError: {str(e)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
