import json
import base64
import time
import urllib.request
import urllib.error
import sys

sys.path.insert(0, r"G:\CodeArts\gz")
from nim_connectivity_test import chat, make_png, API_KEY

RETRY_TIMEOUT = 240


def chat2(model, messages, max_tokens=60, timeout=RETRY_TIMEOUT):
    return chat(model, messages, max_tokens=max_tokens, timeout=timeout)


print("===== 重试超时模型（timeout=%ds）=====" % RETRY_TIMEOUT)
retry_models = [
    "z-ai/glm-5.3-flash",
    "moonshotai/kimi-k3.1-pro",
    "nvidia/riva-translate-4b-instruct-v2",
]
for model in retry_models:
    ok, text, usage = chat2(model, [
        {"role": "user", "content": "你好，请用一句话介绍你自己，并说明你的模型名称。"}
    ], max_tokens=120)
    status = "PASS" if ok else "FAIL"
    print("[%s] %s | %s" % (status, model, text.replace("\n", " ")[:150]))

png_b64 = base64.b64encode(make_png()).decode("ascii")
data_uri = "data:image/png;base64," + png_b64
vision_q = "这张图片里从左到右有哪几种颜色？请直接给出答案。"

print("\n===== 识图复测（max_tokens=600，提取最终回答）=====")
for model in ["nvidia/nemotron-3.5-super-vl-120b-a12b",
              "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"]:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": vision_q},
            {"type": "image_url", "image_url": {"url": data_uri}},
        ]}],
        "max_tokens": 600,
        "temperature": 0.2,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        data=body,
        headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=RETRY_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        msg = data.get("choices", [{}])[0].get("message", {})
        print("[PASS] %s | content=%s" % (model, str(msg.get("content")).replace("\n", " ")[:200]))
    except Exception as e:
        print("[FAIL] %s | %s" % (model, str(e)[:150]))