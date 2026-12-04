import json
import time
import base64
import struct
import zlib
import urllib.request
import urllib.error

API_KEY = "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"
BASE_URL = "https://integrate.api.nvidia.com/v1"

CHAT_MODELS = [
    "z-ai/glm-5.3-flash",
    "moonshotai/kimi-k3.1-pro",
    "nvidia/nemotron-3-ultra-550b-a55b",
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-3.5-bolt-e4b",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
    "mistralai/mistral-large-4-1t-a52b",
    "minimaxai/minimax-m3.1-flash",
    "google/gemma-3-12b-it",
    "google/gemma-3-4b-it",
    "stepfun-ai/step-5-preview",
    "poolside/laguna-xs-2.1",
    "bigcode/starcoder2-15b",
    "nvidia/riva-translate-4b-instruct-v2",
    "nvidia/cosmos-reason2-8b",
]


def make_png():
    width, height = 300, 100
    rows = []
    stripe_colors = [
        (255, 0, 0),
        (0, 255, 0),
        (0, 0, 255),
        (255, 255, 255),
    ]
    stripe_w = width // 4
    for y in range(height):
        row = b"\x00"
        for x in range(width):
            si = min(x // stripe_w, 3)
            row += bytes(stripe_colors[si])
        rows.append(row)
    raw = b"".join(rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", zlib.compress(raw))
    png += chunk(b"IEND", b"")
    return png


def chat(model, messages, max_tokens=60, timeout=90):
    body = json.dumps({
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.2,
    }).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + "/chat/completions",
        data=body,
        headers={
            "Authorization": "Bearer " + API_KEY,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        choice = data.get("choices", [{}])[0]
        msg = choice.get("message", {})
        text = msg.get("content") or ""
        if not text and msg.get("reasoning_content"):
            text = "[仅思考] " + str(msg.get("reasoning_content"))[:80]
        usage = data.get("usage", {})
        return True, text.strip()[:120], usage
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8")[:200]
        except Exception:
            detail = ""
        return False, "HTTP %d: %s" % (e.code, detail), {}
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, str(e)[:120]), {}


def main():
    png_b64 = base64.b64encode(make_png()).decode("ascii")
    data_uri = "data:image/png;base64," + png_b64

    results = []
    for model in CHAT_MODELS:
        ok, text, usage = chat(model, [
            {"role": "user", "content": "你好，请用一句话介绍你自己，并说明你的模型名称。"}
        ])
        results.append((model, ok, text, usage))
        status = "PASS" if ok else "FAIL"
        print("[%s] %s | usage=%s | %s" % (status, model, json.dumps(usage, ensure_ascii=False), text.replace("\n", " ")[:110]))
        time.sleep(0.5)

    print("\n===== 识图测试（发送 300x100 PNG：红/绿/蓝/白 四色条纹）=====")
    vision_q = "这张图片里从左到右有哪几种颜色？请按顺序列出。"
    vlm_candidates = [
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "moonshotai/kimi-k3.1-pro",
        "google/gemma-3-12b-it",
        "google/gemma-3-4b-it",
        "nvidia/cosmos-reason2-8b",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "z-ai/glm-5.3-flash",
    ]
    for model in vlm_candidates:
        ok, text, usage = chat(model, [
            {"role": "user", "content": [
                {"type": "text", "text": vision_q},
                {"type": "image_url", "image_url": {"url": data_uri}},
            ]}
        ], max_tokens=100)
        status = "PASS" if ok else "FAIL"
        print("[%s] %s | %s" % (status, model, text.replace("\n", " ")[:140]))

    with open(r"G:\CodeArts\gz\nim_test_results.json", "w", encoding="utf-8") as f:
        json.dump({"chat": [(m, o, t, u) for m, o, t, u in results], "vision_only": True}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()