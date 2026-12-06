import json
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nim_connectivity_test import chat, make_png, vision_probe, PREFERRED_MODEL

RETRY_TIMEOUT = 240


def main():
    print("===== 重试超时模型（timeout=%ds）=====" % RETRY_TIMEOUT)
    retry_models = [
        "z-ai/glm-5.3-flash",
        "moonshotai/kimi-k3.1-pro",
        "nvidia/riva-translate-4b-instruct-v2",
    ]
    for model in retry_models:
        ok, text, usage, meta = chat(model, [
            {"role": "user", "content": "你好，请用一句话介绍你自己，并说明你的模型名称。"}
        ], max_tokens=120, timeout=RETRY_TIMEOUT)
        status = "PASS" if ok else "FAIL"
        print("[%s] %s | ttfb=%ss total=%ss | %s" % (
            status, model, meta["ttfb"], meta["total_seconds"],
            text.replace("\n", " ")[:150]))

    png_b64 = base64.b64encode(make_png()).decode("ascii")
    data_uri = "data:image/png;base64," + png_b64
    vision_q = "这张图片里从左到右有哪几种颜色？请直接给出答案。"

    print("\n===== 识图复测（max_tokens=600，提取最终回答）=====")
    vision_models = [PREFERRED_MODEL,
                     "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"]
    for model in vision_models:
        ok, text, usage, meta = vision_probe(model, data_uri, vision_q,
                                             max_tokens=600, timeout=RETRY_TIMEOUT)
        status = "PASS" if ok else "FAIL"
        print("[%s] %s | ttfb=%ss total=%ss | %s" % (
            status, model, meta["ttfb"], meta["total_seconds"],
            str(text).replace("\n", " ")[:200]))


if __name__ == "__main__":
    main()