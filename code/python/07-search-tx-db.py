# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
import textwrap
from typing import Any, Iterator, TextIO

db_path = "2tencent_data.db"
sql_path = "sql.sql"


def iter_sql_statements(script: str) -> Iterator[str]:
    """Let SQLite recognize terminators and execute the final tail as written."""
    start = 0
    for end, char in enumerate(script, 1):
        if char != ";":
            continue
        candidate = script[start:end]
        if sqlite3.complete_statement(candidate):
            start = end
            statement = candidate.strip()
            if statement != ";":
                yield statement

    tail = script[start:].strip()
    if tail:
        yield tail


def execute_sql_from_file(db_file: str, sql_file: str) -> bool:
    """Run the statements in order and report whether the commit succeeded."""
    if not os.path.exists(db_file):
        print(f"db_file not found: {db_file}", file=sys.stderr)
        return False

    if not os.path.exists(sql_file):
        print(f"sql file not found: {sql_file}", file=sys.stderr)
        return False

    connection = None
    try:
        connection = sqlite3.connect(db_file)
        cursor = connection.cursor()
        print(f"connecting to {db_file}")

        with open(sql_file, "r", encoding="utf-8") as file:
            sql_script = file.read()

        for statement in iter_sql_statements(sql_script):
            print(f"\nrun sql: {statement}")
            cursor.execute(statement)

            if cursor.description is not None:
                for row in cursor:
                    print(row)

        connection.commit()
        print("\nsql done")
        return True

    except sqlite3.Error as e:
        print(f"SQLite error: {e}", file=sys.stderr)
        return False
    except (OSError, UnicodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return False
    finally:
        if connection is not None:
            connection.close()
            print("connection closed")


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
    """Execute the configured SQL file against the local database."""
    parser = ColoredArgumentParser(
        title="TX Database",
        description="Run SQL statements against a local SQLite database and print the results.",
        synopsis="[options]",
        no_args=f"Runs {sql_path} against {db_path} and commits changes.",
        examples=(
            ("Run the configured SQL file", ""),
            ("Show help without opening the database", "--help"),
        ),
        notes=(
            "Both files must exist in the current directory. The SQL file must use UTF-8.",
        ),
    )
    parser.parse_args()

    return 0 if execute_sql_from_file(db_path, sql_path) else 1


if __name__ == "__main__":
    raise SystemExit(main())
