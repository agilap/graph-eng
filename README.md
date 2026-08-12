# graph-eng

Turn an Obsidian vault into a **queryable knowledge graph** and use it as
agent memory via **ego-subgraph retrieval** — instead of dumping the whole
vault into context.

Stdlib-only Python (no pip installs), read-only by default, 20/20 unittest
green. Works on any Obsidian vault — bring your own notes.

## What it does

```
vault (notes = nodes, typed via frontmatter)
   │  read-only
   ▼
edge_repo_tech / edge_project_repo / edge_idea_refs  →  link_edges.py  →  edges.json  (AGENT STORE)
   │                                                                              │
   └────────────────── graphmem.py --index edges.json ───────────────────────────┘
                              │
                              ▼
                   ego-subgraph block  →  injected as context
```

- **`graphmem.py`** — read-only retriever. BFS from a seed (exact note title
  *or* a keyword phrase) over the **undirected** graph, drops archived
  neighbors, ranks by hop + type, emits a compact block. Hub notes (many
  notes point to them) surface their whole neighborhood.
- **`link_edges.py`** — runs the three edge detectors, writes `edges.json`
  (the *agent store*). **Never writes into the vault** — the personal vault
  stays clean (Kepano's rule: keep the personal vault high-signal, push
  agent-derived data to a separate store).
- **`gen_base.py`** — regenerates `Graph Dashboard.base` (an Obsidian Bases
  view) from `edges.json`, so the visual dashboard tracks the computed graph.
- **`migrate_frontmatter.py`** — adds `type/status/since/related` to notes
  that lack them (idempotent, never deletes).
- **Edge detectors** (`edge_*.py`) — heuristic, stdlib-only, disjoint modules:
  - `edge_repo_tech`: repo body mentions a tech title (word-boundary match)
  - `edge_project_repo`: project ↔ repo by exact title
  - `edge_idea_refs`: idea ↔ co-occurring notes (capped at 5)

## Quick start

```bash
VAULT="${OBSIDIAN_VAULT_PATH:-$HOME/your-vault}"
EDGES="$HOME/graph-eng/edges.json"

# 0. try the bundled sample vault first (no personal notes needed)
python3 graphmem.py --vault examples/sample-vault --seed "Research Notes" --depth 2

# 1. type any untyped notes (dry-run first; --apply to write)
python3 migrate_frontmatter.py --vault "$VAULT"        # add --apply to write

# 2. detect edges -> agent store (vault untouched)
python3 link_edges.py --vault "$VAULT" --out "$EDGES" --apply

# 3. retrieve a neighborhood
python3 graphmem.py --vault "$VAULT" --index "$EDGES" --seed "Project Alpha" --depth 2
python3 graphmem.py --vault "$VAULT" --index "$EDGES" --seed "machine learning" --json
```

The retrieval output is what you inject as agent context — the ego-network,
not the flat vault.

## Hermes integration

Two skills in `~/.hermes/skills/software-development/`:

- **`graph-memory-injection`** — when a task touches a vault entity, runs
  `graphmem.py` and injects the subgraph. Triggered by topic, not every turn
  (avoids noise on unrelated work).
- **`obsidian-graph-memory-engineering`** — the how-to / lessons-learned.

Plus `vault-daily-briefing` (`/today` pattern) and `vault-web-capture`
(Defuddle clean clipping) — see the same skills dir.

## Local config (not committed)

`opencode.json` is gitignored because it hardcodes local paths. A
`opencode.example.json` is shipped as a template — copy it to `opencode.json`
and fill in your own directories.

## Design notes / honest limits

- **Edges are heuristic** (substring + co-occurrence). Precision > recall by
  design — some legit weak links are dropped to avoid noise. Hand-curate
  high-value clusters when wrong.
- **1-node retrieval = coverage gap** (an island note with no edges), not a
  bug.
- **Kepano-clean**: `link_edges` writes `edges.json` + the `.base` view only;
  it never writes `related:` into vault notes. Regression test enforces this.
- The vault itself is never uploaded; everything runs locally.

## Tests

```bash
python3 -W error::ResourceWarning test_graphmem.py
```

Covers the retriever (undirected traversal, archived filtering, keyword
routing, read-only), the migration (dry-run/idempotent), and the edge store
(vault stays clean, retrieval via `--index`).

## Layout

```
graphmem.py            ego-subgraph retriever (read-only)
link_edges.py          detect edges -> edges.json (vault untouched)
gen_base.py            regenerate Graph Dashboard.base from edges.json
migrate_frontmatter.py typed frontmatter migration (idempotent)
edge_repo_tech.py      repo -> tech
edge_project_repo.py   project <-> repo (exact title)
edge_idea_refs.py      idea <-> co-occurring notes (capped)
test_graphmem.py       20 tests
SPEC.md / PLAN_EDGES.md / HANDOFF.md   design + build notes
edges.json            GENERATED — gitignored (names private vault nodes)
```
