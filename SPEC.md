# Graph Memory — Design Spec (Phase A, by Hermes)

Goal: make Hermes inject a GRAPH-derived ego-subgraph from the Obsidian
vault instead of the flat memory blob. Source vault:
`$OBSIDIAN_VAULT` (your Obsidian vault path).

## 1. Node schema (frontmatter, every note)

```
---
type: repo|project|idea|tech|person|prompt|journal|index|inbox
status: active|archived
since: YYYY-MM-DD
related: [[Note A]], [[Note B]]
---
```

- `type` — namespace for traversal + injection weighting.
- `status: archived` = retracted. NEVER append a contradicting note; flip
  status instead. This is the graph-memory "evolve" rule.
- `related` — explicit typed-ish edges (human-maintained hubs).
- Wikilinks in body (`[[X]]`) are implicit edges (untyped).

## 2. Edge model

- Implicit edges: every `[[target]]` wikilink in a note's body.
- Explicit edges: `related:` frontmatter list.
- Edge types are a CONVENTION in link text, e.g. `[[uses X]]`,
  `[[verified_by X]]`, `[[contradicted_by X]]` — optional, not enforced v1.
- NO real edge labels in v1 (Obsidian can't store them natively); type is
  inferred from source-note `type` + link context.

## 3. Ego-subgraph retrieval (the core)

Input: the ACTIVE task context (e.g. current project note name, or a
keyword set from the user's message).
Output: a compact markdown context block for Hermes injection.

Algorithm:
1. Identify seed node(s):
   - If the task names a project/idea/repo note → that note is the seed.
   - Else: score all notes by keyword overlap with the user message
     (title + frontmatter + first 200 chars of body); top-k = seeds.
2. Expand ego-network: BFS depth=1 (seed + direct neighbors via
   wikilinks + `related`). Optionally depth=2 capped at N nodes.
3. Filter: drop `status: archived` UNLESS the seed itself is archived
   (then keep it but flag). Drop notes with no body.
4. Rank within subgraph for injection budget (max ~4000 tokens):
   - seed = weight 1.0
   - direct neighbor with typed `related` = 0.7
   - direct neighbor via wikilink = 0.5
   - depth-2 = 0.3
   - boost if `type` matches task type
5. Emit: for each selected note, `<title>\n<type/status>\n<body truncated to 400 chars>\n---\n`.
   Prepend a header line: `<!-- graph-mem: seeds=X neighbors=Y -->`.

## 4. CLI contract (what OpenCode must build)

`graphmem.py` (Python 3.11, stdlib only — no pip deps):
```
python graphmem.py --vault <path> --seed <note-name|keyword> [--depth 1] [--max-tokens 4000] [--json]
```
- `--seed` accepts either an exact note title (resolves file) or a free
  text query (keyword scoring).
- Outputs the injection block to stdout.
- `--json` outputs `{seeds, nodes:[{title,type,status,score,body}], edges}`.
- Must NOT modify the vault. Read-only.
- Resolve wikilinks case-insensitively (a vault may have `Project Alpha` vs
  `project alpha`); match on normalized basename.

`migrate_frontmatter.py` (separate script):
- Walks vault, adds `type`/`status`/`since`/`related` to notes missing
  them, inferring `type` from folder (02 Projects→project, 03 Repos→repo,
  04 Technologies→tech, 05 Journal→journal, 02 Projects/ideas→idea).
- Dry-run by default (`--apply` to write). NEVER deletes notes.
- Idempotent.

## 5. Verification (Hermes, independent of worker)
- `python graphmem.py --vault <vault> --seed "Project Alpha" --depth 1`
  returns a block containing Project Alpha + its neighbors, no archived noise.
- `--seed "machine learning"` (keyword mode) returns adjacent tech/research
  nodes, proving keyword routing.
- `migrate_frontmatter.py` (dry) reports counts per type, writes nothing.
- Zero pip dependencies (run on vanilla python3).
- Scripts commit nothing; Hermes audits the diff.

## 6. Out of scope v1
- Dataview plugin queries (optional later).
- Real edge-type storage.
- Auto-updating repo READMEs (re-run generator manually).
