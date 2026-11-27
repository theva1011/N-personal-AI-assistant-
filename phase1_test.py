"""Phase 1 check: talk to both local models and confirm each fits fully in VRAM.

Run:  python phase1_test.py
Uses only the Python standard library, so nothing to pip install yet.
"""
import json
import time
import urllib.request

OLLAMA = "http://127.0.0.1:11434"
NUM_CTX = 8192  # set explicitly: the default can push the model out of the 8 GB VRAM
MODELS = ["qwen3.5:9b", "gemma3:4b"]


def post(path, body):
    req = urllib.request.Request(OLLAMA + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


def get(path):
    with urllib.request.urlopen(OLLAMA + path, timeout=10) as r:
        return json.load(r)


for model in MODELS:
    start = time.time()
    reply = post("/api/chat", {
        "model": model,
        "messages": [{"role": "user", "content": "Say hello in one short sentence."}],
        "stream": False,
        "think": False,  # skip qwen's hidden reasoning; we only want the answer here
        # num_gpu 999 = every layer on GPU. Ollama's own guess left 15% of qwen in RAM (18 vs 42 tokens/s)
        "options": {"num_ctx": NUM_CTX, "num_gpu": 999},
    })
    print(f"\n[{model}] {time.time() - start:.1f}s -> {reply['message']['content'].strip()}")

    # /api/ps reports how much of the loaded model sits in VRAM vs system RAM
    for m in get("/api/ps")["models"]:
        if m["name"] == model:
            pct = 100 * m["size_vram"] / m["size"]
            status = "OK, fully on GPU" if pct >= 99.9 else "WARNING: spilling into system RAM"
            print(f"  size {m['size'] / 1e9:.1f} GB, {pct:.0f}% in VRAM -> {status}")
