# -*- coding: utf-8 -*-
# pip install ffmpeg-python
"""Convert video clips to GIF or move MP4 metadata to the beginning."""

import argparse
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
import textwrap
import traceback
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, BinaryIO, TextIO


class CLIStyle:
    """Terminal colors for status messages."""

    COLORS = {"TITLE": 7, "SUB_TITLE": 2, "CONTENT": 3, "EXAMPLE": 7, "ERROR": 2}

    @staticmethod
    def color(text: str, color: int = 3, *, stream: TextIO | None = None) -> str:
        """Return text wrapped in an ANSI color."""
        if stream is None:
            stream = sys.stdout
        if not stream.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
            return text
        return f"\033[1;3{color - 1}m{text}\033[0m" if color else text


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


def parse_time(value: str) -> Decimal:
    """Parse nonnegative seconds or HH:MM:SS[.fraction] as exact seconds."""
    if not re.fullmatch(r"(?:\d+:\d{2}:)?\d+(?:\.\d+)?", value):
        raise argparse.ArgumentTypeError("Use seconds or HH:MM:SS[.fraction].")
    parts = value.split(":")
    try:
        if len(parts) == 1:
            return Decimal(parts[0])
        hours, minutes, seconds = int(parts[0]), int(parts[1]), Decimal(parts[2])
        if minutes >= 60 or seconds >= 60:
            raise argparse.ArgumentTypeError("Minutes and seconds must be below 60.")
        return Decimal(hours * 3600 + minutes * 60) + seconds
    except (InvalidOperation, ValueError) as exc:
        raise argparse.ArgumentTypeError("Invalid timestamp.") from exc


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = ColoredArgumentParser(
        title="FFmpeg helper",
        description="Convert video to GIF or optimize MP4 for progressive playback.",
        synopsis="[--log] FUNCTION ...",
        no_args="Report a missing function and exit with status 2.",
        examples=(
            ("Convert a video clip to GIF", "gif -s 1.25 -e 3.75 input.mp4 output.gif"),
            ("Optimize an MP4 in place", "mp4 moov input.mp4"),
        ),
        notes=("Requires ffmpeg-python and the ffmpeg executable.",),
    )
    parser.add_argument(
        "--log", action="store_true", help="Show the FFmpeg command and debug errors"
    )
    commands = parser.add_subparsers(dest="function", metavar="FUNCTION", required=True)
    gif = commands.add_parser(
        "gif",
        help="Convert video to GIF",
        group="Conversion",
        description="Convert a video or a selected interval to GIF.",
        synopsis="[options] SRC_FILE TARGET_FILE",
        examples=(
            (
                "Select a clip using timestamps",
                "-s 00:00:01.250 -e 3.75 in.mp4 out.gif",
            ),
        ),
        notes=(
            "Use seconds or HH:MM:SS[.fraction]. Start is inclusive and end is exclusive.",
            "Both positions refer to the source. GIF timing depends on source frames and GIF's 0.01-second resolution.",
        ),
    )
    gif.add_argument(
        "-s",
        "--start",
        type=parse_time,
        default=Decimal(0),
        metavar="TIME",
        help="Start position (default: 0)",
    )
    gif.add_argument(
        "-e",
        "--end",
        type=parse_time,
        metavar="TIME",
        help="End position in the source",
    )
    gif.add_argument("src_file", metavar="SRC_FILE", help="Input video")
    gif.add_argument("target_file", metavar="TARGET_FILE", help="New GIF file")
    notes = (
        "Files with moov before media data are skipped.",
        "The source is replaced only after FFmpeg succeeds.",
    )
    mp4 = commands.add_parser(
        "mp4",
        help="Process MP4 files",
        group="Optimization",
        description="Process MP4 files without re-encoding.",
        synopsis="ACTION ...",
        examples=(("Optimize an MP4 in place", "moov input.mp4"),),
        notes=notes,
    )
    mp4_actions = mp4.add_subparsers(dest="mp4_action", metavar="ACTION", required=True)
    moov = mp4_actions.add_parser(
        "moov",
        help="Move MP4 metadata to the front",
        description="Move MP4 moov metadata before media data without re-encoding.",
        synopsis="MP4_FILE",
        examples=(("Optimize an MP4 in place", "input.mp4"),),
        notes=notes,
    )
    moov.add_argument(
        "src_file", metavar="MP4_FILE", help="MP4 file to update in place"
    )
    return parser


