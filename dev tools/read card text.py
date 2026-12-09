import os
import sys
import json
import base64
import time
from urllib import request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CARDS_PATH = os.path.join(SCRIPT_DIR, "cards.txt")
CARDS_DIR = os.path.join(SCRIPT_DIR, "cards")
LOG_PATH = os.path.join(SCRIPT_DIR, "card_text_log.txt")

MODEL = "omko-ai/Inkling-2-Mini-llama_cpp-GGUF:IQ2_XXS"
ENDPOINT = "http://127.0.0.1:9931/v1/chat/completions"
PROMPT = "Read the text in the bottom left of the card. Reply with ONLY the text, nothing else, e.g.: bk2 5/64"
MAX_TOKENS = 300
RETRIES = 5

with open(CARDS_PATH, "r", encoding="utf-8") as f:
    lines = [ln for ln in f.read().splitlines() if ln.strip()]

cards = []
for line in lines[1:]:
    parts = line.split(" | ")
    if len(parts) < 6:
        continue
    card_id, guid = parts[0].strip(), parts[1].strip()
    cards.append((card_id, guid))

def read_card_text(img_path):
    with open(img_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64}"},
                    },
                    {"type": "text", "text": PROMPT},
                ],
            }
        ],
        "max_tokens": MAX_TOKENS,
        "stream": False,
    }
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        ENDPOINT,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return None, str(e)
    try:
        content = data["choices"][0]["message"]["content"]
    except Exception:
        return None, "malformed response: " + json.dumps(data)[:200]
    if not isinstance(content, str):
        return None, "unexpected content type: " + str(type(content))
    for line in content.splitlines():
        line = line.strip().strip("`").strip()
        if line:
            return line, None
    return None, "empty content"

results = []
for idx, (card_id, guid) in enumerate(cards, start=1):
    img_name = f"{card_id}-{guid}.png"
    img_path = os.path.join(CARDS_DIR, img_name)
    if not os.path.exists(img_path):
        print(f"[{idx}/{len(cards)}] {img_name}: missing art, stopping", flush=True)
        sys.exit(1)
    text = None
    error = None
    for attempt in range(1, RETRIES + 1):
        text, error = read_card_text(img_path)
        if text:
            break
        time.sleep(1 if attempt < RETRIES else 0)
    if not text:
        print(f"[{idx}/{len(cards)}] {img_name}: FAILED after {RETRIES} attempts: {error}", flush=True)
        results.append((img_name, ""))
        print(f"[{idx}/{len(cards)}] {img_name}: skipped", flush=True)
        with open(LOG_PATH, "w", encoding="utf-8") as f:
            for fname, t in results:
                f.write((f"{fname} | {t}" if len(t) else f"{fname} |") + "\n")
        continue
    results.append((img_name, text))
    print(f"[{idx}/{len(cards)}] {img_name}: {text}", flush=True)
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        for fname, t in results:
            f.write((f"{fname} | {t}" if len(t) else f"{fname} |") + "\n")

with open(LOG_PATH, "w", encoding="utf-8") as f:
    for fname, t in results:
        f.write((f"{fname} | {t}" if len(t) else f"{fname} |") + "\n")

print(f"Done. Logged {len(results)} cards to {LOG_PATH}", flush=True)
