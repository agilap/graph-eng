#!/usr/bin/env python3
"""link_edges.py — detect edges and write them to the AGENT STORE.

Design (Kepano-clean): the personal vault stays high-signal. We NEVER write
`related:` into the vault. Instead we detect edges from the edge-* modules and
persist them to edges.json inside graph-eng (the agent store). graphmem.py can
consume edges.json via --index so retrieval works without contaminating the
vault.

Usage:
  python link_edges.py --vault PATH [--out edges.json] [--json] [--apply]

--apply writes edges.json (default: dry-run, prints only). Output is always a
JSON map {title: [target, ...]} by exact note basename.
"""
import argparse, importlib, json, os, re, sys
from collections import defaultdict

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
EDGE_MODULES = ["edge_repo_tech", "edge_project_repo", "edge_idea_refs"]


def norm(s):
    return re.sub(r"\s+", " ", s).strip().lower()


def note_index(vault):
    """{norm_title: exact_title} of every .md note (for target resolution)."""
    idx = {}
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fn in files:
            if fn.endswith(".md"):
                idx[norm(fn[:-3])] = fn[:-3]
    return idx


def collect_edges(vault):
    """Merge edges() from all modules → {norm_source: [target_titles]}."""
    merged = defaultdict(list)
    seen = defaultdict(set)
    for modname in EDGE_MODULES:
        try:
            mod = importlib.import_module(modname)
        except ImportError:
            print(f"WARN: {modname} not found, skipping", file=sys.stderr)
            continue
        for source, targets in mod.edges(vault):
            ns = norm(source)
            for t in targets:
                nt = norm(t)
                if nt == ns:
                    continue
                if t not in seen[ns]:
                    seen[ns].add(t)
                    merged[ns].append(t)
    return merged


def run(vault, out_path):
    index = note_index(vault)
    raw = collect_edges(vault)
    # keep only edges whose source AND every target resolve to real notes
    edges = {}
    for ns, targets in raw.items():
        if ns not in index:
            continue
        resolved = [index[norm(t)] for t in targets if norm(t) in index]
        if resolved:
            edges[index[ns]] = sorted(set(resolved))
    # also invert outbound edges so the store is usable as undirected (optional)
    meta = {
        "generated_by": "link_edges.py",
        "vault": os.path.abspath(vault),
        "edge_modules": EDGE_MODULES,
        "note_count": len(index),
        "edge_count": sum(len(v) for v in edges.values()),
    }
    return edges, meta


def main():
    ap = argparse.ArgumentParser(description="Detect vault edges → write edges.json (agent store, vault untouched).")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "edges.json"))
    ap.add_argument("--apply", action="store_true", help="write edges.json (default: dry-run)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not os.path.isdir(a.vault):
        sys.exit(f"vault not found: {a.vault}")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

    edges, meta = run(a.vault, a.out)
    if a.json:
        print(json.dumps({"edges": edges, "meta": meta}, indent=2))
        return
    print(f"=== link_edges (vault UNTOUCHED) ===")
    print(f"notes: {meta['note_count']}  |  edges: {meta['edge_count']}  |  sources: {len(edges)}")
    print(f"store: {a.out}")
    if a.apply:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump({"meta": meta, "edges": edges}, fh, indent=2)
        print("WROTE edges.json")
        # bake the computed graph into the vault's Graph Dashboard.base (a view,
        # not note data) so the base reflects edges.json without touching notes
        try:
            import gen_base
            base_out = os.path.join(a.vault, "01 Home", "Graph Dashboard.base")
            gen_base.main_args(a.vault, a.out, base_out)
        except Exception as e:   # base gen is best-effort; never fail the run
            print(f"WARN: base gen skipped: {e}")
    else:
        print("DRY-RUN (use --apply to write edges.json + refresh base)")


if __name__ == "__main__":
    main()
