import json
import os
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_PATH = os.path.join(SCRIPT_DIR, "all_cards.json")
OUTPUT_PATH = os.path.join(SCRIPT_DIR, "cards.txt")
FACE_DIR = os.path.join(SCRIPT_DIR, "face")

with open(INPUT_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

deck = data["ObjectStates"][0]
cards = deck["ContainedObjects"]
deck_custom = deck.get("CustomDeck", {})

lines = ["CardID | GUID | FaceURL | cell | row | col"]
card_meta = []
for c in cards:
    card_id = c.get("CardID")
    guid = c.get("GUID", "") or ""
    if card_id is None:
        lines.append(f"{guid} | (missing CardID) | (missing URL) | (missing cell) | (missing row) | (missing col)")
        continue
    prefix = str(card_id // 100)
    url = ""
    override = c.get("CustomDeck")
    if override and prefix in override:
        url = override[prefix].get("FaceURL", "")
    if not url:
        url = deck_custom.get(prefix, {}).get("FaceURL", "")
    cell = card_id % 100
    row = cell // 5
    col = cell % 5
    lines.append(f"{card_id} | {guid} | {url} | {cell} | {row} | {col}")
    card_meta.append((card_id, guid, url))

with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")

os.makedirs(FACE_DIR, exist_ok=True)
url_cache = {}
downloaded = 0
skipped = 0
failed = []
for card_id, guid, url in card_meta:
    if not url:
        continue
    card_dir = os.path.join(FACE_DIR, str(card_id))
    os.makedirs(card_dir, exist_ok=True)
    target = os.path.join(card_dir, f"{guid or str(card_id)}.png")
    if os.path.exists(target):
        skipped += 1
        continue
    try:
        if url not in url_cache:
            with urllib.request.urlopen(url, timeout=60) as resp:
                url_cache[url] = resp.read()
        with open(target, "wb") as f:
            f.write(url_cache[url])
        downloaded += 1
    except Exception as e:
        failed.append((card_id, str(e)))

print(f"Wrote {len(lines)-1} cards to cards.txt")
print(f"face/: downloaded {downloaded} images, skipped {skipped} already present, {len(failed)} failed")
for card_id, err in failed:
    print(f"  {card_id}: {err}")
