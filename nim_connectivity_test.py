# -*- coding: utf-8 -*-
"""NVIDIA NIM 模型联通性 + 响应速度实测脚本（离线可复跑）

采用经验库方法（保留来源）：
  workflow/2026-12-05-openai-compatible-model-connectivity-test-method
  (category=workflow, tier=S, quality=86)
关键做法：
  1. 先过滤再测试：按 id 特征剔除非对话模型（embed、guard、safety、rerank、
     detector、pii、calibration 等），只测 chat/vlm 类。
  2. 统一探针：短中文请求，max_tokens 64~128（太小会 finish=length 截断）；
     每个模型记录 ttfb、总时长、输出、错误。
  3. 失败分类处置：404 且 detail 含 Not found for account -> 该 key 无权访问，
     直接屏蔽不重试；429 限流 / 503 过载 -> 可重试；读超时在两档（默认 60s/90s）
     各超时一次 -> 判定不可用。
  4. 判读响应：content 为空时合并 reasoning_content / reasoning，避免把
     reasoning 模型误判为空输出；finish_reason=length 是截断而非失败。
  5. 排序口径：Agent 场景以 TTFB 升序为主，总时长作参考。
"""
import urllib.request
import urllib.error
import json
import time
import ssl
import sys
import socket
import struct
import zlib
import base64
import os
import argparse
from datetime import datetime, timezone

API_KEY = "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"
BASE = "https://integrate.api.nvidia.com/v1"
CTX = ssl.create_default_context()

# 非 chat 模型直接排除（按 id 特征；experience: 2026-12-05-openai-compatible-model-connectivity-test-method）
SKIP_KEYWORDS = ("embed", "rerank", "safety", "nemoguard", "gliner", "video-detector",
                 "nvclip", "arctic", "detector", "pii", "calibration")

DEFAULT_PROBE = "用一句话回答：1+1等于几？"   # 经验：统一短探针（中文）
DEFAULT_MAX_TOKENS = 96                   # 经验：64~128，避免 finish=length 截断误判
DEFAULT_FIRST_TIMEOUT = 60                # 读超时第一档（秒）
DEFAULT_RETRY_TIMEOUT = 90                # 读超时第二档（秒）

PREFERRED_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"  # 首选默认模型（Nemotron-3.5-Super-VL-120B）

DEFAULT_OUT = "nim_probe_results.json"


def get_models():
    req = urllib.request.Request(BASE + "/models",
                                 headers={"Authorization": "Bearer " + API_KEY})
    with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
        return json.load(r)["data"]


def is_chat_model(m):
    """按 id 特征判断是否为 chat/vlm 对话模型（经验：先过滤再测试）。"""
    mid = m.get("id", "")
    low = mid.lower()
    if any(k in low for k in SKIP_KEYWORDS):
        return False
    return True


def classify_http_error(e, err):
    """HTTP 错误分类处置（经验：按状态码分桶，而非“失败即屏蔽”）。"""
    code = getattr(e, "code", 0)
    if code == 404 and ("not found for account" in err.lower()):
        return "BLOCK:404-no-account-access"
    if code == 429:
        return "RETRY:429-rate-limit"
    if code == 503:
        return "RETRY:503-overloaded"
    return "FAIL:HTTP%d" % code


def is_read_timeout(e):
    if isinstance(e, socket.timeout):
        return True
    reason = getattr(e, "reason", None)
    if isinstance(reason, socket.timeout):
        return True
    return "timed out" in str(e).lower()


def _post(body, timeout=60):
    """向 OpenAI 兼容 /chat/completions 发一次请求，返回 (ok, text, usage, meta)。

    meta: {status, ttfb, total_seconds, finish_reason, error}
    ttfb：响应头到达时刻，近似首字节/首 token 可用时间（经验速度排序口径）。
    """
    req = urllib.request.Request(
        BASE + "/chat/completions", data=body,
        headers={"Authorization": "Bearer " + API_KEY,
                 "Content-Type": "application/json"},
        method="POST")
    t0 = time.time()
    meta = {"status": "", "ttfb": None, "total_seconds": None,
            "finish_reason": None, "error": None}
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            meta["ttfb"] = round(time.time() - t0, 3)
            d = json.load(r)
        meta["total_seconds"] = round(time.time() - t0, 3)
        choice = (d.get("choices") or [{}])[0]
        msg = choice.get("message", {}) or {}
        meta["finish_reason"] = choice.get("finish_reason")
        text = msg.get("content")
        # reasoning 模型正文常在 reasoning_content / reasoning，合并判读，避免假阴性
        if not text:
            text = msg.get("reasoning_content") or msg.get("reasoning") or "(empty-content)"
        usage = d.get("usage", {}) or {}
        return True, text, usage, meta
    except urllib.error.HTTPError as e:
        meta["total_seconds"] = round(time.time() - t0, 3)
        try:
            err = e.read().decode("utf-8", "ignore")[:200]
        except Exception:
            err = str(e)
        meta["status"] = classify_http_error(e, err)
        meta["error"] = err
        return False, err, None, meta
    except Exception as e:
        meta["total_seconds"] = round(time.time() - t0, 3)
        meta["status"] = "FAIL:read-timeout" if is_read_timeout(e) else "FAIL:%s" % type(e).__name__
        meta["error"] = str(e)[:200]
        return False, str(e)[:200], None, meta


