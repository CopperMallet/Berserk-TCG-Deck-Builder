import os
import glob

from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CARDS_PATH = os.path.join(SCRIPT_DIR, "cards.txt")
FACE_DIR = os.path.join(SCRIPT_DIR, "face")
OUT_DIR = os.path.join(SCRIPT_DIR, "cards")

with open(CARDS_PATH, "r", encoding="utf-8") as f:
    lines = [ln for ln in f.read().splitlines() if ln.strip()]

urls = []
seen = set()
for line in lines[1:]:
    parts = line.split(" | ")
    if len(parts) < 6:
        continue
    url = parts[2].strip()
    if not url.startswith("http") or url in seen:
        continue
    seen.add(url)
    urls.append(url)

used = {}
url_to_file = {}
for url in urls:
    basename = os.path.basename(url.split("?")[0])
    stem, dot, ext = basename.rpartition(".")
    used[basename] = used.get(basename, 0) + 1
    if used[basename] == 1:
        name = basename
    else:
        name = f"{stem}-{used[basename]}.{ext}"
    url_to_file[url] = name

os.makedirs(OUT_DIR, exist_ok=True)

images = {}
cards = []
for line in lines[1:]:
    parts = line.split(" | ")
    if len(parts) < 6:
        continue
    card_id, guid, url, cell, row, col = (p.strip() for p in parts[:6])
    cards.append((card_id, guid, url, int(cell), int(row), int(col)))

os.makedirs(OUT_DIR, exist_ok=True)

for card_id, guid, url, cell, row, col in cards:
    fname = url_to_file[url]
    path = os.path.join(FACE_DIR, fname)
    if fname not in images:
        images[fname] = Image.open(path)
    im = images[fname]
    w, h = im.size
    col_w = w / 5
    row_h = h / 4
    x0 = round(col * col_w)
    x1 = round((col + 1) * col_w)
    y0 = round(row * row_h)
    y1 = round((row + 1) * row_h)
    cropped = im.crop((x0, y0, x1, y1))
    out_name = f"{card_id}-{guid}.png"
    cropped.save(os.path.join(OUT_DIR, out_name))

for fname in images:
    images[fname].close()

print(f"Extracted {len(cards)} cards to {OUT_DIR}")
