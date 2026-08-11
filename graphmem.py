#!/usr/bin/env python3
"""graphmem.py — read-only ego-subgraph retriever for an Obsidian vault.

Reads notes (nodes), wikilinks + `related` frontmatter (edges), and emits a
compact context block for the ego-network around a seed. Never writes.

Usage:
  python graphmem.py --vault PATH --seed "note title|keyword" [--depth 1]
                     [--max-tokens 4000] [--json]
"""
import argparse, json, os, re, sys

WIKILINK = re.compile(r"\[\[([^\]|#]+)")          # [[Target]] / [[Target|alias]] / [[Target#hd]]
FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def norm(name):
    """Normalize a note title/basename for case-insensitive matching."""
    return re.sub(r"\s+", " ", name).strip().lower()


def parse_frontmatter(text):
    """Return (fm_dict, body). Minimal YAML: scalars + inline [[..]] lists."""
    m = FM_RE.match(text)
    if not m:
        return {}, text
    fm, body = {}, text[m.end():]
    for line in m.group(1).splitlines():
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        k, _, v = line.partition(":")
        fm[k.strip()] = v.strip()
    return fm, body


def load_edge_index(path):
    """Load {title: [targets]} from edges.json (agent store). Returns dict."""
    if not path or not os.path.isfile(path):
        return {}
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    edges = data.get("edges", data) if isinstance(data, dict) else {}
    return {str(k): [str(t) for t in v] for k, v in edges.items()}


def load_vault(vault, edge_index=None):
    """Return {norm_title: node}. node = title, path, type, status, body, links.

    If edge_index is given (edges.json from link_edges.py), those edges are
    merged into each node's links UNSIGNED (treated as bidirectional), so the
    vault stays clean while retrieval still uses the agent-derived graph.
    """
    ext = {}
    if edge_index:
        for s, tg in edge_index.items():
            ext[norm(s)] = [norm(t) for t in tg]
    nodes = {}
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if not d.startswith(".")]   # skip .obsidian etc.
        for fn in files:
            if not fn.endswith(".md"):
                continue
            path = os.path.join(root, fn)
            title = fn[:-3]
            try:
                text = open(path, encoding="utf-8").read()
            except (OSError, UnicodeDecodeError):
                continue
            fm, body = parse_frontmatter(text)
            links = {norm(t) for t in WIKILINK.findall(text)}
            # also ingest explicit edges from `related: [[A]], [[B]]`
            rel_raw = fm.get("related", "")
            if rel_raw and rel_raw != "[]":
                links |= {norm(t) for t in re.findall(r"\[\[([^\]|#]+)", rel_raw)}
            links.discard(norm(title))
            # merge agent-store edges (undirected): external source->targets
            if norm(title) in ext:
                links |= set(ext[norm(title)])
            # also register this node as a target of external edges
            for s, tg in ext.items():
                if norm(title) in tg:
                    links.add(s)
            nodes[norm(title)] = {
                "title": title, "path": path,
                "type": fm.get("type", ""), "status": fm.get("status", ""),
                "body": body.strip(), "links": links,
            }
    return nodes


def resolve_seed(nodes, seed):
    """Exact title match (case-insensitive) → [key]; else keyword score → top-3 keys."""
    if norm(seed) in nodes:
        return [norm(seed)], "title"
    terms = [t for t in re.split(r"\W+", seed.lower()) if len(t) > 2]
    scored = []
    for key, n in nodes.items():
        hay = (n["title"] + " " + n["type"] + " " + n["body"][:200]).lower()
        score = sum(hay.count(t) for t in terms)
        if score:
            scored.append((score, key))
    scored.sort(reverse=True)
    return [k for _, k in scored[:3]], "keyword"


def ego_subgraph(nodes, seeds, depth):
    """BFS over UNDIRECTED graph from seeds. Returns {key: hop_distance}.

    Traverses both outbound links and inbound reverse-edges, so a seed that
    is a hub (many notes point to it) surfaces those neighbors too.
    """
    # reverse adjacency: who points at each node
    inbound = {k: set() for k in nodes}
    for k, n in nodes.items():
        for nb in n["links"]:
            if nb in nodes:
                inbound[nb].add(k)
    dist = {s: 0 for s in seeds if s in nodes}
    frontier = list(dist)
    for hop in range(1, depth + 1):
        nxt = []
        for key in frontier:
            neighbors = set(nodes[key]["links"]) | inbound[key]
            for nb in neighbors:
                if nb in nodes and nb not in dist:
                    dist[nb] = hop
                    nxt.append(nb)
        frontier = nxt
    return dist


def weight(node, hop, seed_type):
    w = {0: 1.0}.get(hop, 0.5 if hop == 1 else 0.3)
    if seed_type and node["type"] == seed_type:
        w += 0.15
    return w


def build(vault, seed, depth, max_tokens, as_json, index_path=None):
    nodes = load_vault(vault, load_edge_index(index_path) if index_path else None)
    if not nodes:
        return json.dumps({"error": "no notes"}) if as_json else "<!-- graph-mem: empty vault -->"
    seeds, mode = resolve_seed(nodes, seed)
    if not seeds:
        msg = f"<!-- graph-mem: no match for seed '{seed}' -->"
        return json.dumps({"seeds": [], "nodes": []}) if as_json else msg

    seed_set = set(seeds)
    seed_type = nodes[seeds[0]]["type"]
    dist = ego_subgraph(nodes, seeds, depth)

    # filter: drop archived unless the seed itself is archived; drop empty bodies
    seed_archived = any(nodes[s]["status"] == "archived" for s in seeds)
    selected = []
    for key, hop in dist.items():
        n = nodes[key]
        if not n["body"]:
            continue
        if n["status"] == "archived" and key not in seed_set and not seed_archived:
            continue
        selected.append((weight(n, hop, seed_type), hop, key))
    selected.sort(reverse=True)

    char_budget = max_tokens * 4     # ~4 chars/token
    out, used = [], 0
    picked = 0
    for w, hop, key in selected:
        n = nodes[key]
        snippet = n["body"][:400].strip()
        flag = " [ARCHIVED]" if n["status"] == "archived" else ""
        block = (f"## {n['title']}  ({n['type'] or 'note'}{flag})\n{snippet}\n---\n")
        if used + len(block) > char_budget and picked > 0:
            break
        out.append(block)
        used += len(block)
        picked += 1

    header = f"<!-- graph-mem: seed='{seed}' mode={mode} seeds={len(seeds)} nodes={picked} depth={depth} -->"
    if as_json:
        return json.dumps({
            "seed": seed, "mode": mode,
            "seeds": [nodes[s]["title"] for s in seeds],
            "nodes": [{"title": nodes[k]["title"], "type": nodes[k]["type"],
                       "status": nodes[k]["status"], "hop": h, "score": round(w, 3)}
                      for w, h, k in selected[:picked]],
        }, indent=2)
    return header + "\n" + "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Ego-subgraph retriever for an Obsidian vault (read-only).")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--seed", required=True, help="exact note title or free-text keyword")
    ap.add_argument("--depth", type=int, default=1)
    ap.add_argument("--max-tokens", type=int, default=4000)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--index", default=None, help="edges.json from link_edges.py (agent store)")
    a = ap.parse_args()
    if not os.path.isdir(a.vault):
        sys.exit(f"vault not found: {a.vault}")
    print(build(a.vault, a.seed, a.depth, a.max_tokens, a.json, a.index))


if __name__ == "__main__":
    main()
