# -*- coding: utf-8 -*-

import argparse
import os
import re
import shutil
import sys
import textwrap
from dataclasses import dataclass, field
from typing import Any, TextIO

DEBUG_MODE = False
INDENT_SIZE = 2


class CLIStyle:
    """CLI tool unified style configuration."""

    COLORS = {
        "TITLE": 7,
        "SUB_TITLE": 2,
        "CONTENT": 3,
        "EXAMPLE": 7,
        "WARNING": 4,
        "ERROR": 2,
    }

    @staticmethod
    def color(text: str = "", color: int = COLORS["CONTENT"]) -> str:
        """Apply a semantic terminal color to text."""
        if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
            return str(text)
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


def debug(message: str) -> None:
    """Print a diagnostic message when debug logging is enabled."""
    if DEBUG_MODE:
        print(
            CLIStyle.color(f"Debug: {message}", CLIStyle.COLORS["WARNING"]),
            file=sys.stderr,
        )


def get_example_definition() -> str:
    """Return the standard indentation-file example."""
    return """my-project/
  README.md
  src/
    main.py
    utils/
      format.py
  tests/
    test_main.py
"""


@dataclass
class TreeNode:
    """A file or directory entry in a tree."""

    name: str
    is_directory: bool
    children: list["TreeNode"] = field(default_factory=list)


class TreeParseError(ValueError):
    """Raised when a tree definition is invalid."""


class TreeGenerator:
    """Render directory trees from indentation definitions."""

    EXAMPLE_TEXT = get_example_definition()
    ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")

    def parse_indentation_text(self, content: str) -> TreeNode:
        """Parse a two-space indentation tree definition."""
        root: TreeNode | None = None
        stack: list[TreeNode] = []

        for line_number, raw_line in enumerate(content.splitlines(), start=1):
            if not raw_line.strip():
                continue
            if "\t" in raw_line:
                raise TreeParseError(f"Line {line_number}: tabs are not allowed; use spaces.")

            indent = len(raw_line) - len(raw_line.lstrip(" "))
            if indent % INDENT_SIZE:
                raise TreeParseError(
                    f"Line {line_number}: indentation must be a multiple of {INDENT_SIZE} spaces."
                )

            level = indent // INDENT_SIZE
            entry = raw_line[indent:].rstrip()
            node = self._create_node(entry, line_number)
            if root is None:
                if level:
                    raise TreeParseError(f"Line {line_number}: the root cannot be indented.")
                if not node.is_directory:
                    raise TreeParseError(f"Line {line_number}: the root must be a directory ending in '/'.")
                root = node
                stack = [node]
                continue

            if level == 0:
                raise TreeParseError(f"Line {line_number}: only one root directory is allowed.")
            if level > len(stack):
                raise TreeParseError(f"Line {line_number}: indentation skips a directory level.")

            stack = stack[:level]
            parent = stack[-1]
            parent.children.append(node)
            stack.append(node)

        if root is None:
            raise TreeParseError("The tree definition is empty.")
        return root

    @staticmethod
    def _create_node(entry: str, line_number: int) -> TreeNode:
        """Create a tree node from one non-indented entry."""
        if not entry:
            raise TreeParseError(f"Line {line_number}: entry name cannot be empty.")
        is_directory = entry.endswith("/")
        name = entry[:-1] if is_directory else entry
        if not name:
            raise TreeParseError(f"Line {line_number}: directory name cannot be empty.")
        return TreeNode(name=name, is_directory=is_directory)

    def load_tree_file(self, filepath: str) -> TreeNode:
        """Load an indentation tree definition."""
        content = self._read_file(filepath)
        debug(f"Loading tree definition from {filepath}")
        return self.parse_indentation_text(content)

    def parse_rendered_tree(self, content: str) -> TreeNode:
        """Parse a tree rendered with standard branch characters."""
        lines = self._clean_rendered_lines(content)
        if not lines:
            raise TreeParseError("The rendered tree is empty.")

        root_line_number, root_text = lines[0]
        if root_text.startswith(("├── ", "└── ")):
            raise TreeParseError(f"Line {root_line_number}: the root must not have a branch prefix.")
        root_name = root_text[:-1] if root_text.endswith("/") else root_text
        if not root_name:
            raise TreeParseError(f"Line {root_line_number}: root name cannot be empty.")

        root = TreeNode(name=root_name, is_directory=True)
        stack = [root]
        for line_number, line in lines[1:]:
            match = re.fullmatch(
                r"(?P<prefix>(?:(?:│ {3})| {4})*)(?:├── |└── )(?P<entry>.+)",
                line,
            )
            if not match:
                raise TreeParseError(f"Line {line_number}: invalid tree branch format.")

            level = 1 + len(match.group("prefix")) // 4
            if level > len(stack):
                raise TreeParseError(f"Line {line_number}: tree branch skips a directory level.")

            stack = stack[:level]
            node = self._create_node(match.group("entry"), line_number)
            stack[-1].children.append(node)
            stack.append(node)
        return root

    def load_rendered_tree_file(self, filepath: str) -> TreeNode:
        """Load a previously rendered tree result."""
        content = self._read_file(filepath)
        debug(f"Loading rendered tree from {filepath}")
        return self.parse_rendered_tree(content)

    @staticmethod
    def _read_file(filepath: str) -> str:
        """Read a UTF-8 text file with user-friendly errors."""
        try:
            with open(filepath, encoding="utf-8") as file:
                return file.read()
        except FileNotFoundError as error:
            raise TreeParseError(f"File '{filepath}' was not found.") from error
        except (OSError, UnicodeDecodeError) as error:
            raise TreeParseError(f"Could not read '{filepath}': {error}.") from error

    def _clean_rendered_lines(self, content: str) -> list[tuple[int, str]]:
        """Remove ANSI colors and blank lines from rendered tree text."""
        lines = []
        for line_number, raw_line in enumerate(content.splitlines(), start=1):
            line = self.ANSI_ESCAPE_PATTERN.sub("", raw_line).rstrip()
            if line.strip():
                lines.append((line_number, line))
        return lines

    def render(self, root: TreeNode) -> None:
        """Print a tree using standard branch characters."""
        print(CLIStyle.color(root.name, CLIStyle.COLORS["TITLE"]))
        for index, node in enumerate(root.children):
            self._render_node(node, "", index == len(root.children) - 1)

    def _render_node(self, node: TreeNode, prefix: str, is_last: bool) -> None:
        """Print one node and its descendants."""
        connector = "└── " if is_last else "├── "
        suffix = "/" if node.is_directory else ""
        print(CLIStyle.color(f"{prefix}{connector}{node.name}{suffix}"))
        if not node.is_directory:
            return
        child_prefix = prefix + ("    " if is_last else "│   ")
        for index, child in enumerate(node.children):
            self._render_node(child, child_prefix, index == len(node.children) - 1)

    def to_indentation_text(self, root: TreeNode) -> str:
        """Convert a tree into its plain indentation definition."""
        lines: list[str] = []
        self._append_indentation_lines(root, 0, lines)
        return "\n".join(lines) + "\n"

    def _append_indentation_lines(
        self, node: TreeNode, level: int, lines: list[str]
    ) -> None:
        """Append one node and descendants in indentation syntax."""
        suffix = "/" if node.is_directory else ""
        lines.append(f"{' ' * INDENT_SIZE * level}{node.name}{suffix}")
        for child in node.children:
            self._append_indentation_lines(child, level + 1, lines)

    def create_example_file(self, filepath: str) -> None:
        """Write an editable indentation-file example."""
        with open(filepath, "x", encoding="utf-8") as file:
            file.write(self.EXAMPLE_TEXT)

    @classmethod
    def format_rules(cls) -> str:
        """Return the input grammar and an example definition."""
        return "\n".join(
            [
                CLIStyle.color("Indentation format:", CLIStyle.COLORS["SUB_TITLE"]),
                CLIStyle.color("  1. Use spaces only; tabs are rejected.", CLIStyle.COLORS["CONTENT"]),
                CLIStyle.color("  2. Each level is exactly two spaces deeper.", CLIStyle.COLORS["CONTENT"]),
                CLIStyle.color("  3. Directories end with '/'; other entries are files.", CLIStyle.COLORS["CONTENT"]),
                CLIStyle.color("  4. An entry without '/' that has children is rendered as collapsed.", CLIStyle.COLORS["CONTENT"]),
                "",
                CLIStyle.color("Example:", CLIStyle.COLORS["EXAMPLE"]),
                cls.EXAMPLE_TEXT.rstrip(),
            ]
        )


