"""edge_idea_refs.py

Link IDEA notes to other notes they reference by shared vocabulary.

Stdlib only (os, re). Read-only: never modifies any files in the vault.
"""

import os
import re

TOKEN_RE = re.compile(r'[a-z0-9]{4,}')


def _parse_note(text: str):
    """Split a note into (type, body_token_set).

    Minimal frontmatter parsing: if the file begins with '---' on the first
    line, treat the block between the first and second '---' lines as YAML
    frontmatter and scan it for a `type:` key. The body is everything after
    the closing '---'. If there is no frontmatter, the whole text is the body.
    """
    ftype = None
    body = text

    if text.startswith('---'):
        # Find the closing delimiter of the frontmatter block.
        lines = text.splitlines()
        # lines[0] is the opening '---'; look for the next '---'.
        end = None
        for i in range(1, len(lines)):
            if lines[i].strip() == '---':
                end = i
                break
        if end is not None:
            fm = lines[1:end]
            body = '\n'.join(lines[end + 1:])
            for line in fm:
                stripped = line.strip()
                # match 'type: value' (allow leading whitespace / nesting)
                if stripped.startswith('type:'):
                    val = stripped[len('type:'):].strip().strip('"').strip("'")
                    ftype = val
                    break

    tokens = set(TOKEN_RE.findall(body.lower()))
    return ftype, tokens


def edges(vault: str) -> list:
    """Return list of (idea_title, [target_title, ...]).
    For each note of type 'idea', compare its body token set against every
    other note's body token set. Emit edges to notes that share >= 2 content
    tokens (alphanumeric tokens length >=4, lowercased). Exclude self.
    Titles = exact basenames WITHOUT '.md'. Matching case-insensitive.
    NEVER modify files.
    """
    notes = []  # list of (title, type, token_set)
    for root, dirs, files in os.walk(vault):
        # Skip hidden directories (e.g. .git, .obsidian).
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        for name in files:
            if not name.endswith('.md'):
                continue
            path = os.path.join(root, name)
            try:
                with open(path, 'r', encoding='utf-8', errors='replace') as fh:
                    text = fh.read()
            except OSError:
                continue
            ftype, tokens = _parse_note(text)
            title = name[:-len('.md')]
            notes.append((title, ftype, tokens))

    result = []
    for title, ftype, tokens in notes:
        if ftype is None or ftype.lower() != 'idea':
            continue
        if not tokens:
            continue
        scored = []
        for other_title, other_type, other_tokens in notes:
            if other_title == title:
                continue
            overlap = len(tokens & other_tokens)
            if overlap >= 2:
                scored.append((overlap, other_title))
        # Most-similar first (largest overlap). Ties broken by title for stability.
        scored.sort(key=lambda x: (-x[0], x[1]))
        targets = [t for _, t in scored[:5]]
        if targets:
            result.append((title, targets))

    return result
