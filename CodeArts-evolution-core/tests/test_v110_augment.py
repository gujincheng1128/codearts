"""v1.1.0 augmentation tests: COLD retrieval that actually retrieves, tool schemas,
capability probing, and the config keys that drive them.

Every case here exists because v1.0.1 shipped the opposite behaviour: `search_cold`
created an FTS table it never wrote to, so the MATCH branch matched nothing without
raising and the LIKE fallback below it never ran -- COLD recall was silently empty.
No pre-existing test called `promote` or `search_cold`, which is how it survived.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import __version__  # noqa: E402
from core.config import Config  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.llm import CapabilityReport, LLMClient  # noqa: E402
from core.memory import Memory  # noqa: E402
from core.retriever import VectorIndex, cosine, embed  # noqa: E402
from core.tools import ToolRegistry, schema_from_callable  # noqa: E402
from core.types import ConfigError, MemoryItem  # noqa: E402
from core.utils import (  # noqa: E402
    classify_error,
    filler_tokens,
    finite_float,
    png_data_url,
)


@pytest.fixture
def ws(tmp_path):
    path = tmp_path / "ws"
    path.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def cfg():
    return Config()


def promoted_memory(ws, cfg, rows):
    """Write COLD rows through the real promotion path (index included)."""
    mem = Memory(ws, cfg)
    for key, content in rows:
        assert mem.promote(MemoryItem(key=key, content=content, importance=9)) is True
    return mem


# ---------------- COLD retrieval regression ---------------- #
def test_promote_then_search_cold_is_not_empty(ws, cfg):
    """The bug: this returned [] on every machine that has SQLite FTS5."""
    mem = promoted_memory(
        ws,
        cfg,
        [
            ("k0", "把 C 盘的 Qoder 数据迁移到 G 盘并创建符号链接"),
            ("k1", "每周做一次全量备份，保留四个版本"),
        ],
    )
    hits = mem.search_cold("迁移 Qoder 数据")
    assert hits, "COLD recall must not be silently empty"
    assert hits[0][0] == "k0"
    assert all(score > 0 for _, _, score in hits)


def test_single_cjk_char_query_matches_token_bag(ws, cfg):
    """FTS5 unicode61 folds a Chinese run into ONE token; the index stores the
    pre-tokenized bag so a single character can still find the row."""
    mem = promoted_memory(ws, cfg, [("k3", "验收门控条件与四态完成判定")])
    assert any(key == "k3" for key, _, _ in mem.search_cold("门控"))


def test_stats_reports_index_coverage(ws, cfg):
    mem = promoted_memory(ws, cfg, [("a", "记忆层设计"), ("b", "检索融合权重")])
    stats = mem.stats()
    assert stats["cold"] == 2
    assert stats["cold_indexed"] == 2
    assert stats["vectors"] == 2


def test_stale_index_recovered_by_scan_then_reindex(ws, cfg):
    """An external write to cold.sqlite3 leaves the shadow table behind; the scan
    fallback must still find it, and reindex_cold must close the gap."""
    mem = promoted_memory(ws, cfg, [("old", "旧批次迁移记录")])
    with sqlite3.connect(str(ws / "memory" / "cold.sqlite3")) as conn:
        conn.execute(
            "INSERT INTO cold(key, content, importance, created_at) VALUES(?,?,?,?)",
            ("extra", "旧批次迁移补充说明", 9.0, "2026-01-01T00:00:00+00:00"),
        )
        conn.execute("DELETE FROM cold_fts WHERE key = 'extra'")
    hits = mem.search_cold("旧批次迁移补充")
    assert any(key == "extra" for key, _, _ in hits), "scan fallback must cover a stale index"
    counts = mem.reindex_cold()
    assert counts["cold"] == 2
    assert counts["fts"] == 2
    assert mem.stats()["cold_indexed"] == 2


def test_fts_query_is_injection_safe(ws, cfg):
    mem = promoted_memory(ws, cfg, [("k0", "普通记忆内容")])
    for evil in ['a" OR b) OR (key', 'NOT NOT x', '"k0"', "key OR content", ")))"]:
        assert isinstance(mem.search_cold(evil), list)  # never raises


def test_search_cold_empty_inputs_and_limit(ws, cfg):
    mem = promoted_memory(ws, cfg, [("k0", "内容")])
    assert mem.search_cold("") == []
    assert mem.search_cold("   ", limit=5) == []
    assert mem.search_cold("内容", limit=0) == []


def test_nonsense_query_returns_nothing(ws, cfg):
    """"No match" has to mean genuinely no match, on both retrieval paths."""
    mem = promoted_memory(
        ws,
        cfg,
        [
            ("k0", "把 C 盘的 Qoder 数据迁移到 G 盘并创建符号链接"),
            ("k1", "每周做一次全量备份，保留四个版本"),
            ("k2", "技能注册表：把子目录注册成技能"),
        ],
    )
    assert mem.search_cold("zzz不存在的词") == []
    assert mem.search_hybrid("zzz不存在的词") == []
    # A real query still lands, so this is a floor and not a broken index.
    assert mem.search_hybrid("Qoder 数据迁移", limit=2)[0][0] == "k0"


def test_vector_floor_is_configurable(ws):
    rows = [("k0", "把 C 盘的 Qoder 数据迁移到 G 盘并创建符号链接"), ("k1", "每周做一次全量备份")]
    strict = promoted_memory(ws, Config({"memory": {"min_vector_score": 1.0}}), rows)
    assert strict.search_hybrid("zzz不存在的词") == []
    loose = Memory(ws, Config({"memory": {"min_vector_score": 0.0}}))
    assert loose.search_hybrid("zzz不存在的词"), "floor 0 must restore the old always-returns-something behaviour"


@pytest.mark.parametrize("bad", [{"memory": {"min_vector_score": 1.5}}, {"memory": {"min_vector_score": -0.1}}])
def test_config_rejects_out_of_range_vector_floor(bad):
    with pytest.raises(ConfigError):
        Config(bad)


def test_search_hybrid_ranks_by_both_signals(ws, cfg):
    mem = promoted_memory(
        ws,
        cfg,
        [
            ("migrate", "把 Qoder 的缓存目录从 C 盘迁移到 G 盘并做符号链接"),
            ("backup", "数据备份策略：每周全量、每日增量"),
            ("unrelated", "视频剪辑项目的字幕轨道对齐"),
        ],
    )
    hits = mem.search_hybrid("把 C 盘 Qoder 数据迁移到 G 盘并做符号链接", limit=3)
    assert [key for key, _, _ in hits][0] == "migrate"
    assert all(0.0 <= score <= 1.0 for _, _, score in hits)
    assert len(hits) <= 3


def test_search_hybrid_survives_vector_disable(ws, cfg):
    mem = promoted_memory(ws, Config({"memory": {"vector_enabled": False}}), [("k0", "迁移 Qoder 数据")])
    assert [key for key, _, _ in mem.search_hybrid("迁移 Qoder")] == ["k0"]


# ---------------- embedder + vector index ---------------- #
def test_embed_is_normalised_and_deterministic():
    vec = embed("自进化内核", 256)
    assert len(vec) == 256
    assert abs(sum(v * v for v in vec) ** 0.5 - 1.0) < 1e-9
    assert embed("自进化内核", 256) == vec
    assert cosine(vec, vec) == pytest.approx(1.0)


def test_embed_sees_word_order():
    """Unigrams alone would score these two as identical; bigrams break the tie
    without erasing the topical similarity."""
    same_chars_swapped = cosine(embed("验收门控"), embed("门控验收"))
    assert 0.5 < same_chars_swapped < 1.0
    unrelated = cosine(embed("验收门控"), embed("字幕轨道对齐"))
    assert same_chars_swapped > unrelated


def test_embed_empty_and_mismatched_dimensions():
    assert all(v == 0.0 for v in embed("", 64))
    assert cosine([1.0, 0.0], [1.0, 0.0, 0.0]) == 0.0


def test_vector_index_persistence_roundtrip(tmp_path):
    path = tmp_path / "vectors.json"
    index = VectorIndex(path, dim=64)
    index.add("a", "记忆检索")
    index.add("b", "备份策略")
    assert index.save() is True
    reloaded = VectorIndex(path, dim=64)
    assert reloaded.load() == 2
    assert reloaded.search("记忆检索", limit=1)[0][0] == "a"


def test_vector_index_rejects_dim_mismatch_and_corruption(tmp_path):
    path = tmp_path / "vectors.json"
    VectorIndex(path, dim=64).add("a", "x")
    VectorIndex(path, dim=64).save()
    assert VectorIndex(path, dim=128).load() == 0, "a different embedder generation means empty"
    path.write_text("{not json", encoding="utf-8")
    assert VectorIndex(path, dim=64).load() == 0
    path.write_text(json.dumps({"dim": 64, "vectors": "nope"}), encoding="utf-8")
    assert VectorIndex(path, dim=64).load() == 0


def test_vector_index_remove_and_rebuild(tmp_path):
    index = VectorIndex(tmp_path / "v.json", dim=64)
    index.rebuild([("a", "第一个"), ("b", "第二个")])
    assert len(index) == 2
    index.remove("a")
    assert [key for key, _ in index.search("第一个", limit=5)] == ["b"]
    assert index.search("x", limit=0) == []


# ---------------- probing helpers ---------------- #
@pytest.mark.parametrize(
    "text,expected",
    [
        ("429 Too Many Requests", "rate_limited"),
        ("rate limit exceeded", "rate_limited"),
        ("context length exceeded: maximum context", "context_exceeded"),
        ("401 Unauthorized", "unauthorized"),
        ("Error 400: vision is not supported", "unsupported"),
        ("read operation timed out", "timeout"),
        ("503 Service Unavailable", "unavailable"),
        ("connection reset by peer", "transport"),
        ("something nobody has seen", "transport"),
        ("", "unknown"),
    ],
)
def test_classify_error(text, expected):
    assert classify_error(text) == expected


def test_png_data_url_is_a_real_png():
    url = png_data_url(4, 3, (10, 20, 30, 255))
    assert url.startswith("data:image/png;base64,")
    import base64

    raw = base64.b64decode(url.split(",", 1)[1])
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert raw[12:16] == b"IHDR"
    width = int.from_bytes(raw[16:20], "big")
    height = int.from_bytes(raw[20:24], "big")
    assert (width, height) == (4, 3)
    idat = raw.index(b"IDAT") + 4
    inflate = zlib.decompressobj()
    pixels = inflate.decompress(raw[idat:])
    assert len(pixels) == height * (1 + width * 4)  # filter byte + RGBA per row


def test_filler_tokens_scales():
    assert len(filler_tokens(0)) == 0
    assert len(filler_tokens(200)) > len(filler_tokens(50))


@pytest.mark.parametrize("bad", ["x", None, [], float("nan"), float("inf")])
def test_finite_float_falls_back(bad):
    assert finite_float(bad, 3.0) == 3.0


def test_finite_float_clamps():
    assert finite_float(-5, 0.0, minimum=0.0) == 0.0
    assert finite_float(50, 0.0, maximum=10.0) == 10.0


# ---------------- tool schemas ---------------- #
def test_schema_from_callable_derives_types_and_required():
    def run(path: str, limit: int = 10, verbose: bool = False) -> dict:
        """Run something.

        Extra docstring lines are ignored.
        """

    spec = schema_from_callable(run)
    fn = spec["function"]
    assert spec["type"] == "function"
    assert fn["name"] == "run"
    assert fn["description"] == "Run something."
    props = fn["parameters"]["properties"]
    assert props["path"]["type"] == "string"
    assert props["limit"]["type"] == "integer"
    assert props["verbose"]["type"] == "boolean"
    assert fn["parameters"]["required"] == ["path"]
    assert props["limit"]["default"] == 10


def test_schema_skips_self_and_varargs():
    def method(self, a: int, *args, **kwargs):
        pass

    assert list(schema_from_callable(method)["function"]["parameters"]["properties"]) == ["a"]


def test_schema_survives_unresolvable_annotations():
    def odd(value: "Undefined"):  # noqa: F821 - forward ref that get_type_hints cannot resolve
        pass

    assert schema_from_callable(odd)["function"]["parameters"]["properties"]["value"]["type"] == "string"


def test_registry_filters_dangerous_by_default(ws, cfg):
    reg = ToolRegistry(Config({"tools": {"allow_dangerous": False}}))

    @reg.register
    def safe(x: int) -> int:
        return x

    reg.register(lambda: "boom", name="wipe", dangerous=True)
    assert [spec["function"]["name"] for spec in reg.specs()] == ["safe"]
    assert "wipe" in reg.names()
    assert ToolRegistry(Config({"tools": {"allow_dangerous": True}})).specs() == []
    assert reg.unregister("wipe") is True
    assert reg.unregister("wipe") is False


def test_execute_turns_every_failure_into_data(ws):
    reg = ToolRegistry(Config())

    def add(a: int, b: int = 1) -> int:
        return a + b

    def explode():
        raise RuntimeError("kaboom")

    reg.register(add)
    reg.register(explode)
    reg.register(lambda: 1, name="danger", dangerous=True)

    assert reg.execute("add", {"a": 2, "b": 3}).data == 5
    assert reg.execute("add", '{"a": 2}').data == 3
    assert reg.execute("nope").error.startswith("unknown_tool")
    assert reg.execute("add", "not json").error.startswith("bad_arguments_json")
    assert reg.execute("add", [1, 2]).error.startswith("bad_arguments_type")
    assert reg.execute("add", {}).error.startswith("missing_arguments")
    assert reg.execute("add", {"a": 1, "zz": 2}).error.startswith("unexpected_arguments")
    assert reg.execute("danger").error.startswith("needs_approval")
    assert reg.execute("danger", approved=True).data == 1
    assert reg.execute("explode").error.startswith("RuntimeError")
    assert reg.stats()["dangerous"] == 1


class FakeLLM:
    """Scripted tool-calling model: answers whatever the test queue says."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def chat(self, messages, tools=None, **kwargs):
        self.calls += 1
        return self.replies.pop(0)