def read_box(file: BinaryIO, position: int, end: int) -> tuple[bytes, int, int] | None:
    """Read and validate a box header within the given boundary."""
    if position + 8 > end:
        return None
    file.seek(position)
    header = file.read(8)
    if len(header) != 8:
        return None
    box_size = int.from_bytes(header[:4], "big")
    header_size = 8
    if box_size == 1:
        extended_size = file.read(8)
        if len(extended_size) != 8:
            return None
        box_size = int.from_bytes(extended_size, "big")
        header_size = 16
    elif box_size == 0:
        box_size = end - position
    if box_size < header_size or box_size > end - position:
        return None
    return header[4:], position + header_size, position + box_size


def moov_is_unfragmented(file: BinaryIO, position: int, end: int) -> bool:
    """Detect the movie-extends box that marks a fragmented MP4."""
    while position < end:
        child = read_box(file, position, end)
        if child is None or child[0] == b"mvex":
            return False
        position = child[2]
    return True


def moov_precedes_media(source: Path) -> bool:
    """Check for a complete front-loaded moov before the first media box."""
    file_size = source.stat().st_size
    position = 0
    found_moov = False
    with source.open("rb") as file:
        while position < file_size:
            box = read_box(file, position, file_size)
            if box is None:
                return False
            kind, content_start, box_end = box
            if kind == b"moov":
                found_moov = moov_is_unfragmented(file, content_start, box_end)
            elif kind == b"moof":
                return False
            elif kind == b"mdat":
                return found_moov
            position = box_end
    return False


def convert(args: argparse.Namespace) -> None:
    """Convert via a temporary file and publish the result after success."""
    if args.function == "gif" and args.end is not None and args.end <= args.start:
        raise ValueError("End must be greater than start.")

    source = Path(args.src_file).resolve(strict=True)
    if not source.is_file():
        raise ValueError(f"Input is not a regular file: {source}")
    in_place = args.function == "mp4"
    if in_place and moov_precedes_media(source):
        print(CLIStyle.color(f"Already optimized; skipped: {source}", 3))
        return
    try:
        import ffmpeg
    except ImportError as exc:
        raise RuntimeError("Missing ffmpeg-python; install it with: pip install ffmpeg-python") from exc
    if not hasattr(ffmpeg, "input"):
        raise RuntimeError("Incorrect ffmpeg package; install ffmpeg-python, not ffmpeg.")
    if shutil.which("ffmpeg") is None:
        raise FileNotFoundError("The ffmpeg executable was not found in PATH.")

    if in_place:
        target = source
    else:
        target = Path(args.target_file).absolute()
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Output already exists: {target}")
    original_stat = source.stat()
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        source_stream = ffmpeg.input(str(source))
        if args.function == "gif":
            options: dict[str, Any] = {"start": str(args.start)}
            if args.end is not None:
                options["end"] = str(args.end)
            video = source_stream.video.filter("trim", **options).filter("setpts", "PTS-STARTPTS")
            command = ffmpeg.output(video, str(temporary), format="gif", fps_mode="passthrough")
        else:
            command = ffmpeg.output(source_stream, str(temporary), format="mp4", map="0", c="copy", movflags="+faststart")
        command = command.global_args("-hide_banner", "-loglevel", "error", "-nostdin").overwrite_output()
        if args.log:
            print(CLIStyle.color(shlex.join(ffmpeg.compile(command)), 7, stream=sys.stderr), file=sys.stderr)
        try:
            ffmpeg.run(command)
        except ffmpeg.Error as exc:
            raise RuntimeError("FFmpeg failed; output was not replaced.") from exc
        if temporary.stat().st_size == 0:
            raise RuntimeError("FFmpeg produced an empty output; check the selected interval.")
        if in_place:
            current_stat = source.stat()
            if (current_stat.st_dev, current_stat.st_ino, current_stat.st_size, current_stat.st_mtime_ns) != (
                original_stat.st_dev, original_stat.st_ino, original_stat.st_size, original_stat.st_mtime_ns
            ):
                raise RuntimeError("Source changed during conversion; it was not replaced.")
            temporary.chmod(stat.S_IMODE(original_stat.st_mode))
            os.replace(temporary, target)
        else:
            os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    print(CLIStyle.color(f"Created: {target}", 3))


def main() -> int:
    """Parse arguments and run the requested conversion."""
    args = build_parser().parse_args()
    try:
        convert(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        if args.log:
            traceback.print_exc()
        print(CLIStyle.color(f"Error: {exc}", 2, stream=sys.stderr), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
