"""Bidirectional edge extraction between project and repo notes in an Obsidian vault.

Stdlib only (os, re). Read-only: never modifies any files.
"""

import os
import re


def _collapse(text: str) -> str:
    """Collapse runs of whitespace to a single space and strip ends."""
    return re.sub(r"\s+", " ", text).strip()


def _parse_note(path: str):
    """Return (type_value, body) for a markdown note, or (None, body)."""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        raw = fh.read()

    body = raw
    note_type = None

    # Minimal frontmatter: leading '---\n ... \n---'
    if raw.startswith("---"):
        end = raw.find("\n---", 3)
        if end != -1:
            fm = raw[: end + 4]
            body = raw[end + 4:]
            for line in fm.splitlines():
                m = re.match(r"^\s*type\s*:\s*(.+?)\s*$", line)
                if m:
                    note_type = m.group(1).strip().strip('"').strip("'")
                    break

    return note_type, body


def edges(vault: str) -> list:
    """Return list of (source_title, [target_title, ...]).
    For each project note, find matching repo note(s): match if the project
    title equals the repo title (case-insensitive, whitespace-collapsed) OR
    the repo title appears as a substring in the project note's body (case-
    insensitive). Emit BIDIRECTIONAL edges: project -> matched repo(s) AND
    repo -> matched project(s). Titles = exact basenames WITHOUT '.md'.
    Matching is case-insensitive and whitespace-collapsed. NEVER modify files.
    """
    projects = {}   # title -> body
    repos = set()   # repo titles (basenames without .md)

    for root, dirs, files in os.walk(vault):
        # Skip hidden directories (e.g. .git, .obsidian)
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if not name.endswith(".md"):
                continue
            if name.startswith("."):
                continue
            title = name[:-3]
            note_type, body = _parse_note(os.path.join(root, name))
            if note_type is None:
                continue
            if note_type == "project":
                projects[title] = body
            elif note_type == "repo":
                repos.add(title)

    # source -> set(targets)
    adj = {}

    def add_edge(src, tgt):
        adj.setdefault(src, set()).add(tgt)

    repo_titles = list(repos)
    for p_title, p_body in projects.items():
        p_norm = _collapse(p_title).lower()
        for r_title in repo_titles:
            r_title_norm = _collapse(r_title).lower()
            # High-precision rule: link only when project and repo share the
            # exact (case/space-insensitive) title. Body-substring matching is
            # intentionally NOT used — long bodies naming many repos explode
            # into low-value noise (e.g. a showcase script referencing 43 repos).
            if p_norm == r_title_norm:
                add_edge(p_title, r_title)
                add_edge(r_title, p_title)

    # Build deterministic, combined result: projects first, then repos.
    sources = []
    seen = set()
    for title in sorted(projects):
        if title in adj:
            sources.append(title)
            seen.add(title)
    for title in sorted(repos):
        if title in adj and title not in seen:
            sources.append(title)

    result = [(src, sorted(adj[src])) for src in sources]
    return result
