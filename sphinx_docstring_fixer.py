#!/usr/bin/env python3
"""

sphinx_docstring_fixer.py

Quickly clean up Python docstrings to be Sphinx/docutils-friendly and report issues.

Features

- AST-based docstring extraction: module, class, function, async function
- Heuristic auto-fixes:
  - Ensure blank line before/after lists
  - Ensure blank line after '::' or '.. code-block::'
  - Normalize bullets (convert '•' or '*' bullets to '-')
  - Escape suspicious trailing asterisks that trigger "Inline emphasis start-string without end-string"
  - Ensure a period after summary line (optional; off by default)
- Report remaining docutils warnings/errors per docstring (if docutils is available)
- Modes: --check (no changes), --apply (in-place), --report <file.tsv>


Usage
    python sphinx_docstring_fixer.py /path/to/project --check
    python sphinx_docstring_fixer.py /path/to/project --apply --report report.tsv
"""
"""
import argparse
import ast
import re
import sys
from pathlib import Path
from typing import List, Tuple, Optional

try:
    from docutils.core import publish_doctree
    DOCUTILS = True
except Exception:
    DOCUTILS = False

LIST_ITEM = re.compile(r'^\s*([\-*•]|\d+\.)\s+\S')
CODEBLOCK_LINE = re.compile(r'^\s*(::|\.\.\s+\w*code-block::.*)\s*$')
STAR_BULLET = re.compile(r'^\s*\*\s+\S')
DOT_BULLET = re.compile(r'^\s*•\s+\S')
UNBALANCED_TRAIL_STARS = re.compile(r'(?<!\\)(\*{1,2})(\s*$)')  # '*' or '**' at line end
TRIPLE_QUOTE_START = re.compile(r'^\s*[ruRU]{0,2}("""|\'\'\')')
TRIPLE_QUOTE_END = re.compile(r'("""|\'\'\')\s*$')

def split_lines(text: str) -> List[str]:
    return text.splitlines()

def join_lines(lines: List[str]) -> str:
    return "\n".join(lines)

def ensure_blank_lines_for_lists(lines: List[str]) -> int:
    changes = 0
    i = 0
    n = len(lines)
    while i < n:
        if LIST_ITEM.match(lines[i]):
            # before
            if i > 0 and lines[i-1].strip() != "":
                lines.insert(i, "")
                changes += 1
                i += 1
                n += 1
            # advance to end of list block
            j = i
            while j < n and (LIST_ITEM.match(lines[j]) or lines[j].strip() == ""):
                j += 1
            # after
            if j < n and lines[j].strip() != "":
                lines.insert(j, "")
                changes += 1
                n += 1
            i = j
        else:
            i += 1
    return changes

def ensure_blank_line_after_codeblocks(lines: List[str]) -> int:
    changes = 0
    i = 0
    n = len(lines)
    while i < n:
        if CODEBLOCK_LINE.match(lines[i]):
            if i+1 < n and lines[i+1].strip() != "":
                lines.insert(i+1, "")
                changes += 1
                n += 1
                i += 1
        i += 1
    return changes

def normalize_bullets(lines: List[str]) -> int:
    """Convert '• ' and '* ' bullets to '-' to avoid emphasis parser issues."""
    changes = 0
    for idx, line in enumerate(lines):
        if DOT_BULLET.match(line):
            lines[idx] = re.sub(r'^\s*•\s+', lambda m: m.group(0).replace("•", "-"), line, count=1)
            changes += 1
        elif STAR_BULLET.match(line):
            # Only convert star bullets that start the line; leave inline *emphasis* intact
            lines[idx] = re.sub(r'^\s*\*\s+', lambda m: m.group(0).replace("*", "-"), line, count=1)
            changes += 1
    return changes

def escape_trailing_asterisks(lines: List[str]) -> int:
    changes = 0
    for i, line in enumerate(lines):
        new = UNBALANCED_TRAIL_STARS.sub(lambda m: "\\" + m.group(1) + m.group(2), line)
        if new != line:
            lines[i] = new
            changes += 1
    return changes

def fix_docstring_text(text: str, ensure_summary_period: bool=False) -> Tuple[str, int]:
    lines = split_lines(text)
    total_changes = 0
    total_changes += normalize_bullets(lines)
    total_changes += ensure_blank_lines_for_lists(lines)
    total_changes += ensure_blank_line_after_codeblocks(lines)
    total_changes += escape_trailing_asterisks(lines)

    if ensure_summary_period and lines:
        # Add a trailing period to the first non-empty line if missing.
        for i, ln in enumerate(lines):
            if ln.strip():
                if not ln.strip().endswith((".", ":", "?", "!", "::")):
                    lines[i] = ln.rstrip() + "."
                    total_changes += 1
                break

    return join_lines(lines), total_changes

def get_docstring_node(body):
    if not body:
        return None
    first = body[0]
    if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant) and isinstance(first.value.value, str):
        return first
    return None

