#!/usr/bin/env python3
"""Tests for graphmem.py + migrate_frontmatter.py. Stdlib unittest, no deps.

Run:  python3 test_graphmem.py
"""
import json, os, re, subprocess, sys, tempfile, shutil, hashlib, unittest

REPO = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def _hash(path):
    h = hashlib.sha256()
    for root, _, fs in os.walk(path):
        for f in sorted(fs):
            p = os.path.join(root, f)
            h.update(p.encode())
            with open(p, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.v = tempfile.mkdtemp(prefix="hermes-verify-graphmem-")
        self._note("02 Projects/mulat.md", "type: project\nstatus: active",
                   "Mulat sim. See [[landfall]] and [[GraphRAG]].")
        self._note("03 Repos/landfall.md", "type: repo\nstatus: active",
                   "Typhoon damage simulation for the Philippines. [[mulat]]")
        self._note("04 Technologies/GraphRAG.md", "type: tech\nstatus: active",
                   "Graph retrieval augmented generation.")
        self._note("99 Old/oldproj.md", "type: project\nstatus: archived",
                   "Dead project linked from [[mulat]].")
        self._note("04 Technologies/Empty.md", "type: tech\nstatus: active", "")

    def tearDown(self):
        shutil.rmtree(self.v, ignore_errors=True)

    def _note(self, rel, fm, body):
        p = os.path.join(self.v, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write(f"---\n{fm}\n---\n{body}\n")

    def _graphmem(self, *args):
        r = subprocess.run([PY, f"{REPO}/graphmem.py", "--vault", self.v, *args],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def _migrate(self, *args):
        return subprocess.run([PY, f"{REPO}/migrate_frontmatter.py", "--vault", self.v, *args],
                              capture_output=True, text=True)


class TestGraphmem(Base):
    def titles(self, *args):
        return {n["title"] for n in json.loads(self._graphmem(*args, "--json"))["nodes"]}

    def test_title_seed_resolves(self):
        self.assertIn("mulat", self.titles("--seed", "mulat", "--depth", "1"))

    def test_depth1_pulls_neighbors(self):
        t = self.titles("--seed", "mulat", "--depth", "1")
        self.assertLessEqual({"landfall", "GraphRAG"}, t)

    def test_archived_neighbor_filtered(self):
        self.assertNotIn("oldproj", self.titles("--seed", "mulat", "--depth", "1"))

    def test_empty_body_filtered(self):
        self.assertNotIn("Empty", self.titles("--seed", "GraphRAG", "--depth", "1"))

    def test_keyword_mode_routes(self):
        data = json.loads(self._graphmem("--seed", "typhoon damage", "--json"))
        self.assertEqual(data["mode"], "keyword")
        self.assertIn("landfall", {n["title"] for n in data["nodes"]})

    def test_archived_seed_kept(self):
        self.assertIn("oldproj", self.titles("--seed", "oldproj"))

    def test_no_match_clean(self):
        self.assertEqual(json.loads(self._graphmem("--seed", "zzzznomatch", "--json"))["nodes"], [])

    def test_undirected_traversal_inbound(self):
        # A links to B; querying B (a hub) must surface A even though B has no outbound edge
        self._note("03 Repos/B.md", "type: repo\nstatus: active", "Hub note.")
        self._note("02 Projects/A.md", "type: project\nstatus: active", "Links to [[B]].")
        titles = self.titles("--seed", "B", "--depth", "1")
        self.assertIn("A", titles)
        self.assertIn("B", titles)

    def test_read_only(self):
        before = _hash(self.v)
        for s in ("mulat", "typhoon damage", "oldproj", "zzz"):
            self._graphmem("--seed", s, "--json")
        self.assertEqual(_hash(self.v), before)


class TestMigrate(Base):
    def test_dry_run_no_write(self):
        before = _hash(self.v)
        r = self._migrate()
        self.assertIn("per-type counts", r.stdout)
        self.assertEqual(_hash(self.v), before)

    def test_apply_changes_then_idempotent(self):
        before = _hash(self.v)
        self._migrate("--apply")
        after = _hash(self.v)
        self.assertNotEqual(after, before)
        self._migrate("--apply")                 # 2nd run
        self.assertEqual(_hash(self.v), after)   # idempotent

    def test_apply_adds_fields(self):
        self._migrate("--apply")
        with open(os.path.join(self.v, "02 Projects/mulat.md")) as fh:
            txt = fh.read()
        self.assertIn("since:", txt)
        self.assertIn("related:", txt)


class TestEdges(Base):
    def _edges(self, mod):
        import importlib
        sys.path.insert(0, REPO)
        m = importlib.import_module(mod)
        out = m.edges(self.v)
        return {s: set(tg) for s, tg in out}

    def test_repo_tech_word_boundary_no_short_noise(self):
        # 'plumb' must not match inside 'plumber'
        self._note("04 Technologies/plumb.md", "type: tech", "Plumbing tech.")
        self._note("04 Technologies/x.md", "type: tech", "X tech.")
        self._note("03 Repos/repoA.md", "type: repo",
                   "Body mentions plumber and a context sentence with no such word.")
        e = self._edges("edge_repo_tech")
        self.assertNotIn("repoA", e)  # no false positive from 'plumber'

    def test_repo_tech_real_match(self):
        self._note("04 Technologies/GraphRAG.md", "type: tech", "GraphRAG.")
        self._note("03 Repos/landfall.md", "type: repo", "Uses GraphRAG here.")
        e = self._edges("edge_repo_tech")
        self.assertEqual(e.get("landfall"), {"GraphRAG"})

    def test_project_repo_exact_title_only(self):
        # body-substring must NOT create edges (was the 43-repo noise source)
        self._note("02 Projects/mulat.md", "type: project",
                   "References landfall and gabay and liltown in body text.")
        self._note("03 Repos/landfall.md", "type: repo", "x")
        self._note("03 Repos/mulat.md", "type: repo", "x")
        e = self._edges("edge_project_repo")
        # mulat<->mulat exact match yes; mulat->landfall (body) NO
        self.assertIn("mulat", e)
        self.assertIn("mulat", e["mulat"])
        self.assertNotIn("landfall", e.get("mulat", set()))

    def test_idea_refs_capped(self):
        # idea co-occurrence is capped at 5 targets.
        # Give each tech note >=2 tokens from the idea so overlap >= 2.
        self._note("02 Projects/ideas/My Idea.md", "type: idea",
                   "alpha beta gamma delta epsilon zeta eta theta")
        for w in ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"]:
            self._note(f"04 Technologies/{w}.md", "type: tech", f"{w} beta gamma")
        e = self._edges("edge_idea_refs")
        self.assertIn("My Idea", e)
        self.assertLessEqual(len(e["My Idea"]), 5)


class TestEdgesStore(Base):
    """Kepano-clean: edges go to edges.json, vault stays untouched."""

    def _link(self, apply=True):
        out = os.path.join(tempfile.gettempdir(), "hermes-edges-test.json")
        cmd = [PY, f"{REPO}/link_edges.py", "--vault", self.v,
               "--out", out] + (["--apply"] if apply else [])
        r = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def setUp(self):
        super().setUp()
        # repo whose body names a tech -> edge_repo_tech produces a clean store edge
        self._note("03 Repos/landfall.md", "type: repo\nstatus: active",
                   "Typhoon damage simulation. Uses GraphRAG for retrieval.")

    def test_link_edges_writes_store_not_vault(self):
        before = _hash(self.v)
        out = self._link(apply=True)
        # NOTE: link_edges also writes Graph Dashboard.base (a view) into the
        # vault, so the vault hash MAY change. The real Kepano-clean guarantee
        # is: NO NOTE gets a non-empty related: written into it.
        bad = []
        for root, _, files in os.walk(self.v):
            for f in files:
                if not f.endswith(".md"):
                    continue
                txt = open(os.path.join(root, f), encoding="utf-8").read()
                if re.search(r"^related\s*:\s*\[\[", txt, re.MULTILINE):
                    bad.append(f)
        self.assertEqual(bad, [], f"notes with non-empty related written: {bad}")
        self.assertTrue(os.path.isfile(out))
        data = json.load(open(out))
        self.assertIn("edges", data)
        # landfall->GraphRAG edge should be present (repo_tech, collision-free)
        self.assertIn("landfall", data["edges"])
        self.assertIn("GraphRAG", data["edges"]["landfall"])

    def test_graphmem_uses_index_store(self):
        out = self._link(apply=True)
        # retrieves via edges.json even with empty vault related:
        cmd = [PY, f"{REPO}/graphmem.py", "--vault", self.v,
               "--seed", "landfall", "--depth", "2", "--index", out, "--json"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        titles = [n["title"] for n in d["nodes"]]
        self.assertIn("GraphRAG", titles)   # edge comes from store, not vault
        self.assertGreater(len(titles), 1)

    def test_no_vault_related_after_link(self):
        # Kepano-clean regression: link_edges --apply must never write related:
        # into the vault, only edges.json + the .base view.
        self._link(apply=True)
        bad = []
        for root, _, files in os.walk(self.v):
            for f in files:
                if not f.endswith(".md"):
                    continue
                p = os.path.join(root, f)
                with open(p, encoding="utf-8") as fh:
                    txt = fh.read()
                if re.search(r"^related\s*:\s*\[\[", txt, re.MULTILINE):
                    bad.append(f)
        self.assertEqual(bad, [], f"vault notes with non-empty related: {bad}")


class TestGenBase(unittest.TestCase):
    def test_gen_base_writes_valid_base(self):
        import gen_base, tempfile, json, yaml
        v = tempfile.mkdtemp(prefix="hermes-genbase-")
        open(os.path.join(v, "mulat.md"), "w").write("---\ntype: repo\n---\n")
        edges = os.path.join(tempfile.gettempdir(), "hermes-genbase-edges.json")
        json.dump({"edges": {"mulat": ["landfall"], "landfall": ["mulat"]}}, open(edges, "w"))
        out = os.path.join(v, "Graph Dashboard.base")
        n = gen_base.generate(v, edges, out)
        self.assertGreater(n, 0)
        data = yaml.safe_load(open(out))
        self.assertIn("Top graph hubs", [vw["name"] for vw in data["views"]])
        self.assertIn("mulat", data["formulas"]["degree"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
