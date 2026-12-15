#!/usr/bin/env python3
"""Finds references in the docs that lead nowhere. CI runs it on every pull request.

It checks, in the files that Git tracks:
- the relative links and anchors of every Markdown file, and its links to this repository on GitHub;
- the file paths in backticks that start at the repository root, such as `go/go.mod`;
- the rule numbers that docs, code and test vectors cite ("rule V6", "(V6)"), against docs/CROSS_SDK_RULES.md;
- the names of test vectors, constants and messages that docs/CROSS_SDK_RULES.md cites.

It cannot tell whether a sentence is true. Usage: python3 scripts/check-docs.py
"""

import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = "docs/CROSS_SDK_RULES.md"
VECTORS = "cross_test/test_vectors.json"
GITHUB = "https://github.com/t-0-network/provider-sdk/blob/master/"

tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
tracked = [name for name in tracked if (ROOT / name).is_file()]
top_level = {name.split("/")[0] for name in tracked if "/" in name}
errors: list[str] = []


def prose(name: str) -> list[tuple[int, str]]:
    """The numbered lines of a Markdown file outside its code blocks."""
    lines, fenced = [], False
    for number, line in enumerate((ROOT / name).read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced:
            lines.append((number, line))
    return lines


def anchors(name: str) -> set[str]:
    """The anchors GitHub gives the headings of a Markdown file."""
    found: dict[str, int] = {}
    for _, line in prose(name):
        if heading := re.match(r"#{1,6}\s+(.*)", line):
            text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading[1]).strip().lower()
            slug = "".join(c for c in text if c.isalnum() or c in " -_").replace(" ", "-")
            found[slug] = found.get(slug, -1) + 1
    return {slug if i == 0 else f"{slug}-{i}" for slug, last in found.items() for i in range(last + 1)}


def check_links(name: str) -> None:
    for number, line in prose(name):
        line = line.replace(GITHUB.replace("/blob/", "/tree/"), GITHUB)
        for target in re.findall(r"\]\(([^)\s]+)\)", line):
            base = ROOT if target.startswith(GITHUB) else (ROOT / name).parent
            target = target.removeprefix(GITHUB)
            if re.match(r"[a-z]+:", target):
                continue
            path, _, anchor = target.partition("#")
            file = (base / path).resolve() if path else ROOT / name
            if not file.exists():
                errors.append(f"{name}:{number}: no such file: {target}")
            elif anchor and file.suffix == ".md" and anchor not in anchors(str(file.relative_to(ROOT))):
                errors.append(f"{name}:{number}: no such heading: {target}")
        for path in re.findall(r"`([\w.-]+/[\w./-]+\.[a-z]\w*)`", line):
            in_repository = path.split("/")[0] in top_level and "..." not in path
            if in_repository and not (ROOT / path).exists() and not ((ROOT / name).parent / path).exists():
                errors.append(f"{name}:{number}: no such file: {path}")


def check_rule_numbers(name: str, rules: set[str]) -> None:
    try:
        text = (ROOT / name).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return
    pattern = r"\b[Rr]ules? ([GSCVK]\d+)\b" + (r"|\(([GSCVK]\d+)\)" if name.endswith((".md", ".json")) else "")
    for number, line in enumerate(text.splitlines(), 1):
        for match in re.finditer(pattern, line):
            if (rule := match[match.lastindex]) not in rules:
                errors.append(f"{name}:{number}: no rule {rule} in {RULES}")


def check_vector_names() -> None:
    vectors = json.loads((ROOT / VECTORS).read_text(encoding="utf-8"))
    cases = {
        case["name"] for section in vectors.values() if isinstance(section, list) for case in section if "name" in case
    }
    for number, line in prose(RULES):
        for name in re.findall(r"`([^`]+)`", line):
            if field := re.fullmatch(r"(messages|constants)\.(\w+)", name):
                known = field[2] in vectors[field[1]]
            elif line.startswith("- Check:") and re.fullmatch(r"[a-z0-9_]+", name):
                known = name in vectors
            elif line.startswith("- Check:") and re.fullmatch(r"[a-z0-9*-]+", name):
                known = bool(fnmatch.filter(cases, name))
            elif re.match(r"\| [A-Z]\w+ \|", line) and re.fullmatch(r"[a-z_]+", name) and name != "messages":
                known = name in vectors["messages"]
            else:
                continue
            if not known:
                errors.append(f"{RULES}:{number}: no {name} in {VECTORS}")


rule_numbers = {match[1] for _, line in prose(RULES) if (match := re.match(r"### ([A-Z]\d+)\.", line))}
for file_name in tracked:
    if file_name.endswith(".md"):
        check_links(file_name)
    check_rule_numbers(file_name, rule_numbers)
check_vector_names()

print("\n".join(errors) or "The docs have no dead references.")
sys.exit(1 if errors else 0)
