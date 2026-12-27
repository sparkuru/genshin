# -*- coding: utf-8 -*-
"""
VF stores frequently used directories and prints a selected path so a shell
wrapper can change into it.

The name vf comes from the keys next to cd on a QWERTY keyboard.
"""

import argparse
import json
import os
import shutil
import stat
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, TextIO

VERSION = "1.2.0"
CONFIG_VERSION = 2
QUERY_MARKER = "?"
COMMAND_NAMES = {
    "list",
    "ls",
    "l",
    "add",
    "rm",
    "remove",
    "show",
    "s",
    "clean",
    "move",
    "config",
    "dump",
}

if os.environ.get("USERPROFILE") is not None:
    windows_user_home = os.environ.get("USERPROFILE", "").replace("\\", "/")
    CONFIG_FILE = f"{windows_user_home}/.vf-path"
elif os.environ.get("HOME") is not None:
    CONFIG_FILE = f"{os.environ.get('HOME')}/.vf-path"
else:
    CONFIG_FILE = f"{os.path.dirname(os.path.abspath(__file__))}/.vf-path"


class CLIStyle:
    """CLI tool unified style config."""

    plain = False
    COLORS = {
        "TITLE": 7,
        "SUB_TITLE": 2,
        "CONTENT": 3,
        "EXAMPLE": 6,
        "WARNING": 4,
        "ERROR": 2,
        "PATH": 3,
        "NUMBER": 4,
        "ALIAS": 6,
    }

    @staticmethod
    def color(text: object = "", color_code: int = 0) -> str:
        """Colorize text for terminal output."""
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
        text_value = str(text)
        if os.path.sep in text_value:
            text_value = clean_path(text_value)
        if (
            CLIStyle.plain or not sys.stdout.isatty()
            or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb"
        ):
            return text_value
        return color_table[color_code].format(text_value)


def color(text: object = "", color_code: int = 0) -> str:
    """Colorize text for terminal output."""
    return CLIStyle.color(text, color_code)


@dataclass
class PathEntry:
    """Stored path entry."""

    path: str
    alias: str | None = None

    def to_dict(self) -> dict[str, str]:
        """Convert entry to JSON data."""
        data = {"path": self.path}
        if self.alias:
            data["alias"] = self.alias
        return data


def clean_path(path: str) -> str:
    """Clean path string, replace backslashes with forward slashes and strip whitespace."""
    return path.replace("\\", "/").strip()


def normalize_path(path: str) -> str:
    """Return an absolute path using the script's storage format."""
    return clean_path(os.path.abspath(path))


def parse_path_number(text: str) -> int | None:
    """Return a positive path number from text when it is numeric."""
    if not text.isdecimal():
        return None

    num = int(text)
    return num if num > 0 else None


def normalize_alias(alias: str | None) -> str | None:
    """Normalize an alias string."""
    if alias is None:
        return None

    alias_value = alias.strip()
    return alias_value or None


def is_valid_alias(alias: str) -> bool:
    """Return whether an alias can be used without target ambiguity."""
    return (
        parse_path_number(alias) is None
        and os.path.sep not in alias
        and QUERY_MARKER not in alias
        and alias not in COMMAND_NAMES
        and not alias.startswith("-")
    )


def is_alias_query(target: str) -> bool:
    """Return whether target requests alias substring matching."""
    alias = normalize_alias(target)
    return bool(alias and alias.endswith(QUERY_MARKER))


def alias_query_text(target: str) -> str:
    """Return the query text from a fuzzy alias target."""
    alias = normalize_alias(target)
    if alias is None:
        return ""
    return alias[: -len(QUERY_MARKER)]


