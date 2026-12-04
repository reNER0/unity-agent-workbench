"""Retrieve relevant excerpts from the project's curated Markdown notes."""

import re
from pathlib import Path

TERM = re.compile(r"[\w]{3,}", re.UNICODE)
HEADING = re.compile(r"^#{1,6}\s+")


def retrieve(root: Path, query: str, limit: int = 5) -> list[dict]:
    terms = set(TERM.findall(query.casefold()))
    if not terms:
        return []
    entries = [root / "AGENTS.md", root / "README.md"]
    docs = root / "docs"
    if docs.is_dir():
        entries.extend(sorted(docs.rglob("*.md"))[:40])
    matches = []
    for path in entries:
        if (not path.is_file() or not path.resolve().is_relative_to(root)
                or path.stat().st_size > 64_000):
            continue
        sections = []
        start, lines = 1, []
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if HEADING.match(line) and lines:
                sections.append((start, lines))
                start, lines = number, []
            lines.append(line)
        if lines:
            sections.append((start, lines))

        for start, lines in sections:
            excerpt = "\n".join(lines).strip()[:1800]
            body_terms = set(TERM.findall(excerpt.casefold()))
            heading_terms = set(TERM.findall(lines[0].casefold()))
            score = len(terms & body_terms) + 2 * len(terms & heading_terms)
            if score:
                name = path.relative_to(root).as_posix()
                matches.append((score, name, start, excerpt))
    matches.sort(key=lambda result: (-result[0], result[1], result[2]))
    return [{"path": name, "line": line, "excerpt": excerpt}
            for _, name, line, excerpt in matches[:limit]]
