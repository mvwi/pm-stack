#!/usr/bin/env python3
"""Show a chief-of-staff status file in a terminal pane, redrawn every 2 s.

The file is plain Markdown: a `# Goal` line, then `## Needs you`, `## Working`
and `## Done` sections. This script adds the colour, wrapping and age; the
model only writes text.

Usage: status.py FILE [--once]
"""
import os
import re
import shutil
import signal
import sys
import textwrap
import time

BOLD, DIM, RESET = "\033[1m", "\033[2m", "\033[0m"
YELLOW, CYAN, GREEN, RED = "\033[33m", "\033[36m", "\033[32m", "\033[31m"
SECTION_COLOR = {"needs you": YELLOW, "working": CYAN, "done": DIM}


def inline(text):
    text = re.sub(r"\*\*(.+?)\*\*", BOLD + r"\1" + RESET, text)
    return re.sub(r"`(.+?)`", CYAN + r"\1" + RESET, text)


def age(path):
    secs = int(time.time() - os.path.getmtime(path))
    if secs < 60:
        return f"{secs}s ago", DIM
    mins = secs // 60
    # A view untouched for 15 minutes is likely stale; make that visible.
    return (f"{mins}m ago", RED if mins >= 15 else DIM)


def render(path, width):
    # The file may quote worker or web text; drop control codes so it can't drive the terminal.
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", open(path).read())
    lines = text.splitlines()
    sections = {}
    current = None
    for line in lines:
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current and line.strip():
            sections[current].append(line)
    out = []
    needs = 0
    title = next((l[2:] for l in lines if l.startswith("# ")), "Status")
    when, color = age(path)
    out.append(f"{BOLD}{title}{RESET}  {color}{when}{RESET}")
    for name, body in sections.items():
        key = name.lower()
        tint = SECTION_COLOR.get(key, "")
        items = [l for l in body if re.match(r"\s*(\d+\.|-)\s+(?!(none|nothing|-)\s*$)", l, re.I)]
        if key == "needs you":
            needs = len(items)
        out.append("")
        if key == "needs you" and not items:
            out.append(f"{GREEN}{BOLD}Needs you: nothing{RESET}")
            continue
        count = f" ({len(items)})" if key == "needs you" else ""
        out.append(f"{tint}{BOLD}{name.upper()}{count}{RESET}")
        for line in body:
            indent = len(line) - len(line.lstrip())
            m = re.match(r"(\s*)(\d+\.|-)\s+(.*)", line)
            if m:
                marker, text = m.group(2), m.group(3)
                lead = " " * indent + marker + " "
                rest = " " * len(lead)
            else:
                text, lead, rest = line.strip(), " " * indent, " " * indent
            wrapped = textwrap.wrap(text, max(width - len(lead), 20)) or [""]
            for i, part in enumerate(wrapped):
                prefix = lead if i == 0 else rest
                if i == 0 and m and key == "needs you":
                    prefix = prefix.replace(marker, YELLOW + BOLD + marker + RESET)
                body_text = inline(part)
                if key == "done":
                    body_text = DIM + part + RESET
                elif key == "working" and "blocked" in text.lower():
                    if i == 0 and m:
                        prefix = prefix.replace(marker, "✕", 1)
                    body_text = RED + inline(part).replace(RESET, RESET + RED) + RESET
                out.append(prefix + body_text)
    return "\n".join(out), title, needs


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    once = "--once" in sys.argv
    seen = None
    # Turn kill/hangup into a normal exit so the finally block restores the screen.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    signal.signal(signal.SIGHUP, lambda *_: sys.exit(0))
    if not once:
        # Alternate screen has no scrollback, so old frames can't pile up there.
        print("\033[?1049h\033[?25l", end="", flush=True)
    try:
        while True:
            cols, rows = shutil.get_terminal_size((60, 20))
            try:
                screen, title, needs = render(path, cols - 1)
            except FileNotFoundError:
                screen, title, needs = f"{DIM}waiting for {path}{RESET}", "Status", 0
            if once:
                print(screen)
                return
            lines = screen.split("\n")
            # Never print past the last row, or the screen scrolls. Done is last, so it goes first.
            if len(lines) > rows:
                lines = lines[: rows - 1] + [f"{DIM}… {len(lines) - rows + 1} more lines{RESET}"]
            # Pane/tab title shows open questions even when the pane is out of sight.
            label = f"{title}: {needs} need you" if needs else title
            # Ring only when a question is added after the first draw.
            bell = "\a" if seen is not None and needs > seen else ""
            seen = needs
            # Overwrite in place instead of clearing, so the pane doesn't flicker.
            frame = "\033[K\n".join(lines) + "\033[K\033[J"
            print(f"\033]0;{label}\a{bell}\033[H{frame}", end="", flush=True)
            time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        if not once:
            print("\033[?25h\033[?1049l", end="", flush=True)


if __name__ == "__main__":
    main()