def main() -> int:
    """Parse arguments and render a tree definition."""
    script_name = os.path.basename(sys.argv[0])
    parser = ColoredArgumentParser(
        prog=script_name,
        title="Tree creator",
        description="Render a directory tree from an indented text file.",
        synopsis="[options] [FILE]",
        no_args="Show this help and exit.",
        examples=(
            ("Render a definition", "project.tree"),
            ("Create the default template", "--init"),
            ("Create a named template", "--init docs.tree"),
            (
                "Recover indentation from a tree",
                "--from-tree result.tree > project.tree",
            ),
            ("Print the rules and a sample definition", "--example"),
        ),
        notes=(
            "Choose one of FILE, --example, --init or --from-tree.",
            "Indent with two spaces per level. End directory names with a slash.",
            "An entry with children but no trailing slash appears collapsed.",
        ),
    )
    parser.add_argument(
        "source",
        nargs="?",
        metavar="FILE",
        help="Indentation file to render.",
    )
    action_group = parser.add_argument_group(
        "Templates and conversion"
    ).add_mutually_exclusive_group()
    action_group.add_argument(
        "--example",
        action="store_true",
        help="Show indentation rules and an example.",
    )
    action_group.add_argument(
        "--init",
        nargs="?",
        const="project.tree",
        metavar="FILE",
        help="Create an editable example file; default: project.tree.",
    )
    parser.add_argument(
        "--log",
        action="store_true",
        help="Enable diagnostic output.",
    )
    action_group.add_argument(
        "--from-tree",
        metavar="FILE",
        help="Convert a rendered tree file to indentation text.",
    )
    args = parser.parse_args()

    global DEBUG_MODE
    DEBUG_MODE = args.log
    generator = TreeGenerator()

    try:
        if args.source and (args.example or args.init is not None or args.from_tree is not None):
            parser.error("FILE cannot be used with --example, --init or --from-tree.")
        if args.example:
            print(generator.format_rules())
            return 0
        if args.init:
            generator.create_example_file(args.init)
            print(CLIStyle.color(f"Example file created: {args.init}"))
            return 0
        if args.from_tree:
            sys.stdout.write(
                generator.to_indentation_text(
                    generator.load_rendered_tree_file(args.from_tree)
                )
            )
            return 0
        if not args.source:
            parser.print_help()
            return 0

        generator.render(generator.load_tree_file(args.source))
        return 0
    except FileExistsError:
        print(f"Error: '{args.init}' already exists.", file=sys.stderr)
        return 1
    except (TreeParseError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nOperation cancelled.", file=sys.stderr)
        return 0
    except Exception as error:
        print(f"Unexpected error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            from colorama import init as colorama_init
        except ImportError:
            pass
        else:
            colorama_init(autoreset=True)

    sys.exit(main())