def test_run_loop_executes_then_answers(ws):
    from core.llm import ChatResult

    reg = ToolRegistry(Config())
    reg.register(lambda city: {"temp": 21}, name="weather")
    llm = FakeLLM(
        [
            ChatResult(
                content="",
                provider="fake",
                model="m",
                tool_calls=[{"id": "c1", "name": "weather", "arguments": '{"city": "BJ"}'}],
                finish_reason="tool_calls",
            ),
            ChatResult(content="北京 21 度", provider="fake", model="m", finish_reason="stop"),
        ]
    )
    messages = [{"role": "user", "content": "天气"}]
    out = reg.run_loop(llm, messages)
    assert out["answer"] == "北京 21 度"
    assert out["calls"] == [{"name": "weather", "success": True}]
    roles = [m["role"] for m in messages]
    assert roles == ["user", "assistant", "tool", "assistant"]
    assert json.loads(messages[2]["content"])["data"] == {"temp": 21}


def test_run_loop_stops_at_max_rounds(ws):
    from core.llm import ChatResult

    reg = ToolRegistry(Config({"tools": {"max_rounds": 2}}))
    reg.register(lambda: 1, name="ping")
    looping = ChatResult(
        content="",
        provider="fake",
        model="m",
        tool_calls=[{"id": "c", "name": "ping", "arguments": "{}"}],
        finish_reason="tool_calls",
    )
    out = reg.run_loop(FakeLLM([looping, looping, looping]), [{"role": "user", "content": "go"}])
    assert out["error"] == "max_rounds_exceeded"
    assert out["rounds"] == 2
    assert len(out["calls"]) == 2


