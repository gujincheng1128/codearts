"""COMPARE stage: pairwise difference matrix + coverage ranking + redundancy clustering.

v2.2.1: the pairwise loop is still O(n^2) in principle, but every per-skill
value (synonym-expanded token set, 2/3-gram sets) is computed once and reused,
so the expensive n-gram work is no longer repeated for each of the n*(n-1)/2
pairs. This is strictly result-equivalent to calling `utils.hybrid_similarity`
on every pair (asserted by a regression test) — no lossy pruning, so audit
pairs stay exact.
"""

from __future__ import annotations

from typing import Any, Dict, List, Set

from .config import Config
from .types import ComparePair, CompareReport, SkillSpec
from .utils import corpus_idf, dice, finite_float, jaccard, ngrams, sparse_similarity


def _verdict(overlap: float, redundant: float, distinct: float) -> str:
    if overlap >= redundant:
        return "redundant"
    if overlap <= distinct:
        return "distinct"
    return "complementary"


def _expand(tokens: Set[str], synonyms: Dict[str, Any]) -> Set[str]:
    """Bidirectional synonym expansion — identical to hybrid_similarity."""
    if not isinstance(synonyms, dict) or not synonyms:
        return set(tokens)
    reverse: Dict[str, List[str]] = {}
    for canonical, aliases in synonyms.items():
        for alias in aliases or []:
            reverse.setdefault(str(alias).lower(), []).append(str(canonical).lower())
    out = set(tokens)
    for token in list(tokens):
        for alias in synonyms.get(token, []) or []:
            out.add(str(alias).lower())
        for canonical in reverse.get(token, []) or []:
            out.add(canonical)
    return out


def _precompute(spec: SkillSpec, config: Config) -> Dict[str, Any]:
    """Cache all pair-independent work for one skill."""
    raw = set(spec.capabilities)
    enabled = bool(config.get("semantic.enabled", True))
    synonyms = config.get("semantic.synonyms", {}) or {}
    expanded = _expand(raw, synonyms) if enabled else set(raw)
    cache: Dict[str, Any] = {"raw": raw, "tokens": expanded, "ng2": None, "ng3": None}
    if expanded and enabled:
        joined = " ".join(sorted(expanded))
        cache["ng2"] = ngrams(joined, 2)
        cache["ng3"] = ngrams(joined, 3)
    return cache


def _pair_score(
    a: Dict[str, Any], b: Dict[str, Any], config: Config, idf: Dict[str, float] | None = None
) -> float:
    """hybrid_similarity equivalent using precomputed token/n-gram sets."""
    set_a, set_b = a["tokens"], b["tokens"]
    if not bool(config.get("semantic.enabled", True)):
        return jaccard(set_a, set_b)
    lexical = jaccard(set_a, set_b)
    if lexical >= 1.0:
        return 1.0
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    w_lex = finite_float(config.get("semantic.weight_lexical", 0.6), 0.6, minimum=0.0)
    w_ngram = finite_float(config.get("semantic.weight_ngram", 0.4), 0.4, minimum=0.0)
    w_sparse = finite_float(config.get("semantic.weight_sparse", 0.0), 0.0, minimum=0.0)
    total = w_lex + w_ngram + w_sparse
    if total <= 0:
        return lexical
    sparse_score = sparse_similarity(set_a, set_b, idf=idf, config=config) if w_sparse > 0 else 0.0
    if w_ngram <= 0:
        return round((w_lex * lexical + w_sparse * sparse_score) / total, 6)
    if a["ng2"] is None:
        a["ng2"] = ngrams(" ".join(sorted(set_a)), 2)
        a["ng3"] = ngrams(" ".join(sorted(set_a)), 3)
    if b["ng2"] is None:
        b["ng2"] = ngrams(" ".join(sorted(set_b)), 2)
        b["ng3"] = ngrams(" ".join(sorted(set_b)), 3)
    ng_score = 0.5 * dice(a["ng2"], b["ng2"]) + 0.5 * dice(a["ng3"], b["ng3"])
    return round((w_lex * lexical + w_ngram * ng_score + w_sparse * sparse_score) / total, 6)