def chat(model, messages, max_tokens=DEFAULT_MAX_TOKENS, timeout=DEFAULT_FIRST_TIMEOUT,
         temperature=0):
    """单次对话探测。返回 (ok, text, usage, meta)。"""
    body = json.dumps({
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }).encode("utf-8")
    return _post(body, timeout)


def vision_probe(model, data_uri, question, max_tokens=600, timeout=DEFAULT_RETRY_TIMEOUT,
                 temperature=0.2):
    """VLM 识图单独测（经验：与文本联通分开记录，用小图 image_url 单独判定）。"""
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": question},
            {"type": "image_url", "image_url": {"url": data_uri}},
        ]}],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }).encode("utf-8")
    return _post(body, timeout)


def chat_probe(model, timeout=DEFAULT_FIRST_TIMEOUT, max_tokens=DEFAULT_MAX_TOKENS,
               probe=DEFAULT_PROBE, retry_timeout=DEFAULT_RETRY_TIMEOUT,
               do_retry=True):
    """用统一探针单模型探测。

    读超时先按第二档（90s）重试一次，两次超时才判死（经验失败分类处置）。
    返回 dict: {id, status, ttfb, total_seconds, text, usage, finish_reason, error, truncated}
    """
    ok, text, usage, meta = chat(model, [{"role": "user", "content": probe}],
                                 max_tokens=max_tokens, timeout=timeout)
    result = {"id": model, "status": meta["status"] or ("PASS" if ok else "FAIL"),
              "ttfb": meta["ttfb"], "total_seconds": meta["total_seconds"],
              "text": text, "usage": usage, "finish_reason": meta["finish_reason"],
              "error": meta["error"],
              "truncated": (meta.get("finish_reason") == "length")}
    if not ok and do_retry and meta["status"] == "FAIL:read-timeout":
        ok2, text2, usage2, meta2 = chat(model, [{"role": "user", "content": probe}],
                                         max_tokens=max_tokens, timeout=retry_timeout)
        if ok2:
            result.update(status="PASS", text=text2, usage=usage2,
                          finish_reason=meta2.get("finish_reason"),
                          truncated=(meta2.get("finish_reason") == "length"), error=None)
            result["ttfb"] = meta2["ttfb"]
            result["total_seconds"] = meta2["total_seconds"]
        else:
            result.update(status="BLOCK:read-timeout-60s-90s",
                          text=text2 or text,
                          error=meta2.get("error") or meta["error"])
    return result


def make_png(size=64):
    """生成一张几 KB 的小图（红绿蓝三色竖条），供 VLM 识图探针用。"""
    w = h = size
    raw = bytearray()
    for y in range(h):
        raw.append(0)  # filter byte
        third = w // 3
        for x in range(w):
            if x < third:
                raw.extend((255, 0, 0))
            elif x < 2 * third:
                raw.extend((0, 255, 0))
            else:
                raw.extend((0, 0, 255))
    co = zlib.compressobj(6, zlib.DEFLATED, 15)
    idat = co.compress(bytes(raw)) + co.flush()

    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


def sort_key(r):
    ttfb = r.get("ttfb")
    return (ttfb is None, ttfb if ttfb is not None else 0)


