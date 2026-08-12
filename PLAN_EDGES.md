# Edge Generator — Build Plan (multi-agent, Phase #2)

Goal: auto-populate `related:` frontmatter so the vault becomes a real graph
(multi-hop ego-subgraphs). Three independent edge-types, each its own module
with a fixed contract, then one assembler CLI.

## Contract every module MUST honor
- Stdlib only (no pip imports).
- Function signature: `def edges(vault) -> list[tuple[str, list[str]]]`
  - `vault` = path to vault root.
  - Returns list of (source_title, [target_title, ...]); titles are exact
    note basenames WITHOUT `.md`.
  - Matching is CASE-INSENSITIVE on normalized names (lowercase, collapse
    whitespace).
  - NEVER modifies files. Read-only.
- A note's "type" is read from its YAML frontmatter (`type: repo`, etc.).
  Minimal frontmatter parse: first `---...---` block, `key: value` lines.

## Waves (parallel — disjoint file ownership)

### Wave 1 (parallel agents)
- `edge_repo_tech.py`  — repo note body mentions a tech note's title
  (substring match, case-insensitive). source=repo, targets=tech.
- `edge_project_repo.py` — project note name matches repo note name
  (exact normalized match OR project body links/mentions repo). BIDIRECTIONAL
  (project->repo AND repo->project).
- `edge_idea_refs.py` — idea note (type: idea) shares >=2 content tokens with
  a project/tech/repo note. source=idea, targets=those notes.

### Wave 2 (assembler, by Hermes — not a worker)
- `link_edges.py` — imports the 3 `edges()` fns, collects all (source,targets),
  then for each source note: if its `related:` is empty/missing, set
  `related: [[T1], [T2], ...]`. Dry-run by default, `--apply` to write.
  Idempotent: never overwrites an existing non-empty `related`.
  CLI: `--vault PATH [--apply] [--json report]`.

## Verification (Hermes, independent of worker self-reports)
- Each module: import + call on a synthetic fixture (in test file).
- `link_edges.py --apply` on fixture: related filled; 2nd run no-op.
- Real vault: `graphmem.py --seed "Project Alpha" --depth 2` returns >1 node after linking.
- Zero pip deps; tests in test_graphmem.py extended.