def test_run_loop_truncates_long_tool_output(ws):
    from core.llm import ChatResult

    reg = ToolRegistry(Config({"tools": {"output_char_limit": 32}}))
    reg.register(lambda: "x" * 5000, name="chatty")
    messages = [{"role": "user", "content": "go"}]
    reg.run_loop(
        FakeLLM(
            [
                ChatResult(
                    content="",
                    provider="fake",
                    model="m",
                    tool_calls=[{"id": "c", "name": "chatty", "arguments": "{}"}],
                ),
                ChatResult(content="done", provider="fake", model="m"),
            ]
        ),
        messages,
    )
    assert len(messages[2]["content"]) <= 32


# ---------------- capability probing (no network) ---------------- #
def test_probe_without_key_never_leaves_the_process(tmp_path):
    cfg = Config({"llm": {"providers": [{"name": "p", "url": "https://x/y", "model": "m", "env_key": "NOPE"}]}})
    client = LLMClient(cfg, env={}, cache_path=tmp_path / "caps.json")
    report = client.probe_capabilities()
    assert report.chat is False
    assert report.error == "no_url_or_key"
    assert report.provider == "p"


def test_capability_cache_roundtrip(tmp_path):
    cfg = Config({"llm": {"providers": []}})
    cache = tmp_path / "caps.json"
    client = LLMClient(cfg, env={}, cache_path=cache)
    cache.write_text(
        json.dumps(
            {
                "p|m": {
                    "provider": "p",
                    "model": "m",
                    "chat": True,
                    "tools": True,
                    "context_tokens": 8192,
                    "checked_at": "2026-12-05T00:00:00+00:00",
                }
            }
        ),
        encoding="utf-8",
    )
    cached = client.cached_capabilities()
    assert cached and cached["tools"] is True
    assert client.cached_capabilities("other") is None
    assert client.cached_capabilities("p")["context_tokens"] == 8192
    report = client._read_cache("p", "m")
    assert report is not None and report.cached is True