def iter_docstring_spans(source: str, path: Path):
    """Yield (kind, name, start_line, end_line, text) for each docstring in module/class/function."""
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        yield ("<parse-error>", path.name, e.lineno or 1, e.lineno or 1, f"Syntax error: {e}")
        return

    # Module-level docstring
    node = get_docstring_node(tree.body)
    if node:
        text = ast.get_docstring(tree, clean=False) or ""
        yield ("module", path.stem, node.lineno, node.end_lineno, text)

    items = []

    class Collector(ast.NodeVisitor):
        def visit_ClassDef(self, cls: ast.ClassDef):
            dn = get_docstring_node(cls.body)
            if dn:
                txt = ast.get_docstring(cls, clean=False) or ""
                items.append(("class", cls.name, dn.lineno, dn.end_lineno, txt))
            for n in cls.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fd = get_docstring_node(n.body)
                    if fd:
                        txt = ast.get_docstring(n, clean=False) or ""
                        items.append(("method", f"{cls.name}.{n.name}", fd.lineno, fd.end_lineno, txt))
            self.generic_visit(cls)

        def visit_FunctionDef(self, fn: ast.FunctionDef):
            dn = get_docstring_node(fn.body)
            if dn:
                txt = ast.get_docstring(fn, clean=False) or ""
                items.append(("function", fn.name, dn.lineno, dn.end_lineno, txt))
            self.generic_visit(fn)

        def visit_AsyncFunctionDef(self, fn: ast.AsyncFunctionDef):
            dn = get_docstring_node(fn.body)
            if dn:
                txt = ast.get_docstring(fn, clean=False) or ""
                items.append(("function", fn.name, dn.lineno, fn.end_lineno, txt))
            self.generic_visit(fn)

    Collector().visit(tree)
    for it in items:
        yield it

TRIPLE_QUOTE_LINE = re.compile(r'^\s*[ruRU]{0,2}("""|\'\'\')')
TRIPLE_QUOTE_END_LINE = re.compile(r'("""|\'\'\')\s*$')

def apply_span_replacement(lines: List[str], start: int, end: int, new_body: str) -> None:
    """Replace the body (between first and last lines) of a triple-quoted docstring with new_body."""
    # Assumes docstring spans complete lines from start..end (1-based)
    body_lines = new_body.splitlines()
    # Keep the opening and closing lines intact
    opening = lines[start-1]
    closing = lines[end-1]
    lines[start:end-1] = body_lines + [closing]

def docutils_check(text: str):
    if not DOCUTILS:
        return ["docutils not installed — skipping parse check"]
    try:
        dt = publish_doctree(text)
        msgs = []
        for n in dt.traverse():
            if getattr(n, 'tagname', '') == 'system_message':
                level = n.get('level', 0)
                t = n.get('type', '')
                line = n.get('line', '?')
                msgs.append(f"{t.upper()} (level {level}) at line {line}: {n.astext().splitlines()[0]}")
        return msgs
    except Exception as e:
        return [f"PARSE-ERROR: {e}"]

def process_file(path: Path, apply: bool, ensure_period: bool):
    src = path.read_text(encoding='utf-8', errors='ignore')
    lines = src.splitlines()
    changes = 0
    results = []
    for (kind, name, start, end, text) in iter_docstring_spans(src, path):
        fixed, c = fix_docstring_text(text, ensure_period)
        issues = docutils_check(fixed)
        results.append((kind, name, start, end, c, issues))
        if c and apply:
            apply_span_replacement(lines, start, end, fixed)
            changes += c
    if apply and changes:
        path.write_text("\n".join(lines), encoding='utf-8')
    return changes, results

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", help="Project root to scan")
    ap.add_argument("--glob", default="**/*.py", help="Glob of files to include (default **/*.py)")
    ap.add_argument("--apply", action="store_true", help="Apply fixes in-place")
    ap.add_argument("--ensure-summary-period", action="store_true", help="Ensure first summary line ends with a period")
    ap.add_argument("--report", help="Write a TSV report of results")
    args = ap.parse_args()

    root = Path(args.root)
    files = sorted(root.glob(args.glob))
    total_changes = 0
    rows = []
    for f in files:
        if not f.is_file():
            continue
        chg, res = process_file(f, apply=args.apply, ensure_period=args.ensure_summary_period)
        total_changes += chg
        for (kind, name, start, end, fixes, issues) in res:
            rows.append((str(f), kind, name, start, end, fixes, "; ".join(issues)))

    print(f"Processed {len(files)} files. Total edits applied: {total_changes}.")
    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            fh.write("file\tkind\tname\tstart\tend\tfixes\tissues\n")
            for r in rows:
                fh.write("\t".join(map(str, r)) + "\n")
        print(f"Wrote report to {args.report}")

if __name__ == "__main__":
    main()