class PathManager:
    """Path Manager - Handles storage, deletion and display of paths."""

    def __init__(self, config_file: str) -> None:
        """Initialize the path manager."""
        self.config_file = config_file
        self.entries = self.load_entries()

    def load_entries(self) -> list[PathEntry]:
        """Load path entries from config file."""
        try:
            with open(self.config_file, "r", encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            self.entries = []
            self.save_entries()
            return []
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Invalid JSON in {self.config_file} at line {error.lineno}"
            ) from error

        return self.parse_config_data(data)

    def parse_config_data(self, data: Any) -> list[PathEntry]:
        """Parse current and legacy config formats."""
        if isinstance(data, list):
            return [
                PathEntry(path=clean_path(path))
                for path in data
                if isinstance(path, str) and path.strip()
            ]

        if not isinstance(data, dict):
            raise ValueError(f"Invalid config file format: {self.config_file}")

        paths = data.get("paths")
        if not isinstance(paths, list):
            raise ValueError(f"Invalid paths section: {self.config_file}")

        entries: list[PathEntry] = []
        for item in paths:
            if isinstance(item, str) and item.strip():
                entries.append(PathEntry(path=clean_path(item)))
            elif isinstance(item, dict):
                path = item.get("path")
                raw_alias = item.get("alias")
                alias = (
                    normalize_alias(raw_alias) if isinstance(raw_alias, str) else None
                )
                if isinstance(path, str) and path.strip():
                    entries.append(PathEntry(path=clean_path(path), alias=alias))
        return entries

    def config_data(self) -> dict[str, Any]:
        """Return JSON-serializable config data."""
        return {
            "version": CONFIG_VERSION,
            "paths": [entry.to_dict() for entry in self.entries],
        }

    def save_entries(self) -> None:
        """Atomically replace the config target, preserving links and mode bits."""
        target = Path(self.config_file).resolve()
        try:
            mode = stat.S_IMODE(target.stat().st_mode)
        except FileNotFoundError:
            mode = None

        temporary = NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, prefix=".vf-", delete=False
        )
        try:
            with temporary as file:
                json.dump(self.config_data(), file, indent=4, ensure_ascii=False)
                file.flush()
                os.fsync(file.fileno())
            if mode is not None:
                os.chmod(temporary.name, mode)
            os.replace(temporary.name, target)
        except BaseException:
            Path(temporary.name).unlink(missing_ok=True)
            raise

    def find_alias_index(self, alias: str) -> int | None:
        """Find an entry index by alias."""
        for index, entry in enumerate(self.entries):
            if entry.alias == alias:
                return index
        return None

    def find_alias_query_indices(self, query: str) -> list[int]:
        """Find entry indices whose aliases contain the query text."""
        return [
            index
            for index, entry in enumerate(self.entries)
            if entry.alias is not None and query in entry.alias
        ]

    @staticmethod
    def highlight_match(name: str, query: str) -> str:
        """Highlight matching substring in an alias."""
        if not query:
            return color(name, CLIStyle.COLORS["ALIAS"])

        index = name.find(query)
        if index == -1:
            return color(name, CLIStyle.COLORS["ALIAS"])

        before = color(name[:index], CLIStyle.COLORS["ALIAS"])
        match = color(query, CLIStyle.COLORS["WARNING"])
        after = color(name[index + len(query) :], CLIStyle.COLORS["ALIAS"])
        return before + match + after

    def print_resolve(self, query: str, resolved: str, output: TextIO) -> None:
        """Print an alias auto-resolve notice."""
        query_text = color(query, CLIStyle.COLORS["WARNING"])
        resolved_text = self.highlight_match(resolved, query)
        arrow = color("->", CLIStyle.COLORS["CONTENT"])
        quote = color("'", CLIStyle.COLORS["CONTENT"])
        print(f"{quote}{query_text}{quote} {arrow} {resolved_text}", file=output)

    def print_matching_aliases(
        self, query: str, indices: list[int], path_color: int, output: TextIO
    ) -> None:
        """Print alias query candidates."""
        print(
            f"{color('|', CLIStyle.COLORS['TITLE'])} Aliases matching [{color(query, CLIStyle.COLORS['WARNING'])}]:",
            file=output,
        )
        for index in indices:
            print(
                self.format_entry(
                    index + 1,
                    self.entries[index],
                    path_color,
                    alias_query=query,
                ),
                file=output,
            )

    def print_alias_query_error(self, query: str, output: TextIO) -> None:
        """Print an alias query resolution error."""
        print(
            f"{color('|', CLIStyle.COLORS['TITLE'])} No aliases matching [{color(query, CLIStyle.COLORS['WARNING'])}].",
            file=output,
        )

    def resolve_alias_query_index(
        self, target: str, path_color: int, output: TextIO
    ) -> int | None:
        """Resolve an alias query target to one entry index."""
        query = alias_query_text(target)
        indices = self.find_alias_query_indices(query)

        if len(indices) == 1:
            index = indices[0]
            alias = self.entries[index].alias
            if alias is not None:
                self.print_resolve(query, alias, output)
            return index

        if indices:
            self.print_matching_aliases(query, indices, path_color, output)
            return None

        self.print_alias_query_error(query, output)
        return None

    def resolve_named_target_index(
        self, target: str, path_color: int, output: TextIO
    ) -> int | None:
        """Resolve a number, alias, or alias query target."""
        if is_alias_query(target):
            return self.resolve_alias_query_index(target, path_color, output)

        index = self.resolve_target_index(target)
        if index is None:
            self.print_target_error(target, output)
        return index

    def resolve_target_index(self, target: str) -> int | None:
        """Resolve a number or alias target to an entry index."""
        path_number = parse_path_number(target)
        if path_number is not None:
            index = path_number - 1
            return index if 0 <= index < len(self.entries) else None

        alias = normalize_alias(target)
        if alias is None:
            return None
        return self.find_alias_index(alias)

    def resolve_path_index(self, path: str) -> int | None:
        """Resolve an exact path to an entry index."""
        normalized_path = normalize_path(path)
        for index, entry in enumerate(self.entries):
            if entry.path == normalized_path:
                return index
        return None

    def print_target_error(self, target: str, output: TextIO = sys.stderr) -> None:
        """Print a target resolution error."""
        if parse_path_number(target) is not None:
            print(
                f"{color('|', CLIStyle.COLORS['TITLE'])} Path number [{color(target, CLIStyle.COLORS['NUMBER'])}] out of range.",
                file=output,
            )
        else:
            print(
                f"{color('|', CLIStyle.COLORS['TITLE'])} Path alias [{color(target, CLIStyle.COLORS['ALIAS'])}] doesn't exist.",
                file=output,
            )

    def add_path(self, path: str, alias: str | None, path_color: int) -> int:
        """Add new path to the list."""
        normalized_path = normalize_path(path)
        normalized_alias = normalize_alias(alias)

        if normalized_alias is not None:
            if not is_valid_alias(normalized_alias):
                print(
                    f"{color('|', CLIStyle.COLORS['TITLE'])} Alias [{color(normalized_alias, CLIStyle.COLORS['ALIAS'])}] cannot be a command, numeric, start with '-', contain '?', or contain path separators.",
                    file=sys.stderr,
                )
                return 1

            alias_index = self.find_alias_index(normalized_alias)
            if (
                alias_index is not None
                and self.entries[alias_index].path != normalized_path
            ):
                print(
                    f"{color('|', CLIStyle.COLORS['TITLE'])} Alias [{color(normalized_alias, CLIStyle.COLORS['ALIAS'])}] already exists.",
                    file=sys.stderr,
                )
                return 1

        path_index = self.resolve_path_index(normalized_path)
        if path_index is not None:
            entry = self.entries[path_index]
            if normalized_alias and entry.alias != normalized_alias:
                entry.alias = normalized_alias
                self.save_entries()
                print(
                    f"{color('|', CLIStyle.COLORS['TITLE'])} Alias [{color(normalized_alias, CLIStyle.COLORS['ALIAS'])}] set for [{color(entry.path, path_color)}]."
                )
                return 0

            print(
                f"{color('|', CLIStyle.COLORS['TITLE'])} Path [{color(normalized_path, path_color)}] already exists."
            )
            return 0

        self.entries.append(PathEntry(path=normalized_path, alias=normalized_alias))
        self.save_entries()
        alias_text = (
            f" as [{color(normalized_alias, CLIStyle.COLORS['ALIAS'])}]"
            if normalized_alias
            else ""
        )
        print(
            f"{color('|', CLIStyle.COLORS['TITLE'])} Path [{color(normalized_path, path_color)}] added{alias_text}."
        )
        return 0

    def remove_path(self, target: str, path_color: int) -> int:
        """Remove an entry by number, alias, or path."""
        if is_alias_query(target):
            index = self.resolve_named_target_index(target, path_color, sys.stdout)
        else:
            index = self.resolve_target_index(target)
            if index is None and (os.path.sep in target or target.startswith(".")):
                index = self.resolve_path_index(target)

        if index is None:
            if not is_alias_query(target):
                self.print_target_error(target)
            return 1

        entry = self.entries.pop(index)
        self.save_entries()
        print(
            f"{color('|', CLIStyle.COLORS['TITLE'])} Path [{color(entry.path, path_color)}] removed."
        )
        return 0

    def clean_paths(self, path_color: int) -> None:
        """Remove stored paths that no longer exist."""
        missing_entries = [
            entry for entry in self.entries if not os.path.exists(entry.path)
        ]
        if not missing_entries:
            print(f"{color('|', CLIStyle.COLORS['TITLE'])} No missing paths found.")
            return

        self.entries = [entry for entry in self.entries if os.path.exists(entry.path)]
        self.save_entries()
        print(
            f"{color('|', CLIStyle.COLORS['TITLE'])} Removed {color(len(missing_entries), CLIStyle.COLORS['NUMBER'])} missing path(s)."
        )
        for entry in missing_entries:
            print(
                f"{color('|', CLIStyle.COLORS['TITLE'])} {color(entry.path, path_color)}"
            )

    def move_path(self, from_num: int, to_num: int, path_color: int) -> int:
        """Move a stored path to another position."""
        path_count = len(self.entries)
        if from_num <= 0 or from_num > path_count:
            print(
                f"{color('|', CLIStyle.COLORS['TITLE'])} Source path number [{color(from_num, CLIStyle.COLORS['NUMBER'])}] out of range.",
                file=sys.stderr,
            )
            return 1

        if to_num <= 0 or to_num > path_count:
            print(
                f"{color('|', CLIStyle.COLORS['TITLE'])} Target path number [{color(to_num, CLIStyle.COLORS['NUMBER'])}] out of range.",
                file=sys.stderr,
            )
            return 1

        if from_num == to_num:
            entry = self.entries[from_num - 1]
            print(
                f"{color('|', CLIStyle.COLORS['TITLE'])} Path [{color(entry.path, path_color)}] already at position {color(to_num, CLIStyle.COLORS['NUMBER'])}."
            )
            return 0

        entry = self.entries.pop(from_num - 1)
        self.entries.insert(to_num - 1, entry)
        self.save_entries()
        print(
            f"{color('|', CLIStyle.COLORS['TITLE'])} Moved [{color(entry.path, path_color)}] from {color(from_num, CLIStyle.COLORS['NUMBER'])} to {color(to_num, CLIStyle.COLORS['NUMBER'])}."
        )
        return 0

    def format_entry(
        self,
        index: int,
        entry: PathEntry,
        path_color: int,
        alias_query: str | None = None,
    ) -> str:
        """Format an entry for list output."""
        exists = "✓" if os.path.exists(entry.path) else "✗"
        status_color = (
            CLIStyle.COLORS["CONTENT"]
            if os.path.exists(entry.path)
            else CLIStyle.COLORS["ERROR"]
        )
        alias = (
            self.highlight_match(entry.alias, alias_query)
            if entry.alias and alias_query is not None
            else color(entry.alias, CLIStyle.COLORS["ALIAS"])
        )
        alias_text = f" {alias}" if entry.alias else ""
        return (
            f"{color('|', CLIStyle.COLORS['TITLE'])} "
            f"[{color(index, CLIStyle.COLORS['NUMBER'])}] "
            f"{color(exists, status_color)}{alias_text} {color(entry.path, path_color)}"
        )

    def list_paths(self, target: str | None, path_color: int) -> int:
        """List all stored paths or a specific target."""
        if not self.entries:
            print(f"{color('|', CLIStyle.COLORS['TITLE'])} No stored paths.")
            return 0

        if target is not None:
            index = self.resolve_named_target_index(target, path_color, sys.stdout)
            if index is None:
                return 1

            print(self.format_entry(index + 1, self.entries[index], path_color))
            return 0

        print(f"{color('Stored paths:', CLIStyle.COLORS['TITLE'])}")
        for index, entry in enumerate(self.entries, 1):
            print(self.format_entry(index, entry, path_color))
        return 0

    def output_path(self, target: str, path_color: int) -> int:
        """Output a raw path by number or alias for shell command substitution."""
        index = self.resolve_named_target_index(target, path_color, sys.stderr)
        if index is None:
            return 1

        entry = self.entries[index]
        if not os.path.exists(entry.path):
            print(
                f"{color('|', CLIStyle.COLORS['TITLE'])} Warning: Path [{color(entry.path, CLIStyle.COLORS['PATH'])}] doesn't exist.",
                file=sys.stderr,
            )

        print(entry.path)
        return 0

    def show_config_path(self, path_color: int) -> None:
        """Show config file path."""
        print(color(self.config_file, path_color))

    def dump_config(self) -> None:
        """Show config file data."""
        print(json.dumps(self.config_data(), indent=4, ensure_ascii=False))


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