def test_capability_cache_expires(tmp_path):
    cache = tmp_path / "caps.json"
    client = LLMClient(Config({"llm": {"providers": [], "probe_cache_ttl_seconds": 3600}}), env={}, cache_path=cache)
    cache.write_text(
        json.dumps(
            {"p|m": {"provider": "p", "model": "m", "chat": True, "checked_at": "2020-01-01T00:00:00+00:00"}}
        ),
        encoding="utf-8",
    )
    assert client._read_cache("p", "m") is None, "a stale report must not be trusted"


def test_capability_cache_guards_corruption(tmp_path):
    cache = tmp_path / "caps.json"
    client = LLMClient(Config({"llm": {"providers": []}}), env={}, cache_path=cache)
    cache.write_text("{ broken", encoding="utf-8")
    assert client.cached_capabilities() is None
    cache.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
    assert client.cached_capabilities() is None
    cache.write_text(json.dumps({"p|m": "not-a-dict"}), encoding="utf-8")
    assert client.cached_capabilities() is None


def test_report_serialises_all_fields():
    payload = CapabilityReport(provider="p", model="m", chat=True, notes={"tools": "ok"}).to_dict()
    assert payload["chat"] is True and payload["notes"] == {"tools": "ok"} and payload["cached"] is False


def test_master_switch_blocks_live_calls():
    client = LLMClient(Config({"safety": {"allow_live_llm": False}}), env={})
    with pytest.raises(Exception):
        client.probe()


