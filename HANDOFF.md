# OpenCode Handoff — Phase B (worker builds from SPEC.md)

Dispatch command (Hermes runs this):
```
opencode run --model openrouter/deepseek/deepseek-v4-flash-free \
  --dir /home/alex/graph-eng \
  "Build the two scripts described in SPEC.md. Read SPEC.md first for the full contract."
```

## Prompt text to give the worker (PROSE ONLY — never paste shell commands)

Read the file SPEC.md in this repository. It defines two Python scripts you
must create. Both must use only the Python standard library — no external
packages, no pip installs.

First script: graphmem.py. It is a read-only command-line tool that reads an
Obsidian vault and prints a compact context block built from a graph
ego-subgraph. Implement the retrieval algorithm exactly as described in
section 3 of SPEC.md. The command-line interface must accept a vault path, a
seed which is either an exact note title or a free-text keyword query, an
optional depth, an optional maximum token budget, and a json flag. Wikilink
resolution must be case-insensitive and based on normalized filenames. The
tool must never write to or modify the vault.

Second script: migrate_frontmatter.py. It walks the vault and adds missing
frontmatter fields to notes, inferring the note type from its folder
location according to the rules in section 4 of SPEC.md. It must be
dry-run by default and only write when given an apply flag. It must never
delete notes and must be safe to run repeatedly.

After writing both scripts, verify them by running graphmem.py against the
vault at /home/alex/Documents/Obsidian Vault with a seed of mulat and depth
one, and again with a keyword seed about typhoon damage simulation. Also run
the migrate script in dry-run mode and report the per-type counts. Report
what each command printed. Do not commit anything to git.

## Contract notes for the worker
- Scripts live at repo root: /home/alex/graph-eng/graphmem.py and
  /home/alex/graph-eng/migrate_frontmatter.py
- Stdlib only. If you think you need a dependency, stop and note it instead.
- Read-only except migrate with --apply.
- Idempotent frontmatter migration.

## What Hermes verifies afterward (independent)
- graphmem --seed mulat --depth 1 contains mulat and its neighbors, no
  archived noise.
- graphmem keyword mode returns landfall or gabay adjacent nodes.
- migrate dry-run reports counts, writes nothing.
- Zero pip dependencies.