def add_target_argument(parser: argparse.ArgumentParser, required: bool = True) -> None:
    """Add common target argument."""
    argument_options: dict[str, Any] = {
        "metavar": "TARGET",
        "help": "Existing path number, alias, or alias query ending with '?'",
    }
    if not required:
        argument_options["nargs"] = "?"
        argument_options["default"] = None

    parser.add_argument("target", **argument_options)


def create_parser() -> argparse.ArgumentParser:
    """Create command line parser."""
    script_name = os.path.basename(sys.argv[0])
    show_notes = (
        "show or s without TARGET lists all stored paths.",
        "With TARGET, show writes only the resolved path to stdout and sends diagnostics to stderr.",
        "Quote queries ending in '?'. Exactly one alias must match the substring.",
    )
    alias_rules = "Aliases cannot be commands or numbers, start with '-', or contain '?' or path separators."
    parser = ColoredArgumentParser(
        prog=script_name,
        title=f"VF {VERSION}",
        description="Save directory shortcuts and resolve them for shell use.",
        synopsis="[options] [COMMAND ...] | TARGET",
        no_args="List all stored paths.",
        examples=(
            ("List stored paths", "ls"),
            ("Save the current directory", "add -a workspace"),
            ("Print a path by number", "show 1"),
            ("Resolve an alias directly", "workspace"),
            ("Resolve a unique alias substring", "'work?'"),
        ),
        notes=(
            "A non-command TARGET as the first argument means show TARGET.",
            *show_notes,
            alias_rules,
        ),
    )
    parser.add_argument(
        "-p",
        "--plain",
        action="store_true",
        help="Do not color human-readable output",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {VERSION}",
        help="Show program version",
    )

    subparsers = parser.add_subparsers(
        prog=parser.prog,
        dest="command",
        metavar="{list|ls|l,add,rm|remove,show|s,clean,move,config,dump}",
        help="Commands",
    )

    list_parser = subparsers.add_parser(
        "list",
        aliases=["ls", "l"],
        group="Find paths",
        description="List saved directories or look up one entry.",
        synopsis="[TARGET]",
        examples=(("List every entry", ""), ("Find an alias by substring", "'work?'")),
    )
    list_parser.add_argument(
        "target",
        nargs="?",
        default=None,
        metavar="TARGET",
        help="Optional path number, alias, or alias query ending with '?'",
    )

    add_parser = subparsers.add_parser(
        "add",
        group="Manage paths",
        description="Save a directory with an optional alias.",
        synopsis="[options] [PATH]",
        examples=(("Save the current directory", "-a workspace"),),
        notes=(alias_rules,),
    )
    add_parser.add_argument(
        "path",
        nargs="?",
        default=os.getcwd(),
        metavar="PATH",
        help="Path to add, default is current directory",
    )
    add_parser.add_argument(
        "-a",
        "--alias",
        metavar="NAME",
        help="Alias to assign to this path",
    )

    remove_parser = subparsers.add_parser(
        "rm",
        aliases=["remove"],
        group="Manage paths",
        description="Remove an entry from the list without deleting the directory.",
        synopsis="TARGET",
        examples=(("Remove the second entry", "2"),),
        notes=("You can also supply a stored path such as ./docs.",),
    )
    add_target_argument(remove_parser)

    show_parser = subparsers.add_parser(
        "show",
        aliases=["s"],
        group="Find paths",
        description="Print a resolved path for shell use or list all entries.",
        synopsis="[TARGET]",
        examples=(("Resolve a path number", "1"), ("Resolve an alias", "workspace")),
        notes=show_notes,
    )
    add_target_argument(show_parser, required=False)

    clean_parser = subparsers.add_parser(
        "clean",
        group="Manage paths",
        description="Remove entries for missing directories.",
        synopsis="",
        examples=(("Remove stale entries", ""),),
    )
    clean_parser.set_defaults(command="clean")

    move_parser = subparsers.add_parser(
        "move",
        group="Manage paths",
        description="Move a saved path to another list position.",
        synopsis="FROM TO",
        examples=(("Move the fourth entry to the top", "4 1"),),
    )
    move_parser.add_argument(
        "from_num",
        type=int,
        metavar="FROM",
        help="Source path number",
    )
    move_parser.add_argument(
        "to_num",
        type=int,
        metavar="TO",
        help="Target path number",
    )

    subparsers.add_parser(
        "config",
        group="Configuration",
        description="Print the configuration file path.",
        synopsis="",
        examples=(("Locate the configuration file", ""),),
    )
    subparsers.add_parser(
        "dump",
        group="Configuration",
        description="Print the configuration as JSON.",
        synopsis="",
        examples=(("Inspect the saved configuration", ""),),
    )
    return parser