# ---------------- facade + config wiring ---------------- #
def test_engine_recall_and_health(ws):
    engine = Engine(ws)
    engine.memory.promote(MemoryItem(key="k0", content="把 Qoder 缓存迁移到 G 盘", importance=9))
    engine.memory.promote(MemoryItem(key="k1", content="字幕轨道对齐流程", importance=9))
    hits = engine.recall("Qoder 缓存迁移", limit=2)
    assert hits and hits[0]["key"] == "k0"
    assert set(hits[0]) == {"key", "content", "score"}
    assert engine.retrieval_health()["ok"] is True
    assert engine.doctor()["retrieval"]["fts_indexed"] == 2


def test_retrieval_health_flags_a_dead_index(ws):
    """The monitoring path must make the v1.0.1 silent-empty bug visible."""
    engine = Engine(ws)
    engine.memory.promote(MemoryItem(key="k0", content="迁移记录", importance=9))
    with sqlite3.connect(str(ws / "memory" / "cold.sqlite3")) as conn:
        conn.execute("DELETE FROM cold_fts")
    health = engine.retrieval_health()
    assert health["ok"] is False
    assert any(problem.startswith("fts_index_stale") for problem in health["problems"])
    assert health["fix"] == "engine.index_memory()"
    assert engine.index_memory()["fts"] == 1
    assert engine.retrieval_health()["ok"] is True


