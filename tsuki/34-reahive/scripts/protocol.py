"""Public one-file operations supported by the isolated CLI."""

import re

LIMIT = 256 * 1024 * 1024
MAX_RESULT = 32 * 1024 * 1024
SAMPLE = "/opt/reahive/sample"
FILE_OPS = {
    "inspect-artifact",
    "inspect-file-strings",
    "inspect-byte-entropy",
    "inspect-native-exports",
    "inspect-native-load-image",
    "inspect-native-initializers",
    "list-architectures",
    "list-procedures",
    "analyze",
    "analyze-javascript-application",
}
SYMBOL_OPS = {"function", "decompile", "xrefs", "inspect-native-instruction"}
OPS = FILE_OPS | SYMBOL_OPS


def validate(args, name, size):
    if (
        not isinstance(args, list)
        or not args
        or not all(
            isinstance(x, str) and len(x) <= 512 and not any(ord(c) < 32 for c in x)
            for x in args
        )
    ):
        raise ValueError("invalid argument list")
    if not isinstance(name, str) or not 0 <= size <= LIMIT:
        raise ValueError("invalid input")
    op = args[0]
    if not name:
        if size:
            raise ValueError("unexpected body")
        if args in (["--version"], ["--help"], ["guide"]):
            return
        if (
            op == "guide"
            and len(args) == 2
            and re.fullmatch(r"references/[A-Za-z0-9_-]+\.md|SKILL\.md", args[1])
        ):
            return
        if op in OPS and args[1:] == ["--help"]:
            return
    if op not in OPS or len(args) < 2:
        raise ValueError("unsupported request; see reahive capabilities")
    if name:
        if (
            args[1] != "@"
            or name in (".", "..")
            or len(name.encode()) > 255
            or "/" in name
            or "\\" in name
            or not name.isprintable()
        ):
            raise ValueError("invalid file name or position")
    elif args[1] != SAMPLE:
        raise ValueError("use @/path/to/file or the built-in sample")
    rest = args[2:]
    if op in SYMBOL_OPS:
        if not rest or not rest[0] or rest[0].startswith(("-", "@")):
            raise ValueError("supply one symbol or address")
        rest = rest[1:]
    if rest not in ([], ["--json"]):
        raise ValueError("only --json is supported after positional arguments")