def normalize_args_for_target_fallback(args: list[str]) -> list[str]:
    """Treat a non-command first positional argument as show TARGET."""
    if not args:
        return args

    if args[0].startswith("-") or args[0] in COMMAND_NAMES:
        return args

    return ["show", *args]


def main() -> int:
    """Main program logic."""
    parser = create_parser()
    args = parser.parse_args(normalize_args_for_target_fallback(sys.argv[1:]))

    previous_plain = CLIStyle.plain
    CLIStyle.plain = args.plain
    try:
        return _run_command(args)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    finally:
        CLIStyle.plain = previous_plain


def _run_command(args: argparse.Namespace) -> int:
    """Keep shell output separate from configuration errors."""
    path_color = 0 if args.plain else CLIStyle.COLORS["PATH"]
    path_manager = PathManager(CONFIG_FILE)

    if args.command is None:
        return path_manager.list_paths(None, path_color)
    if args.command in ("list", "ls", "l"):
        return path_manager.list_paths(args.target, path_color)
    if args.command == "add":
        return path_manager.add_path(args.path, args.alias, path_color)
    if args.command in ("rm", "remove"):
        return path_manager.remove_path(args.target, path_color)
    if args.command in ("show", "s"):
        if args.target is None:
            return path_manager.list_paths(None, path_color)
        return path_manager.output_path(args.target, path_color)
    if args.command == "clean":
        path_manager.clean_paths(path_color)
        return 0
    if args.command == "move":
        return path_manager.move_path(args.from_num, args.to_num, path_color)
    if args.command == "config":
        path_manager.show_config_path(path_color)
        return 0
    if args.command == "dump":
        path_manager.dump_config()
        return 0

    return 1


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            from colorama import init as colorama_init
        except ImportError:
            pass
        else:
            colorama_init(autoreset=True)

    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nOperation cancelled by user", file=sys.stderr)
        sys.exit(0)
    except Exception as e:
        print(f"\nError: {e}", file=sys.stderr)
        sys.exit(1)
