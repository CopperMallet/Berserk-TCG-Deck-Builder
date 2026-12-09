import os
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CARDS_PATH = os.path.join(SCRIPT_DIR, "cards.txt")
FACE_DIR = os.path.join(SCRIPT_DIR, "face")

with open(CARDS_PATH, "r", encoding="utf-8") as f:
    lines = [ln for ln in f.read().splitlines() if ln.strip()]

urls = []
seen = set()
for line in lines[1:]:
    parts = line.split(" | ")
    if len(parts) < 3:
        continue
    url = parts[2].strip()
    if not url.startswith("http") or url in seen:
        continue
    seen.add(url)
    urls.append(url)

os.makedirs(FACE_DIR, exist_ok=True)

used = {}
results = []
for url in urls:
    basename = os.path.basename(url.split("?")[0])
    stem, dot, ext = basename.rpartition(".")
    if basename not in used:
        used[basename] = 1
        name = basename
    else:
        used[basename] += 1
        name = f"{stem}-{used[basename]}.{ext}"
    dest = os.path.join(FACE_DIR, name)
    if os.path.exists(dest):
        results.append((name, "skipped (exists)"))
        continue
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "curl/7.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            with open(dest, "wb") as out:
                out.write(resp.read())
        results.append((name, "downloaded"))
    except Exception as e:
        results.append((name, f"FAILED: {e}"))

for name, status in results:
    print(f"{name}  {status}")
print(f"\nTotal unique URLs: {len(urls)}  downloaded/skipped/failed: {len(results)}")