def main():
    ap = argparse.ArgumentParser(description="NIM 模型联通性与速度实测")
    ap.add_argument("models", nargs="*", help="仅测指定模型 id；不指定则拉 /v1/models 全表测 chat/vlm")
    ap.add_argument("--max_tokens", type=int, default=DEFAULT_MAX_TOKENS,
                    help="探针 max_tokens，默认 %d（经验建议 64~128）" % DEFAULT_MAX_TOKENS)
    ap.add_argument("--timeout", type=int, default=DEFAULT_FIRST_TIMEOUT,
                    help="首轮读超时秒数，默认 %d" % DEFAULT_FIRST_TIMEOUT)
    ap.add_argument("--retry-timeout", type=int, default=DEFAULT_RETRY_TIMEOUT,
                    help="读超时后重试超时秒数，默认 %d" % DEFAULT_RETRY_TIMEOUT)
    ap.add_argument("--quick", action="store_true",
                    help="快速冒烟：首轮 20s，不做读超时重试")
    ap.add_argument("--out", default=DEFAULT_OUT, help="结果 JSON 输出路径，默认 %s" % DEFAULT_OUT)
    args = ap.parse_args()

    models = get_models()
    if args.models:
        chat_ids = list(args.models)
    else:
        chat_ids = [m["id"] for m in models if is_chat_model(m)]
    meta = {m["id"]: m for m in models}

    # 首选模型前置显示，便于重点关注（不改变测试集合）
    if PREFERRED_MODEL in chat_ids:
        chat_ids.remove(PREFERRED_MODEL)
        chat_ids.insert(0, PREFERRED_MODEL)

    eff_timeout = 20 if args.quick else args.timeout
    do_retry = not args.quick
    print("候选 chat/vlm 模型 %d 个 | 首选模型：%s | 探针：%r | max_tokens=%d | 首轮超时=%ds%s" % (
        len(chat_ids), PREFERRED_MODEL, DEFAULT_PROBE, args.max_tokens,
        eff_timeout, "" if do_retry else "（无重试）"))

    results = []
    for mid in chat_ids:
        r = chat_probe(mid, timeout=eff_timeout, max_tokens=args.max_tokens,
                       retry_timeout=args.retry_timeout, do_retry=do_retry)
        m = meta.get(mid, {})
        r["ctx"] = (m.get("context_length") or m.get("context_window")
                    or m.get("max_model_len") or m.get("max_context_length"))
        r["owned_by"] = m.get("owned_by")
        results.append(r)
        mark = "PASS" if r["status"] == "PASS" else (
            "BLOCK" if r["status"].startswith("BLOCK") else
            "RETRY" if r["status"].startswith("RETRY") else "FAIL")
        info = (r.get("text") or r.get("error") or "").replace("\n", " ")
        print("%-52s %-14s ttfb=%s total=%s  %s" % (
            mid, mark, r["ttfb"], r["total_seconds"], info[:60]))

    passes = sorted([r for r in results if r["status"] == "PASS"], key=sort_key)
    blocks = [r for r in results if r["status"].startswith("BLOCK")]
    retries = [r for r in results if r["status"].startswith("RETRY")]
    fails = [r for r in results if r["status"] == "FAIL"]

    print("\n===== 联通通过（按 TTFB 升序排序）=====")
    for i, r in enumerate(passes, 1):
        tag = "  <-- 首选模型" if r["id"] == PREFERRED_MODEL else ""
        print("%d. %-52s ttfb=%ss total=%ss ctx=%s%s" % (
            i, r["id"], r["ttfb"], r["total_seconds"], r["ctx"], tag))

    if blocks:
        print("\n===== 直接屏蔽（404 无权访问 / 读超时 60s+90s）=====")
        for r in blocks:
            print("%-52s %-32s %s" % (r["id"], r["status"], (r.get("error") or "")[:80]))
    if retries:
        print("\n===== 限流/过载（可重试，标注偶发）=====")
        for r in retries:
            print("%-52s %-16s %s" % (r["id"], r["status"], (r.get("error") or "")[:80]))
    if fails:
        print("\n===== 其他失败 =====")
        for r in fails:
            print("%-52s %-16s %s" % (r["id"], r["status"], (r.get("error") or "")[:80]))

    pref = next((r for r in results if r["id"] == PREFERRED_MODEL), None)
    if pref:
        print("\n首选模型 %s: %s | ttfb=%ss total=%ss | %s" % (
            PREFERRED_MODEL, pref["status"], pref["ttfb"], pref["total_seconds"],
            (pref.get("text") or pref.get("error") or "")[:120]))

    out = {
        "tested_at": datetime.now(timezone.utc).isoformat(),
        "endpoint": BASE,
        "probe": DEFAULT_PROBE,
        "max_tokens": args.max_tokens,
        "preferred_model": PREFERRED_MODEL,
        "results": results,
        "summary": {"total": len(results), "pass": len(passes),
                    "block": len(blocks), "retry": len(retries), "fail": len(fails)},
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\n结果已写入：%s" % os.path.abspath(args.out))


if __name__ == "__main__":
    main()