def test_engine_tool_registration_and_specs(ws):
    engine = Engine(ws)
    engine.register_tool(lambda path: Path(path).exists(), name="exists", description="Check a path")
    specs = engine.tool_specs()
    assert specs[0]["function"]["name"] == "exists"
    assert specs[0]["function"]["description"] == "Check a path"
    assert engine.tools.stats()["total"] == 1


def test_engine_capabilities_is_read_only_by_default(ws):
    engine = Engine(ws)
    result = engine.capabilities()
    assert result["ok"] is False
    assert "no cached capability report" in result["error"]
    assert engine.capabilities(provider="ghost")["error"].startswith("unknown_provider")


def test_new_config_keys_are_declared():
    cfg = Config.load(Path(__file__).resolve().parent.parent / "config.yaml")
    assert cfg.get("version") == __version__
    for key in (
        "memory.cold_scan_limit",
        "memory.vector_dim",
        "memory.weight_lexical",
        "memory.weight_vector",
        "memory.weight_tfidf",
        "llm.max_tokens",
        "llm.probe_cache_ttl_seconds",
        "llm.min_gap_seconds",
        "tools.allow_dangerous",
        "tools.output_char_limit",
    ):
        assert cfg.get(key) is not None, key
    # A tool probe needs room for the reasoning preamble or it reads as "no tools".
    assert int(cfg.get("llm.max_tokens")) >= 2048
    assert cfg.get("tools.allow_dangerous") is False


@pytest.mark.parametrize(
    "override",
    [
        {"memory": {"vector_dim": 0}},
        {"memory": {"cold_scan_limit": -1}},
        {"memory": {"weight_lexical": -0.5}},
        {"memory": {"weight_lexical": 0, "weight_vector": 0, "weight_tfidf": 0}},
        {"llm": {"max_tokens": 0}},
        {"llm": {"min_gap_seconds": -1}},
        {"llm": {"probe_capabilities": "not; a; list; type"}},
        {"llm": {"probe_capabilities": ["teleport"]}},
        {"tools": {"max_rounds": 0}},
    ],
)
def test_config_rejects_bad_tuning(override):
    with pytest.raises(ConfigError):
        Config(override)


def test_probe_capabilities_accepts_comma_string():
    """The stdlib YAML fallback reads a flow list as one string; normalise it."""
    cfg = Config({"llm": {"probe_capabilities": "chat, tools , vision"}})
    assert cfg.get("llm.probe_capabilities") == ["chat", "tools", "vision"]


# ---------------- CLI surface (operator must be able to verify the fix) ---------------- #
def _run_cli(*argv):
    import subprocess

    entry = Path(__file__).resolve().parent.parent / "scripts" / "entry.py"
    return subprocess.run(
        [sys.executable, str(entry), *argv], capture_output=True, text=True
    )


def test_cli_recall_and_reindex(tmp_path):
    from core.types import MemoryItem

    ws = tmp_path / "ws"
    memory = Memory(ws, Config())
    memory.promote(MemoryItem(key="k0", content="Qoder 数据迁移与符号链接", importance=9))
    memory.promote(MemoryItem(key="k1", content="字幕轨道对齐", importance=9))

    seen = _run_cli("--workspace", str(ws), "recall", "--query", "Qoder 数据迁移")
    assert seen.returncode == 0, seen.stderr
    payload = json.loads(seen.stdout)
    assert [hit["key"] for hit in payload["hits"]] == ["k0"]
    assert payload["retrieval"]["ok"] is True

    fixed = _run_cli("--workspace", str(ws), "reindex")
    assert fixed.returncode == 0, fixed.stderr
    assert json.loads(fixed.stdout)["fts"] == 2
