"""Auto-discover edges from an Obsidian vault.

For every note of type `repo`, find which notes of type `tech` are mentioned
in the repo note's body by substring (case-insensitive, whitespace-collapsed)
matching against the tech note's title (its exact basename without `.md`).
"""

import os
import re

_FRONTMATTER_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*\n?", re.DOTALL)


def _collapse(text: str) -> str:
    """Collapse any run of whitespace into a single space and strip ends."""
    return re.sub(r"\s+", " ", text).strip()


def _parse_note(text: str):
    """Split a note into (type, body).

    Minimal frontmatter: the first `---\\n...\\n---` block at the very start
    of the file. `type:` lines inside it yield the note's type. Everything
    after the closing `---` is the body. If no frontmatter is present, the
    whole file is treated as body with type None.
    """
    ntype = None
    body = text
    if text.startswith("---"):
        m = _FRONTMATTER_RE.match(text)
        if m:
            frontmatter = m.group(1)
            body = text[m.end():]
            for line in frontmatter.splitlines():
                stripped = line.lstrip()
                if stripped.startswith("type:"):
                    ntype = stripped.split(":", 1)[1].strip()
                    break
    return ntype, body


def _read_notes(vault: str):
    """Walk `vault` and return list of (basename, type, body) for each .md note.

    Directories whose name starts with '.' (e.g. .obsidian) are skipped.
    Unreadable / non-UTF-8 files are silently ignored.
    """
    notes = []
    for root, dirs, files in os.walk(vault):
        # prune hidden directories in place so the walk skips them
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if not name.endswith(".md"):
                continue
            path = os.path.join(root, name)
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    text = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
            ntype, body = _parse_note(text)
            notes.append((name[:-3], ntype, body))
    return notes


def edges(vault: str) -> list:
    """Return list of (source_title, [target_title, ...]).
    source = a note of type 'repo'; target = a note of type 'tech' whose
    title appears in the repo note's body as a WHOLE WORD/PHRASE (word-
    boundary regex, case-insensitive). Bare substring matching is avoided so
    short/ambiguous titles (e.g. 'x') cannot match inside unrelated words.
    Titles are exact note basenames WITHOUT '.md'. NEVER modify files."""
    notes = _read_notes(vault)

    # Build the set of tech titles (deterministic order via sort).
    tech_titles = sorted(b for (b, t, _) in notes if t == "tech")

    # Pre-compile whole-word matchers; skip tiny/ambiguous titles (<3 chars).
    tech_pats = {}
    for t in tech_titles:
        needle = _collapse(t).lower()
        if len(needle) < 3:
            continue
        # allow internal non-word chars (e.g. 'C++', 'Graph-RAG'); bound by \b
        esc = re.escape(needle)
        tech_pats[t] = re.compile(rf"(?<![\w]){esc}(?![\w])", re.IGNORECASE)

    result = []
    for repo_title, repo_type, repo_body in notes:
        if repo_type != "repo":
            continue
        targets = [t for t, pat in tech_pats.items() if pat.search(repo_body)]
        if targets:
            result.append((repo_title, targets))
    return result
