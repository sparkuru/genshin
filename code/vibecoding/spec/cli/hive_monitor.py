"""Hive demo using the Catrice monitor renderer with synthetic activity."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sys
import time
import textwrap
from collections import Counter
from pathlib import Path

try:
    import curses
except Exception:  # pragma: no cover
    curses = None  # type: ignore[assignment]


_MAX_EVENTS = 40
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _clean(value: object, limit: int = 160) -> str:
    if not isinstance(value, str):
        return ""
    return _CONTROL.sub(" ", value).strip()[:limit]


def _short(value: object, limit: int = 8) -> str:
    text = _clean(value, 128)
    return text[:limit] if text else "-"


def _age_seconds(ts: object) -> int | None:
    if not isinstance(ts, (int, float)):
        return None
    return max(0, int(time.time()) - int(ts))


def _fmt_seconds(value: object) -> str:
    if not isinstance(value, (int, float)):
        return "-"
    seconds = max(0, int(value))
    minutes, sec = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:02d}h{minutes:02d}m"
    if minutes:
        return f"{minutes:02d}m{sec:02d}s"
    return f"{sec:02d}s"


def _fmt_ago(ts: object) -> str:
    age = _age_seconds(ts)
    if age is None:
        return "-"
    if age < 60:
        return f"{age}s ago"
    minutes, sec = divmod(age, 60)
    if minutes < 60:
        return f"{minutes}m ago"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}m ago"


def _model_label(row: dict) -> str:
    model = _clean(row.get("actual_model") or row.get("model") or "default", 80)
    effort = _clean(row.get("actual_effort") or row.get("effort"), 40)
    return f"{model} · {effort}" if effort else model


def _event_label(event: dict, *, relative: bool = True) -> str:
    kind = _clean(event.get("kind"), 40)
    part = _clean(event.get("part"), 40)
    item = _clean(event.get("item"), 40)
    tool = _clean(event.get("tool"), 40)
    program = _clean(event.get("program"), 40)
    file_name = _clean(event.get("file"), 80)
    status = _clean(event.get("status"), 40)
    label = (tool or part or item or kind or "event").upper()
    if program:
        label = f"RUN  {program}"
    elif file_name and (tool or item or part):
        label = f"{(tool or item or part).upper()}  {file_name}"
    elif tool:
        label = f"TOOL  {tool.upper()}"
    elif kind == "text":
        label = "TEXT"
    elif kind == "step_finish":
        label = "STEP"
    detail = ""
    if (
        status
        and status.upper() not in label
        and status.lower() not in {"ok", "running", "pending"}
    ):
        detail = status
    tail = f"  {detail}" if detail else ""
    age = f"  {_fmt_ago(event.get('t'))}" if relative else ""
    return f"{label}{tail}{age}".strip()


def _last_meaningful_event(row: dict) -> dict | None:
    events = row.get("events")
    if not isinstance(events, list):
        return None
    for event in reversed(events):
        if not isinstance(event, dict):
            continue
        kind = _clean(event.get("kind"), 40)
        if not kind or kind in {"step_start", "step_finish"}:
            continue
        if (
            _clean(event.get("tool"))
            or _clean(event.get("program"))
            or _clean(event.get("file"))
        ):
            return event
        item = _clean(event.get("item"), 40)
        if item and item not in {"agent_message", "reasoning"}:
            return event
        status = _clean(event.get("status"), 40)
        if kind not in {"text"} and status not in {
            "",
            "content",
            "finish",
            "completed",
        }:
            return event
    for event in reversed(events):
        if isinstance(event, dict) and _clean(event.get("kind"), 40) not in {
            "",
            "step_start",
            "step_finish",
        }:
            return event
    return None


def _group_rows(rows: list[dict]) -> list[dict]:
    groups: dict[str, dict] = {}
    order: list[str] = []
    for row in rows:
        domain = _clean(row.get("domain"), 4096) or "(unknown)"
        if domain not in groups:
            groups[domain] = {"domain": domain, "masters": {}, "master_order": []}
            order.append(domain)
        master = _clean(row.get("master"), 40) or "unknown"
        sid = _clean(row.get("master_session_id"), 128) or "-"
        key = f"{master}\n{sid}"
        bucket = groups[domain]["masters"]
        if key not in bucket:
            bucket[key] = {"master": master, "master_session_id": sid, "jobs": []}
            groups[domain]["master_order"].append(key)
        bucket[key]["jobs"].append(row)
    result = []
    for domain in order:
        group = groups[domain]
        result.append(
            {
                "domain": group["domain"],
                "masters": [group["masters"][k] for k in group["master_order"]],
            }
        )
    return result


def _title(rows: list[dict]) -> str:
    domains = len({_clean(r.get("domain"), 4096) for r in rows})
    masters = len(
        {
            (
                _clean(r.get("domain"), 4096),
                _clean(r.get("master"), 40),
                _clean(r.get("master_session_id"), 128) or "-",
            )
            for r in rows
        }
    )
    counts = Counter("review" if r.get("needs_review") else r["state"] for r in rows)
    summary = " · ".join(
        f"{counts[k]} {k}"
        for k in ("running", "review", "failed", "interrupted")
        if counts[k]
    )
    return f"Hive demo  ·  {domains} domain{'s' if domains != 1 else ''} · {masters} MA · {len(rows)} SA  |  {summary}"


def _state_label(row: dict) -> str:
    if row.get("silent"):
        return f"running · silent for {_fmt_seconds(row.get('age_seconds'))}"
    return "Awaiting review" if row.get("needs_review") else _clean(row.get("state"))


def _color_index(node: _Node) -> int:
    """Use the shared ANSI and curses basic foreground color numbers."""
    if not node.row:
        return 0
    if node.row.get("silent") or node.row.get("needs_review"):
        return 3
    return {"running": 2, "failed": 1, "finished": 4, "interrupted": 3}.get(
        node.row["state"], 0
    )


def _state_mark(state: object) -> str:
    if state == "running":
        return "●"
    if state in {"failed", "interrupted"}:
        return "!"
    return "○"


class _Node:
    def __init__(
        self,
        kind: str,
        key: tuple[str, ...],
        lines: list[str],
        row: dict | None = None,
        foldable: bool = False,
    ):
        self.kind = kind
        self.key = key
        self.lines = lines
        self.row = row
        self.foldable = foldable


def _fit(text: str, width: int) -> str:
    """Preserve distinctive job and model suffixes."""
    if len(text) <= width:
        return text
    if width < 3:
        return text[: max(0, width)]
    tail = width // 2
    return text[: width - tail - 1] + "…" + text[-tail:]


def _columns(
    width: int, name: str = "Workspace / Job", row: dict | None = None, prefix: str = ""
) -> str:
    """Use the same column widths for the static and interactive trees."""
    narrow = width < 48
    status_width = 9 if narrow else 14
    elapsed = _fmt_seconds(row["seconds"]) if row else "Elapsed"
    right = f"{elapsed:>7}  "
    if width >= 58:
        number = str(row["round"]) if row else "Round"
        right = f"{number:>5}  " + right
    status = "Status"
    if row:
        state = row["state"]
        label = (
            "Silent"
            if row["silent"]
            else "Review"
            if row["needs_review"]
            else state.capitalize()
        )
        if narrow and not row["silent"]:
            label = {"finished": "Review", "interrupted": "Stopped"}.get(state, label)
        status = f"{_state_mark(state)} {label}"
    size = max(1, width - len(right) - status_width - len(prefix) - 2)
    return f"{prefix}{_fit(name, size):<{size}}  {right}{status}"


def _activity(row: dict) -> str:
    event = _last_meaningful_event(row)
    if row["silent"]:
        return f"Silent for {_fmt_seconds(row['age_seconds'])}"
    if not event:
        return "Waiting for activity"
    action = event.get("tool") or event.get("item") or event.get("kind") or "event"
    target = event.get("file") or event.get("program") or ""
    if event.get("program"):
        action = "Run"
    label = str(action).replace("_", " ").replace(".", " ").capitalize()
    return f"{label} {target}".rstrip() + f" · {_fmt_ago(event.get('t'))}"


def _build_nodes(
    rows: list[dict],
    collapsed: set[tuple[str, ...]] | None = None,
    *,
    width: int = 80,
    verbose: bool = False,
) -> list[_Node]:
    collapsed = collapsed or set()
    groups = _group_rows(rows)
    nodes: list[_Node] = []
    home = str(Path.home())
    for gi, group in enumerate(groups):
        domain = group["domain"]
        dkey = ("domain", domain)
        dfold = dkey in collapsed
        masters = group["masters"]
        sa_count = sum(len(m["jobs"]) for m in masters)
        suffix = f"  [+{len(masters)} MA / {sa_count} SA]" if dfold else ""
        path = (
            "~" + domain[len(home) :]
            if domain == home or domain.startswith(home + "/")
            else domain
        )
        nodes.append(_Node("domain", dkey, [_fit(path + suffix, width)], foldable=True))
        if dfold:
            continue
        for mi, master in enumerate(masters):
            mkey = ("master", domain, master["master"], master["master_session_id"])
            mfold = mkey in collapsed
            last_master = mi == len(masters) - 1
            branch = "└─" if last_master else "├─"
            cont = "   " if last_master else "│  "
            mname = _clean(master["master"], 40)
            sid = _short(master["master_session_id"], 8)
            jobs = master["jobs"]
            msuffix = f"  [+{len(jobs)} SA]" if mfold else ""
            nodes.append(
                _Node(
                    "master",
                    mkey,
                    [f"{branch} MA {mname} · {sid}{msuffix}"],
                    foldable=True,
                )
            )
            if mfold:
                continue
            for ji, row in enumerate(jobs):
                last_job = ji == len(jobs) - 1
                jbranch = "└─" if last_job else "├─"
                jcont = "   " if last_job else "│  "
                job = _clean(row.get("job"), 96)
                prefix = f"{cont}{jbranch} SA " if width >= 41 else "SA "
                indent = f"{cont}{jcont}   " if width >= 41 else "   "
                lines = [_columns(width, job, row, prefix)]
                if row["state"] == "running" or (
                    verbose and _last_meaningful_event(row)
                ):
                    lines.append(indent + _fit(_activity(row), width - len(indent)))
                if verbose:
                    info = f"{row['worker']} · {_model_label(row)}"
                    lines.append(indent + _fit(info, width - len(indent)))
                key = (
                    "job",
                    domain,
                    master["master"],
                    master["master_session_id"],
                    job,
                )
                nodes.append(_Node("job", key, lines, row=row))
        if gi != len(groups) - 1:
            nodes.append(_Node("gap", ("gap", domain), [""]))
    return nodes


def _summary(rows: list[dict], width: int) -> str:
    """Keep each count and its label together on small terminals."""
    title = _title(rows)
    header = title
    if len(title) >= width:
        header, _, summary = title.partition("  |  ")
        if len(header) >= width:
            header = f"Hive demo  ·  {len(rows)} jobs"
        if len(summary) >= width:
            summary = (
                summary.replace("running", "run")
                .replace("review", "rev")
                .replace("failed", "err")
                .replace("interrupted", "stop")
                .replace(" · ", "  ")
            )
        return header + "\n" + summary
    return header


def _render_tree(
    rows: list[dict],
    collapsed: set[tuple[str, ...]] | None = None,
    *,
    verbose: bool = False,
) -> str:
    if not rows:
        return "No active dispatches."
    width = min(120, shutil.get_terminal_size().columns)
    color = (
        sys.stdout.isatty()
        and "NO_COLOR" not in os.environ
        and os.getenv("TERM") != "dumb"
    )
    title = _summary(rows, width)
    lines = [title, "", _columns(width)]
    for node in _build_nodes(rows, collapsed, width=width, verbose=verbose):
        for index, line in enumerate(node.lines):
            if color and node.row and not index:
                start = line.rfind(_state_mark(node.row["state"]))
                line = f"{line[:start]}\033[3{_color_index(node)}m{line[start:]}\033[0m"
            elif color and not index and node.kind == "master":
                line = f"\033[36m{line}\033[0m"
            elif color and (index or node.kind == "domain"):
                line = f"\033[{2 if index else 1}m{line}\033[0m"
            lines.append(line)
    return "\n".join(lines).rstrip()


def _json_out(rows: list[dict]) -> int:
    print(json.dumps(rows, ensure_ascii=False))
    return 0


def _find_row(rows: list[dict], key: tuple[str, ...]) -> dict | None:
    if len(key) != 5:
        return None
    _, domain, master, sid, job = key
    for row in rows:
        if (
            _clean(row.get("domain"), 4096) == domain
            and _clean(row.get("master"), 40) == master
            and (_clean(row.get("master_session_id"), 128) or "-") == sid
            and _clean(row.get("job"), 96) == job
        ):
            return row
    return None


def _detail_lines(row: dict) -> list[str]:
    """Show normalized counts once and keep raw payloads off screen."""
    lines = [
        f"{_state_label(row)}  ·  Round {row.get('round', 0)}  ·  {_fmt_seconds(row.get('seconds'))} elapsed",
        f"Domain    {_clean(row.get('domain'), 4096)}",
        f"Task      {_clean(row.get('task'), 120)}",
        f"MA        {_clean(row.get('master'))} · {_short(row.get('master_session_id'), 12)}",
        f"SA        {_clean(row.get('worker'))} · {_short(row.get('session'), 12)}",
        f"Model     {_model_label(row)}",
    ]
    tokens = row.get("tokens") or row.get("usage") or {}
    values = []
    for key, label in (
        ("input", "input"),
        ("cached_input", "cached"),
        ("output", "output"),
    ):
        value = tokens.get(key)
        if isinstance(value, (float, int)):
            values.append(f"{value:,} {label}")
    if values:
        measurement = _clean(row.get("measurement")) or "unknown"
        lines.append(f"Tokens    {' · '.join(values)} ({measurement})")
    lines.extend(["", "Activity"])
    events = row.get("events") or []
    for event in events[-_MAX_EVENTS:]:
        ts = event.get("t")
        try:
            clock = time.strftime("%H:%M:%S", time.localtime(ts)) if ts else "--:--:--"
        except (ValueError, OSError, OverflowError):
            clock = "--:--:--"
        lines.append(f"  {clock}  {_event_label(event, relative=False)}")
    if not events:
        lines.append("  No recorded events.")
    return lines


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _flatten_lines(nodes: list[_Node]) -> list[tuple[_Node, str, bool]]:
    out: list[tuple[_Node, str, bool]] = []
    for node in nodes:
        for i, line in enumerate(node.lines):
            out.append((node, line, i == 0))
    return out


def _selectable(flat: list[tuple[_Node, str, bool]]) -> list[int]:
    items = [
        i
        for i, (node, _, first) in enumerate(flat)
        if first and node.kind in {"domain", "master", "job"}
    ]
    return items or [0]


def _draw(
    stdscr: "curses.window",
    rows: list[dict],
    nodes: list[_Node],
    selected: int,
    paused: bool,
    interval: float,
    message: str,
    verbose: bool,
) -> int:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    width = max(1, width)
    title = _summary(rows, width) if rows else "No active dispatches."
    status = "PAUSED" if paused else "live"
    header, _, summary = title.partition("\n")
    if summary:
        try:
            stdscr.addnstr(1, 0, summary, max(0, width - 1))
        except curses.error:
            pass
    if message:
        header = f"{header}  |  {_clean(message, 40)}"
    try:
        stdscr.addnstr(0, 0, header, width - 1, curses.A_BOLD)
        if rows:
            stdscr.addnstr(
                2, 2, _columns(min(120, width - 3)), max(0, width - 3), curses.A_DIM
            )
    except curses.error:
        pass

    flat = _flatten_lines(nodes)
    if not flat:
        flat = [(_Node("empty", ("empty",), []), "Waiting for new jobs…", False)]
    selectable = _selectable(flat)
    selected = _clamp(selected, 0, len(selectable) - 1)
    selected_line = selectable[selected]
    bar_width = min(122, width - 1)
    colors = "NO_COLOR" not in os.environ and curses.has_colors()

    view_height = max(1, height - 4)
    top = (
        _clamp(selected_line - view_height // 2, 0, max(0, len(flat) - view_height))
        if len(flat) > view_height
        else 0
    )
    for i in range(top, min(len(flat), top + view_height)):
        node, line, first = flat[i]
        attr = curses.A_BOLD if node.kind == "domain" else curses.A_NORMAL
        if first and colors and node.kind == "master":
            attr |= curses.color_pair(6)
        if not first:
            attr = curses.A_DIM
        y = 3 + i - top
        try:
            if i == selected_line and first:
                attr |= curses.A_REVERSE
                if colors and node.kind in {"master", "job"}:
                    color = (
                        curses.COLOR_CYAN
                        if node.kind == "master"
                        else _color_index(node)
                    )
                    attr |= curses.color_pair(color)
                stdscr.addnstr(y, 0, ("▸ " + line).ljust(bar_width), bar_width, attr)
                continue
            stdscr.addnstr(y, 2, line, max(0, width - 3), attr)
            if first and node.row and colors:
                start = line.rfind(_state_mark(node.row["state"]))
                stdscr.chgat(
                    y,
                    2 + start,
                    len(line) - start,
                    curses.color_pair(_color_index(node)),
                )
        except curses.error:
            pass
    toggle = "compact" if verbose else "verbose"
    footer = f"{status} {interval:g}s   q quit   v {toggle}   p pause   ↑↓ select   ←→ fold   Enter details"
    if len(footer) >= width:
        footer = f"{status}  q quit  p pause  v  ↑↓  ←→  Enter"
    try:
        stdscr.addnstr(height - 1, 0, footer, width - 1)
    except curses.error:
        pass
    stdscr.refresh()
    return selected


def _draw_detail(stdscr: "curses.window", row: dict, scroll: int) -> int:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    lines = [
        part
        for line in _detail_lines(row)
        for part in (
            textwrap.wrap(
                line, max(1, width - 1), subsequent_indent="  " if width > 4 else ""
            )
            or [""]
        )
    ]
    header = f"Detail: {_clean(row.get('job'), 96)}  |  q quit  esc back  arrows/PgUp/PgDn scroll"
    try:
        stdscr.addnstr(0, 0, header, max(0, width - 1))
    except curses.error:
        pass
    view_height = max(1, height - 2)
    max_scroll = max(0, len(lines) - view_height)
    scroll = _clamp(scroll, 0, max_scroll)
    for i, line in enumerate(lines[scroll : scroll + view_height]):
        try:
            stdscr.addnstr(1 + i, 0, line, max(0, width - 1))
            if (
                curses.has_colors()
                and "NO_COLOR" not in os.environ
                and line
                and line[0].isupper()
            ):
                stdscr.chgat(
                    1 + i, 0, min(len(line.split()[0]), width - 1), curses.color_pair(6)
                )
        except curses.error:
            pass
    footer = f"line {scroll + 1}/{max(1, len(lines))}"
    try:
        stdscr.addnstr(height - 1, 0, footer, max(0, width - 1))
    except curses.error:
        pass
    stdscr.refresh()
    return scroll


def _watch_curses(stdscr: "curses.window", interval: float, verbose: bool) -> int:
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    try:
        if "NO_COLOR" not in os.environ and curses.has_colors():
            curses.start_color()
            curses.use_default_colors()
            for index in range(1, 7):
                curses.init_pair(index, index, -1)
    except curses.error:
        pass
    curses.set_escdelay(50)
    stdscr.nodelay(False)
    stdscr.timeout(100)
    paused = False
    selected = 0
    collapsed: set[tuple[str, ...]] = set()
    detail_key: tuple[str, ...] | None = None
    detail_scroll = 0
    message = ""
    last_fetch = 0.0
    rows: list[dict] = []

    while True:
        now = time.monotonic()
        if not paused and (last_fetch == 0.0 or now - last_fetch >= interval):
            try:
                rows = snapshot()
                message = ""
            except Exception as exc:
                message = f"refresh error: {_clean(exc, 60)}"
            last_fetch = now

        nodes = _build_nodes(
            rows, collapsed, width=min(120, stdscr.getmaxyx()[1] - 3), verbose=verbose
        )
        flat = _flatten_lines(nodes)
        selectable = _selectable(flat)
        selected = _clamp(selected, 0, max(0, len(selectable) - 1))

        detail_row = _find_row(rows, detail_key) if detail_key else None
        if detail_key and detail_row is None:
            detail_row = {
                "job": detail_key[-1],
                "domain": detail_key[1],
                "master": detail_key[2],
                "master_session_id": detail_key[3],
                "state": "gone",
                "round": 0,
                "task": "",
                "worker": "",
                "events": [],
                "usage": {},
                "tokens": None,
                "review": None,
                "measurement": None,
                "seconds": None,
                "started": None,
                "last_event_at": None,
            }

        if detail_row is None:
            selected = _draw(
                stdscr, rows, nodes, selected, paused, interval, message, verbose
            )
        else:
            detail_scroll = _draw_detail(stdscr, detail_row, detail_scroll)

        try:
            key = stdscr.get_wch()
        except curses.error:
            key = None
        except KeyboardInterrupt:
            return 0
        if key is None:
            continue

        if isinstance(key, str) and key.lower() == "q":
            return 0
        if key in ("v", "V") and detail_row is None:
            verbose = not verbose
            continue
        if isinstance(key, str) and key.lower() == "p" and detail_row is None:
            paused = not paused
            continue

        if detail_row is not None:
            if key in (27, "\x1b", curses.KEY_BACKSPACE):
                detail_key = None
                detail_scroll = 0
                continue
            if key in (curses.KEY_UP, "k"):
                detail_scroll -= 1
            elif key in (curses.KEY_DOWN, "j"):
                detail_scroll += 1
            elif key == curses.KEY_PPAGE:
                detail_scroll -= max(1, stdscr.getmaxyx()[0] - 3)
            elif key == curses.KEY_NPAGE:
                detail_scroll += max(1, stdscr.getmaxyx()[0] - 3)
            elif key in (curses.KEY_HOME,):
                detail_scroll = 0
            elif key in (curses.KEY_END,):
                detail_scroll = 10**9
            continue

        if not flat:
            continue

        if key in (curses.KEY_UP, "k"):
            selected -= 1
        elif key in (curses.KEY_DOWN, "j"):
            selected += 1
        elif key == curses.KEY_PPAGE:
            selected -= max(1, stdscr.getmaxyx()[0] - 3)
        elif key == curses.KEY_NPAGE:
            selected += max(1, stdscr.getmaxyx()[0] - 3)
        elif key in (curses.KEY_LEFT, "h"):
            node = flat[selectable[_clamp(selected, 0, len(selectable) - 1)]][0]
            if node.kind in {"domain", "master"}:
                collapsed.add(node.key)
            elif node.kind == "job":
                idx = selectable[_clamp(selected, 0, len(selectable) - 1)]
                for i in range(idx - 1, -1, -1):
                    n, _, first = flat[i]
                    if first and n.kind in {"master", "domain"}:
                        collapsed.add(n.key)
                        break
        elif key in (curses.KEY_RIGHT, "l"):
            node = flat[selectable[_clamp(selected, 0, len(selectable) - 1)]][0]
            if node.kind in {"domain", "master"} and node.key in collapsed:
                collapsed.discard(node.key)
        elif key in ("\n", "\r", curses.KEY_ENTER):
            node = flat[selectable[_clamp(selected, 0, len(selectable) - 1)]][0]
            if node.kind in {"domain", "master"}:
                if node.key in collapsed:
                    collapsed.discard(node.key)
                else:
                    collapsed.add(node.key)
            elif node.kind == "job":
                detail_key = node.key
                detail_scroll = 0
        elif key in (27, "\x1b"):
            message = ""


def render_snapshot(verbose: bool = False) -> str:
    """Use the same tree for the tour and ps."""
    return _render_tree(snapshot(), verbose=verbose)


def run(args: argparse.Namespace) -> int:
    """Display one sample snapshot or open a terminal monitor."""
    interval = getattr(args, "interval", 2.0)
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError("Interval must be a positive finite number")
    interactive = (
        sys.stdin.isatty()
        and sys.stdout.isatty()
        and os.getenv("TERM") not in (None, "", "dumb")
    )
    if args.json or (args.command == "watch" and not interactive):
        return _json_out(snapshot())
    if args.command == "ps":
        print(render_snapshot(args.verbose))
        return 0
    if curses is None:
        raise ValueError("curses is unavailable, use ps or --json")
    try:
        return curses.wrapper(_watch_curses, interval, args.verbose)
    except curses.error as exc:
        raise ValueError("Cannot open the monitor. Try hive ps") from exc


START = time.monotonic()
JOBS = (
    ("heap", "codex", "a71f92bd", "help-layout", "running", 83, "help.ts"),
    ("heap", "codex", "a71f92bd", "narrow-terminal", "finished", 56, "wrap.ts"),
    ("heap", "opencode", "ba91268c", "installer-log", "running", 204, "display.ts"),
    ("neohive", "codex", "d837bc09", "peer-status", "running", 37, "peers.py"),
    ("neohive", "codex", "d837bc09", "browser-check", "failed", 18, "browser.py"),
    ("neohive", "codex", "d837bc09", "dashboard-copy", "interrupted", 42, "index.html"),
)


def snapshot() -> list[dict]:
    """Generate sample events without querying workers or files."""
    elapsed = int(time.monotonic() - START)
    now = int(time.time())
    rows = []
    for i, (project, master, sid, job, state, seconds, file) in enumerate(JOBS):
        live = state == "running"
        silent = job == "installer-log"
        age = 133 + elapsed if silent else (elapsed + i) % 6 if live else 25 + elapsed
        tick = (elapsed + i) // 6 if live and not silent else 0
        events = []
        for offset in range(3, -1, -1):
            event = dict(t=now - age - offset * 5, kind="tool")
            action = ("read", "edit", "run", "inspect")[(tick - offset) % 4]
            if action == "run":
                event["program"] = "pytest -q" if file.endswith(".py") else "pnpm test"
            else:
                event.update(tool=action, file=file)
            events.append(event)
        if not live:
            events[-1].update(status=state)
        rows.append(
            dict(
                domain=f"~/studio/{project}",
                master=master,
                master_session_id=sid,
                job=job,
                task=job.replace("-", " ").capitalize(),
                state=state,
                worker="codex" if i % 2 == 0 else "opencode",
                session=f"demo-{i + 1:04d}",
                model="gpt-5" if i % 2 == 0 else "local",
                effort="high",
                seconds=seconds + (elapsed if live else 0),
                round=1 + i % 3,
                needs_review=state == "finished",
                silent=silent,
                age_seconds=age,
                tokens=dict(
                    input=8300 + i * 310, cached_input=2400, output=721 + tick * 47
                ),
                measurement="sample",
                events=events,
            )
        )
    return rows