def _pair_score_ref(
    a: set, b: set, config: Config, idf: Dict[str, float] | None = None
) -> float:
    """Reference scorer used by tests to assert precompute equivalence."""
    from .utils import hybrid_similarity

    return hybrid_similarity(a, b, config, idf=idf)


def pair_score_equivalent(
    spec_a: SkillSpec,
    spec_b: SkillSpec,
    config: Config,
    idf: Dict[str, float] | None = None,
) -> bool:
    """True when cached scoring equals the reference hybrid_similarity."""
    ca, cb = _precompute(spec_a, config), _precompute(spec_b, config)
    cached = _pair_score(dict(ca), dict(cb), config, idf)
    return abs(cached - _pair_score_ref(ca["tokens"], cb["tokens"], config, idf)) < 1e-12


def compare(specs: List[SkillSpec], config: Config) -> CompareReport:
    """Build pairwise differences, rank skills by capability coverage, cluster redundancy."""
    # v2.3.1: scoring/ranking/union-find are all keyed by `name`. Guard at this
    # boundary too (callers may build specs directly, bypassing load_paths) so
    # duplicate names cannot yield self-pairs or a collapsed ranking.
    deduped: List[SkillSpec] = []
    names: Set[str] = set()
    for spec in specs:
        if spec.name not in names:
            names.add(spec.name)
            deduped.append(spec)
    specs = deduped
    redundant = finite_float(config.get("overlap_redundant", 0.8), 0.8, minimum=0.0)
    distinct = finite_float(config.get("overlap_distinct", 0.15), 0.15, minimum=0.0)
    cache = [_precompute(s, config) for s in specs]
    # v2.4: corpus-wide IDF weights a rare shared capability above a shared
    # boilerplate one. Opt-in because it makes a pair's score depend on the
    # other skills loaded; the default stays a self-contained pairwise score.
    idf = None
    if bool(config.get("semantic.idf_corpus", False)):
        idf = corpus_idf([c["tokens"] for c in cache])
    sparse_enabled = finite_float(config.get("semantic.weight_sparse", 0.0), 0.0, minimum=0.0) > 0

    pairs: List[ComparePair] = []
    for i, a in enumerate(specs):
        ca, cb_cache = cache[i], None
        for j in range(i + 1, len(specs)):
            b = specs[j]
            cb_cache = cache[j]
            # lexical uses the ORIGINAL token sets (legacy field semantics);
            # overlap uses synonym-expanded sets like hybrid_similarity.
            lexical = jaccard(ca["raw"], cb_cache["raw"])
            overlap = _pair_score(ca, cb_cache, config, idf)
            sparse = (
                sparse_similarity(ca["tokens"], cb_cache["tokens"], idf=idf, config=config)
                if sparse_enabled
                else overlap
            )
            pairs.append(
                ComparePair(
                    a=a.name,
                    b=b.name,
                    overlap=overlap,
                    only_a=sorted(ca["raw"] - cb_cache["raw"])[:20],
                    only_b=sorted(cb_cache["raw"] - ca["raw"])[:20],
                    shared=sorted(ca["raw"] & cb_cache["raw"])[:20],
                    verdict=_verdict(overlap, redundant, distinct),
                    lexical=lexical,
                    semantic=overlap,
                    sparse=sparse,
                )
            )

    # coverage score = own capability count + bonus for unique contributions
    scores: dict = {}
    for spec in specs:
        own = len(spec.capabilities)
        unique_bonus = 0
        for pair in pairs:
            if pair.a == spec.name:
                unique_bonus += len(pair.only_a)
            elif pair.b == spec.name:
                unique_bonus += len(pair.only_b)
        scores[spec.name] = own + unique_bonus
    ranked = [name for name, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))]

    # redundancy groups: union-find over redundant pairs
    parent: dict = {s.name: s.name for s in specs}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for pair in pairs:
        if pair.verdict == "redundant":
            parent[find(pair.a)] = find(pair.b)
    groups: dict = {}
    for name in parent:
        groups.setdefault(find(name), []).append(name)
    redundancy_groups = [sorted(g) for g in groups.values() if len(g) > 1]

    return CompareReport(specs=specs, pairs=pairs, ranked=ranked, redundancy_groups=redundancy_groups)
