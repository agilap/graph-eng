#!/usr/bin/env python3
"""migrate_frontmatter.py — add missing frontmatter to vault notes.

Infers `type` from folder, adds `status`/`since`/`related` when absent.
Dry-run by default; --apply to write. Never deletes. Idempotent.

Usage:
  python migrate_frontmatter.py --vault PATH [--apply]
"""
import argparse, os, re, sys
from collections import Counter
from datetime import date

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

# folder-prefix → type (checked longest-first so nested wins)
FOLDER_TYPE = [
    ("02 Projects/ideas", "idea"),
    ("02 Projects", "project"),
    ("03 Repos", "repo"),
    ("04 Technologies", "tech"),
    ("05 Journal", "journal"),
    ("01 Home", "index"),
    ("00 Inbox", "inbox"),
]


def infer_type(rel):
    for prefix, typ in sorted(FOLDER_TYPE, key=lambda x: -len(x[0])):
        if rel.startswith(prefix + os.sep) or rel == prefix:
            return typ
    return "note"


def has_key(fm_text, key):
    return re.search(rf"^{re.escape(key)}\s*:", fm_text, re.MULTILINE) is not None


def migrate(vault, apply):
    counts, added = Counter(), Counter()
    changed = []
    today = date.today().isoformat()
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fn in files:
            if not fn.endswith(".md"):
                continue
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, vault)
            typ = infer_type(rel)
            counts[typ] += 1
            try:
                text = open(path, encoding="utf-8").read()
            except (OSError, UnicodeDecodeError):
                continue

            m = FM_RE.match(text)
            fm_text = m.group(1) if m else ""
            body = text[m.end():] if m else text

            newlines, did = [], False
            if not has_key(fm_text, "type"):
                newlines.append(f"type: {typ}"); added["type"] += 1; did = True
            if not has_key(fm_text, "status"):
                newlines.append("status: active"); added["status"] += 1; did = True
            if not has_key(fm_text, "since"):
                newlines.append(f"since: {today}"); added["since"] += 1; did = True
            if not has_key(fm_text, "related"):
                newlines.append("related: []"); added["related"] += 1; did = True

            if not did:
                continue
            changed.append(rel)
            if apply:
                merged = (fm_text + "\n" + "\n".join(newlines)).strip() if fm_text else "\n".join(newlines)
                open(path, "w", encoding="utf-8").write(f"---\n{merged}\n---\n{body}")

    return counts, added, changed


def main():
    ap = argparse.ArgumentParser(description="Add missing frontmatter to vault notes (dry-run default).")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--apply", action="store_true", help="write changes (default: dry-run)")
    a = ap.parse_args()
    if not os.path.isdir(a.vault):
        sys.exit(f"vault not found: {a.vault}")

    counts, added, changed = migrate(a.vault, a.apply)
    mode = "APPLIED" if a.apply else "DRY-RUN (no writes)"
    print(f"=== migrate_frontmatter {mode} ===")
    print(f"vault: {a.vault}")
    print(f"total notes: {sum(counts.values())}")
    print("\nper-type counts:")
    for t, c in counts.most_common():
        print(f"  {t:10} {c}")
    print(f"\nnotes needing frontmatter: {len(changed)}")
    print("fields to add:" if not a.apply else "fields added:")
    for k, c in added.most_common():
        print(f"  {k:10} {c}")


if __name__ == "__main__":
    main()
