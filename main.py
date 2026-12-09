import os, sys, json, glob, shutil, math
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
import re
import secrets
import threading
import webbrowser
import gc
# fitz (PyMuPDF), pandas and numpy are slow to import, so they are loaded by
# _import_heavy() while the splash screen is showing
SKIP_FIRST_ROWS = 2
DISCORD_URL = "https://discord.com/invite/ex5sqFZXEP"
CREDITS_TEXT = ("Developed by: goober.9503\n"
                "Tools used: Sonnet 5.5, Inkling 2 mini\n"
                "Artwork: Kentaro Miura\n"
                "TTS mod: Sykres (massiveswordandcards)\n"
                "Translation: Valeign, Sykres \n"
                "Testing: JayGhor, gep")

COLUMNS = ["CardNumber", "CardTitle", "Color", "Level", "Rarity", "Type", "Subtype",
           "Trait", "Costs", "Range", "Move", "Power", "HP",
           "Ability1", "Ability2", "Ability3", "Ability4", "Ability5", "Quote"]

ODS_PATH = "assets/Berserk TCG Translation Data (English).ods"
PDF_PATTERNS = ["assets/Volume * Set * Cards.pdf"]
ART_CACHE = "art_cache"
DECK_THUMB = (90, 126)
SMALL_THUMB = (46, 64)
RIGHT_SCROLL_PAD = 32
# Current Deck card grid cell size (px)
MID_CELL_W = 100
MID_CELL_H = 160
# max copies of one card number in a deck; cards titled as below are unlimited
MAX_COPIES = 3
UNLIMITED_TITLES = {"mercenary"}
# thickness of the highlight frame around the selected row in Available Cards
ROW_HILITE_PX = 6
ROW_H = 80          # fixed pixel height of one row in the Available Cards list
ROW_BUFFER = 8      # extra rows built above/below the visible area
THUMB_DIR = os.path.join(ART_CACHE, "thumbs")

LANCZOS = getattr(Image, "Resampling", Image).LANCZOS

VOLUME_OPTIONS = ["All", "BK1", "BK2", "BK3", "BK4", "BK5"]

# theme support
THEME_IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"]
DEFAULT_THEME = "hawks"
_BUILTIN_HAWKS = {
    "window_bg": "#f0f0f0", "panel_bg": "#f0f0f0", "panel_fg": "#1d1d1d",
    "title_fg": "#1d1d1d", "button_bg": "#f0f0f0", "button_fg": "#1d1d1d",
    "button_active_bg": "#e6e6e6", "preview_bg": "#c9c9c9",
    "preview_no_art_fg": "#555555", "counter_fg": "#444444",
    "mid_bg": "#efefef", "mid_cell_bg": "#efefef",
    "thumb_fallback_bg": "#444444", "thumb_fallback_fg": "#ffffff",
    "qty_bg": "#7b1010", "qty_fg": "#ffffff", "row_bg": "#f3f3f3",
    "row_outline": "#b5b5b5", "row_title_fg": "#222222",
    "row_val_fg": "#444444", "row_cap_fg": "#666666",
    "selected_row_bg": "#B0E0E6", "selected_title_fg": "#12324a",
    "selected_val_fg": "#2a4d63", "right_canvas_bg": "#ffffff",
    "clear_btn_bg": "#ffffff", "clear_btn_active_bg": "#f0f0f0",
    "input_bg": "#ffffff", "input_fg": "#1d1d1d",
    "arrow_fg": None,
}


def find_theme_image(stem, themes_dir):
    for ext in THEME_IMAGE_EXTS:
        p = os.path.join(themes_dir, stem + ext)
        if os.path.isfile(p):
            return p
    return None


def load_themes(themes_dir):
    """Load all valid themes from the themes folder.

    Each ``*.json`` file must contain ``name``, ``colors`` and (optionally)
    ``gap_px``. The background image (if any) is matched by the theme name,
    like ``<name>.png``. Returns a dict of name -> theme dict.
    """
    themes = {}
    if not os.path.isdir(themes_dir):
        return themes
    for fn in os.listdir(themes_dir):
        if not fn.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(themes_dir, fn), "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        name = str(data.get("name", "")).strip()
        if not name:
            continue
        colors = data.get("colors")
        if not isinstance(colors, dict):
            continue
        try:
            gap = int(data.get("gap_px", 0))
        except (TypeError, ValueError):
            gap = 0
        themes[name] = {
            "name": name,
            "gap_px": gap,
            "colors": dict(colors),
            "image": find_theme_image(name, themes_dir),
        }
    return themes


def _hex_rgba(hex_color):
    """Convert a hex color string ('#rrggbb' or '#rgb') to an RGBA tuple."""
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        raise ValueError(f"invalid hex color: {hex_color!r}")
    r = int(s[0:2], 16)
    g = int(s[2:4], 16)
    b = int(s[4:6], 16)
    return (r, g, b, 255)


def default_theme(themes):
    if DEFAULT_THEME in themes:
        return DEFAULT_THEME
    if themes:
        return next(iter(themes))
    return "hawks"


# icon tag
TAG_ICONS = {
    "<w/>": "icons/w.png",
    "<g/>": "icons/g.png",
    "<b/>": "icons/b.png",
    "<r/>": "icons/r.png",
    "<c0/>": "icons/0.png",
    "<c1/>": "icons/1.png",
    "<c2/>": "icons/2.png",
    "<c3/>": "icons/3.png",
    "<L/>": "icons/l.png",
}
_TAG_RE = re.compile("(" + "|".join(re.escape(t) for t in TAG_ICONS) + ")")
_ICON_CACHE = {}
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
THEMES_DIR = os.path.join(BASE_DIR, "themes")
THEME_PICK_FILE = os.path.join(THEMES_DIR, ".last_used")

# Tabletop Simulator export data files (cards.txt / map.txt) live here
TTS_DIR = os.path.join(BASE_DIR, "export to TTS")

def app_dir():
    """Folder the program lives in, for files the user keeps.

    In a compiled one-file build, __file__ (and so BASE_DIR) points into a
    temporary unpack folder, so use the executable's location instead.
    """
    if getattr(sys, "frozen", False):        # PyInstaller, cx_Freeze
        exe = sys.executable
    elif "__compiled__" in globals():        # Nuitka
        exe = os.path.abspath(sys.argv[0])
    else:                                    # plain .py script
        return BASE_DIR
    folder = os.path.dirname(exe)
    if sys.platform == "darwin" and ".app/Contents/MacOS" in folder:
        # save beside the .app bundle, not inside it
        folder = os.path.dirname(folder.split(".app/Contents/MacOS")[0] + ".app")
    return folder


# default folder for the "Save Deck" and "Load Deck" buttons
DECKS_DIR = os.path.join(app_dir(), "decks")


def _windows_shell_folder(value_name, default_name):
    """A Windows user folder, which OneDrive or the user may have moved."""
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _ = winreg.QueryValueEx(key, value_name)
        return os.path.expandvars(value)
    except (ImportError, OSError):
        return os.path.join(os.path.expanduser("~"), default_name)


def _windows_documents_dir():
    return _windows_shell_folder("Personal", "Documents")


def desktop_dir():
    """The user's Desktop folder, or the home folder if there isn't one."""
    home = os.path.expanduser("~")
    path = os.path.join(home, "Desktop")        # macOS, and the usual default
    if sys.platform == "win32":
        path = _windows_shell_folder("Desktop", "Desktop")
    elif sys.platform != "darwin":
        # Linux: the folder name may be translated (e.g. "Escritorio")
        config = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
        try:
            with open(os.path.join(config, "user-dirs.dirs"), encoding="utf-8") as fh:
                for line in fh:
                    key, sep, value = line.strip().partition("=")
                    if sep and key == "XDG_DESKTOP_DIR":
                        path = value.strip('"').replace("$HOME", home)
        except (OSError, UnicodeError):
            pass
    return path if os.path.isdir(path) else home


def tts_saved_objects_dir():
    """Tabletop Simulator's Saved Objects folder, or None if TTS data isn't found."""
    home = os.path.expanduser("~")
    if sys.platform == "win32":
        roots = [os.path.join(_windows_documents_dir(), "My Games", "Tabletop Simulator")]
    elif sys.platform == "darwin":
        roots = [os.path.join(home, "Library", "Tabletop Simulator")]
    else:  # Linux: regular, Flatpak and Snap installs of Steam
        roots = [os.path.join(home, *parts, ".local", "share", "Tabletop Simulator")
                 for parts in ((), (".var", "app", "com.valvesoftware.Steam"),
                               ("snap", "steam", "common"))]
    for root in roots:
        if os.path.isdir(root):
            path = os.path.join(root, "Saves", "Saved Objects")
            try:
                os.makedirs(path, exist_ok=True)
            except OSError:
                return None
            return path
    return None


def total_cost(text):
    """Sum the energy cost from a Costs string like '<w/><w/><g/>'.

    <w/>, <g/>, <b/>, <r/> are worth 1.0 each; <cN/> is worth N; <L/> is
    excluded (levels are not energy). Returns 0.0 for blank/unparseable input.
    """
    if not text:
        return 0.0
    total = 0.0
    for m in re.findall(r"<([a-z]+)([0-9]*)/>", str(text).lower()):
        tag, digits = m
        if tag in ("w", "g", "b", "r"):
            total += 1.0
        elif tag == "c" and digits:
            total += float(digits)
    return total


def numeric_value(v):
    try:
        return float(str(v).strip())
    except (ValueError, TypeError):
        return 0.0


SORT_OPTIONS = ["Default", "Alphabetical ascending", "Alphabetical descending",
               "Cost ascending", "Cost descending",
               "Power ascending", "Power descending",
               "HP ascending", "HP descending",
               "Area level ascending", "Area level descending",
               "Range ascending", "Range descending"]


def _icon_photo(tag, height, bg=None):
    """Load an icon PNG for a tag, preserving a reference in the cache.

    If bg is given (an "#rrggbb" string), the icon is composited over that
    background so transparent regions show the row color instead of white.
    """
    key = (tag, height, bg)
    photo = _ICON_CACHE.get(key)
    if photo is not None:
        return photo
    filename = TAG_ICONS.get(tag)
    if not filename:
        return None
    path = os.path.join(BASE_DIR, filename)
    if not os.path.exists(path):
        return None
    try:
        img = Image.open(path)
        if bg is not None:
            img = img.convert("RGBA")
            base = Image.new("RGBA", img.size, bg)
            img = Image.alpha_composite(base, img).convert("RGB")
        else:
            img = img.convert("RGB")
        w = max(1, int(img.width * height / img.height)) if img.height else height
        img = img.resize((w, height), LANCZOS)
        photo = ImageTk.PhotoImage(img)
        _ICON_CACHE[key] = photo
        return photo
    except Exception as e:
        print(f"Warning: could not load icon {filename}: {e}")
        return None


def _make_mixed_line(parent, text, bg, fg, font, icon_h=13):
    """
    Creates a horizontal frame rendering a string with icon tags (<w/>, <g/>, ...)
    inline as images. Returns (frame, list_of_text_labels, image_specs) where
    image_specs is [(label, tag, icon_h), ...] for re-rendering on selection.
    """
    line = tk.Frame(parent, bg=bg)
    text_labels = []
    image_specs = []
    for part in _TAG_RE.split(text):
        if not part:
            continue
        if part in TAG_ICONS:
            photo = _icon_photo(part, icon_h, bg=bg)
            if photo is not None:
                lb = tk.Label(line, image=photo, bg=bg)
                lb.pack(side="left", padx=1)
                image_specs.append((lb, part, icon_h))
                continue
        lb = tk.Label(line, text=part, bg=bg, fg=fg, font=font)
        lb.pack(side="left")
        text_labels.append(lb)
    return line, text_labels, image_specs


# -------- thumbnail disk cache ----------------

def _thumb_file(src, size):
    base = os.path.splitext(os.path.basename(src))[0]
    return os.path.join(THUMB_DIR, f"{base}_{size[0]}x{size[1]}.png")


def load_thumb_image(src, size):
    """Return a small PIL image for `src`, using an on-disk cache of pre-scaled
    thumbnails so scrolling never has to decode the huge 330-dpi crops."""
    tf = _thumb_file(src, size)
    try:
        if os.path.exists(tf) and os.path.getmtime(tf) >= os.path.getmtime(src):
            with Image.open(tf) as im:
                return im.convert("RGB")
    except Exception:
        pass
    with Image.open(src) as im:
        img = im.convert("RGB")
        img.thumbnail(size, LANCZOS)
    try:
        os.makedirs(THUMB_DIR, exist_ok=True)
        tmp = f"{tf}.{os.getpid()}.{threading.get_ident()}.tmp"
        img.save(tmp, format="PNG")
        os.replace(tmp, tf)
    except Exception:
        pass
    return img


def _prewarm_thumbs(paths):
    """Background: build all small/deck thumbnails (PIL only, no Tk calls)."""
    for p in paths:
        for size in (SMALL_THUMB, DECK_THUMB):
            try:
                load_thumb_image(p, size)
            except Exception:
                pass


# -------- data loading ----------------

def _import_heavy():
    global fitz, pd, np
    import fitz            # PyMuPDF
    import pandas as pd
    import numpy as np

def normalize_number(v):
    """Card numbers/levels come from Excel as floats/ints; keep them as clean strings."""
    s = str(v).strip()
    if s.endswith(".0"):
        s = s[:-2]
    try:
        f = float(s)
        if f == int(f):
            return str(int(f))
    except ValueError:
        pass
    return s

def crop_page_margin(img, bg=245):
    arr = np.array(img.convert("L"))
    mask = arr < bg
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    if len(rows) == 0 or len(cols) == 0:
        return img
    x0, x1 = cols.min(), cols.max() + 1
    y0, y1 = rows.min(), rows.max() + 1
    return img.crop((x0, y0, x1, y1))

def volume_for_card_number(num):
    """Derive the BK volume (BK1..BK5) from a card number, e.g. 'BK1-042' -> 'BK1'."""
    m = re.search(r"BK\s*([1-5])", str(num), re.IGNORECASE)
    if m:
        return f"BK{m.group(1)}"
    return None

def load_ods(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"ODS not found: {path}")

    try:
        sheets = pd.read_excel(path, engine="odf", sheet_name=None)
    except Exception:
        sheets = pd.read_excel(path, sheet_name=None)

    cards = []

    for page_idx, (sheet_name, df) in enumerate(sheets.items()):
        if page_idx == 0 and len(df) > SKIP_FIRST_ROWS:
            df = df.iloc[SKIP_FIRST_ROWS:]

        # normalize header casing/whitespace so column names always match
        df.columns = [str(c).strip() for c in df.columns]

        for col in COLUMNS:
            if col not in df.columns:
                df[col] = ""

        for rec in df.to_dict("records"):
            card = {}
            for col in COLUMNS:
                v = rec.get(col, "")
                if pd.isna(v):          # None / NaN -> blank string
                    v = ""
                card[col] = str(v).strip() if not isinstance(v, str) else v.strip()

            card["CardNumber"] = normalize_number(card.get("CardNumber", ""))
            card["Level"] = normalize_number(card.get("Level", ""))
            card["Power"] = normalize_number(card.get("Power", ""))
            card["HP"]    = normalize_number(card.get("HP", ""))
            card["Range"] = normalize_number(card.get("Range", ""))
            card["TotalCost"] = total_cost(card.get("Costs", ""))

            if not card["CardNumber"]:
                continue

            card["PageIndex"] = page_idx
            card["SourceSheet"] = str(sheet_name)

            cards.append(card)

    cards.sort(key=lambda c: (c["PageIndex"], len(c["CardNumber"]), c["CardNumber"]))
    return cards


# -------- art extraction ----------------

def _clear_cache(cache_dir):
    os.makedirs(cache_dir, exist_ok=True)
    for f in os.listdir(cache_dir):
        if f.startswith("card_") and f.endswith(".png"):
            try:
                os.remove(os.path.join(cache_dir, f))
            except OSError:
                pass

def extract_art_for_pdf(pdf_file, cache_dir, tag="art"):
    """Extract art crops for ONE volume PDF. Returns ordered list of crop paths."""
    files = []
    with fitz.open(pdf_file) as doc:
        for page_idx, page in enumerate(doc, start=1):
            if page_idx % 2 == 0:
                continue

            pix = page.get_pixmap(dpi=330)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

            # Remove blank page margin
            img = crop_page_margin(img)

            w, h = img.size

            for band in range(3):       # 0 = bottom, 2 = top
                for col in range(3):
                    x0 = int(w * col / 3)
                    x1 = int(w * (col + 1) / 3)
                    y0 = int(h * (2 - band) / 3)
                    y1 = int(h * (3 - band) / 3)

                    cell = img.crop((x0, y0, x1, y1))
                    f = os.path.join(cache_dir, f"card_{tag}_{len(files):04d}.png")
                    cell.save(f)
                    files.append(f)
    return files

def volume_number(s):
    """Pull a 'Volume N' number out of a sheet name or PDF filename."""
    m = re.search(r"Volume\s*(\d+)", str(s), re.IGNORECASE)
    return int(m.group(1)) if m else None

def pair_sheets_with_pdfs(sheets, pdfs):
    """Pair each ODS sheet with its volume PDF.
    Matches by volume number; falls back to ordinal order (1st sheet -> 1st PDF, ...)."""
    pdfs_sorted = sorted(pdfs, key=lambda f: (volume_number(os.path.basename(f)) or 10**9))

    used_files = set()
    out = {}

    # Volume-number match (e.g. sheet 'Volume 2 ...' <-> 'Volume 2 ... Cards.pdf')
    for idx in sorted(sheets):
        name = sheets[idx][0]["SourceSheet"] if sheets[idx] else ""
        vn = volume_number(name)
        if vn is not None:
            for f in pdfs_sorted:
                if f not in used_files and volume_number(os.path.basename(f)) == vn:
                    out[idx] = f
                    used_files.add(f)
                    break

    # Ordinal fallback for unmatched sheets
    for idx in sorted(sheets):
        if idx in out:
            continue
        for f in pdfs_sorted:
            if f not in used_files:
                out[idx] = f
                used_files.add(f)
                break

    return out


# -------- art cache manifest (reuse) --------

MANIFEST_PATH = os.path.join(ART_CACHE, "manifest.json")
MANIFEST_VERSION = 2


def _manifest_read():
    try:
        with open(MANIFEST_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def load_art_map(ods, pdfs):
    """Return art_map (num -> absolute path) if the cache manifest is valid.

    Validation: version, ODS path/mtime/size, PDF set equality + stat match,
    every art PNG exists, count matches. Returns None on any mismatch.
    """
    man = _manifest_read()
    if not man or man.get("version") != MANIFEST_VERSION:
        return None
    ods_info = man.get("ods") or {}
    try:
        st = os.stat(ods)
    except OSError:
        return None
    if os.path.abspath(ods_info.get("path", "")) != os.path.abspath(ods):
        return None
    if ods_info.get("mtime") != st.st_mtime or ods_info.get("size") != st.st_size:
        return None
    pdf_map = man.get("pdfs") or {}
    if sorted(pdf_map.keys()) != sorted(set(os.path.abspath(p) for p in pdfs)):
        return None
    for f, info in pdf_map.items():
        try:
            st = os.stat(f)
        except OSError:
            return None
        if info.get("mtime") != st.st_mtime or info.get("size") != st.st_size:
            return None
    art_raw = man.get("art") or {}
    if man.get("count") != len(art_raw):
        return None
    art_map = {}
    cache_abs = os.path.abspath(ART_CACHE)
    for num, rel in art_raw.items():
        rel = str(rel).replace("\\", os.sep)
        p = rel if os.path.isabs(rel) else os.path.join(ART_CACHE, rel)
        p = os.path.abspath(p)
        if not p.startswith(cache_abs) or not os.path.exists(p):
            return None
        art_map[num] = p
    return art_map


def write_manifest(ods, pdfs, art_map):
    """Write the reuse manifest next to the crops and return True on success."""
    try:
        st_ods = os.stat(ods)
        man = {
            "version": MANIFEST_VERSION,
            "ods": {"path": os.path.abspath(ods), "mtime": st_ods.st_mtime,
                    "size": st_ods.st_size},
            "pdfs": {os.path.abspath(f): {"mtime": os.stat(f).st_mtime,
                                          "size": os.stat(f).st_size} for f in pdfs},
            "art": {num: os.path.relpath(p, ART_CACHE) for num, p in art_map.items()},
            "count": len(art_map),
        }
        os.makedirs(ART_CACHE, exist_ok=True)
        with open(MANIFEST_PATH, "w", encoding="utf-8") as fh:
            json.dump(man, fh)
        return True
    except Exception as e:
        print(f"WARNING: could not write art manifest: {e}")
        return False


# -------- Tabletop Simulator export (formerly build_deck.py) --------

# back URL used everywhere in the example reference
TTS_BACK_URL = ('https://cs3-caches-prod.s3.amazonaws.com/games/'
                'kx74c50ehweva83tph02s7ay1d7tpw7q/caches/'
                'nd7793vt1x8d47zncm334spnrs7z56mf/TTS-_back.png')

# exact reference values from Volume 1 BK1.json / shared stack transform
TTS_DECK_TRANSFORM = {
    'posX': -10.9620886,
    'posY': 8.061351,
    'posZ': 20.3983154,
    'rotX': 2.88449132e-06,
    'rotY': 180.0024,
    'rotZ': 1.00828847e-05,
    'scaleX': 2.17822933,
    'scaleY': 1.0,
    'scaleZ': 2.17822933,
}

TTS_STACK_TRANSFORM = {
    'posX': -19.8372059,
    'posY': 7.38257027,
    'posZ': 4.940393,
    'rotX': -1.06960924e-05,
    'rotY': 269.999725,
    'rotZ': 7.97650046e-06,
    'scaleX': 2.17822933,
    'scaleY': 1.0,
    'scaleZ': 2.17822933,
}


def build_tts_deck(deck_data, deck_name, cards_path, map_path):
    """Build a Tabletop Simulator save from a deck dict.

    deck_data: {"CardNumber": [...], "Qty": [...]}
    deck_name: label used in the TTS deck nickname (e.g. "berserk_deck.json")
    cards_path / map_path: the cards.txt and map.txt data files.

    Returns (tts_save_dict, summary_string). Raises ValueError on bad input.
    """
    cards = deck_data['CardNumber']
    qtys = deck_data['Qty']

    # deckID -> card record from cards.txt
    card_records = {}
    with open(cards_path, 'r', encoding='utf-8') as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip()]
    for ln in lines[1:]:
        parts = [p.strip() for p in ln.split('|')]
        if len(parts) < 3:
            continue
        card_id, guid, face_url = parts[0], parts[1], parts[2]
        card_records[card_id] = {'guid': guid, 'face_url': face_url}

    # card reference -> card record via map.txt
    ref_to_card = {}
    with open(map_path, 'r', encoding='utf-8') as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip()]
    for ln in lines:
        parts = [p.strip() for p in ln.split('|')]
        if len(parts) < 2:
            continue
        filename, ref = parts[0], parts[1]
        deck_id = filename.replace('.png', '').split('-')[0]
        ref_to_card[ref] = card_records.get(deck_id)

    seen_guids = set()

    def fresh_guid():
        while True:
            g = '%06x' % secrets.randbelow(0x1000000)
            if g not in seen_guids:
                seen_guids.add(g)
                return g

    prefix_images = {}
    copies = []  # (card_ref, card_id, qty)
    for ref, qty in zip(cards, qtys):
        record = ref_to_card.get(ref)
        if record is None:
            raise ValueError('No card record for %s' % ref)
        # find card id by matching guid in card_records
        matches = [cid for cid, rec in card_records.items()
                   if rec['guid'] == record['guid'] and rec['face_url'] == record['face_url']]
        if not matches:
            raise ValueError('No numeric card id for %s' % ref)
        card_id = matches[0]
        prefix = card_id[:3]
        if prefix not in prefix_images:
            prefix_images[prefix] = record['face_url']
        copies.append((ref, card_id, qty))

    deck_guid = fresh_guid()
    contained = []
    deck_ids = []
    total = 0
    for ref, card_id, qty in copies:
        for _ in range(qty):
            total += 1
            contained.append({
                'GUID': fresh_guid(),
                'Name': 'Card',
                'Transform': dict(TTS_STACK_TRANSFORM),
                'Nickname': '',
                'Description': '',
                'GMNotes': '',
                'AltLookAngle': {'x': 0.0, 'y': 0.0, 'z': 0.0},
                'ColorDiffuse': {'r': 1.0, 'g': 1.0, 'b': 1.0},
                'LayoutGroupSortIndex': 0,
                'Value': 0,
                'Locked': False,
                'Grid': True,
                'Snap': True,
                'IgnoreFoW': False,
                'MeasureMovement': False,
                'DragSelectable': True,
                'Autoraise': True,
                'Sticky': True,
                'Tooltip': True,
                'GridProjection': False,
                'Hands': True,
                'CardID': int(card_id),
                'SidewaysCard': False,
                'LuaScript': '',
                'LuaScriptState': '',
                'XmlUI': '',
                'ContainedObjects': [],
            })
            deck_ids.append(int(card_id))

    custom_deck = {}
    for prefix in sorted({cid[:3] for _, cid, _ in copies}):
        custom_deck[prefix] = {
            'FaceURL': prefix_images[prefix],
            'BackURL': TTS_BACK_URL,
            'NumWidth': 5,
            'NumHeight': 4,
            'BackIsHidden': True,
            'UniqueBack': False,
            'Type': 0,
        }

    deck = {
        'GUID': deck_guid,
        'Name': 'Deck',
        'Transform': dict(TTS_DECK_TRANSFORM),
        'Nickname': 'Deck / ' + deck_name,
        'Description': '',
        'GMNotes': '',
        'AltLookAngle': {'x': 0.0, 'y': 0.0, 'z': 0.0},
        'ColorDiffuse': {'r': 1.0, 'g': 1.0, 'b': 1.0},
        'LayoutGroupSortIndex': 0,
        'Value': 0,
        'Locked': False,
        'Grid': True,
        'Snap': True,
        'IgnoreFoW': False,
        'MeasureMovement': False,
        'DragSelectable': True,
        'Autoraise': True,
        'Sticky': True,
        'Tooltip': True,
        'GridProjection': False,
        'HideWhenFaceDown': True,
        'Hands': False,
        'SidewaysCard': False,
        'DeckIDs': deck_ids,
        'CustomDeck': custom_deck,
        'LuaScript': '',
        'LuaScriptState': '',
        'XmlUI': '',
        'ContainedObjects': contained,
    }

    out = {
        'SaveName': '',
        'Date': '',
        'VersionNumber': '',
        'GameMode': '',
        'GameType': '',
        'GameComplexity': '',
        'Tags': [],
        'Gravity': 0.5,
        'PlayArea': 0.5,
        'Table': '',
        'Sky': '',
        'Note': '',
        'TabStates': {},
        'LuaScript': '',
        'LuaScriptState': '',
        'XmlUI': '',
        'ObjectStates': [deck],
    }

    summary = 'Wrote %d copies across %d cards, deck GUID %s' % (total, len(copies), deck_guid)
    return out, summary


# ---------------- GUI ----------------


class App(tk.Tk):
    def __init__(self, cards, art):
        super().__init__()
        self.title("Berserk TCG Deck Builder")
        self.geometry("1500x900")
        # start maximized (Windows/macOS: "zoomed"; Linux: "-zoomed")
        try:
            self.state("zoomed")
        except tk.TclError:
            try:
                self.attributes("-zoomed", True)
            except tk.TclError:
                pass

        # ---- themes ----
        self._themes = load_themes(THEMES_DIR)
        for _t in self._themes.values():
            _t["colors"] = {**_BUILTIN_HAWKS, **_t["colors"]}
        if not self._themes:
            self._themes = {
                "hawks": {
                    "name": "hawks",
                    "gap_px": 0,
                    "colors": dict(_BUILTIN_HAWKS),
                    "image": None,
                }
            }
        self._theme_name = self._pick_initial_theme()
        self._colors = self._themes[self._theme_name]["colors"]
        self._gap = self._themes[self._theme_name]["gap_px"]

        self.configure(bg=self._colors["window_bg"])

        # wallpaper canvas: created first so it stays behind all panels
        self.wall = tk.Canvas(self, highlightthickness=0, bd=0,
                             bg=self._colors["window_bg"])
        self.wall.place(x=0, y=0, relwidth=1, relheight=1)
        self._wall_photo = None
        self._wall_after = None
        self._wall_img = None
        self._wall_image_path = None
        self._wall_full = None          # wallpaper scaled/cropped to the window (PIL)
        self._mid_bg_after = None
        self._mid_content_h = 0
        self.wall.bind("<Configure>", lambda e: self._schedule_wall())

        self._set_ttk_styles()

        self._title_labels = []
        self._left_buttons = []
        self._theme_frame = None
        self._theme_label = None
        self._theme_combo = None
        self.clear_btn = None

        self.cards = cards
        self.deck = {}  # CardNumber -> qty
        self._preview_num = ""
        self.selected_num = ""
        self.preview_photo = None
        self._row_refs = {}              # CardNumber -> {"idx", "selected"} for rows drawn on the canvas
        self._row_w = 0                  # canvas width the rows were drawn for
        self._fonts = {
            "title": tkfont.Font(family="Segoe UI", size=10, weight="bold"),
            "cap":   tkfont.Font(family="Segoe UI", size=7,  weight="bold"),
            "val":   tkfont.Font(family="Segoe UI", size=9,  weight="bold"),
            "thumb": tkfont.Font(family="Segoe UI", size=9,  weight="bold"),
        }
        self._render_pending = False
        self._add_btn_photo = None
        self._preview_last_key = None   # (num, w, path) already drawn
        self._shown = []                # cards currently passing the filters

        # map CardNumber -> art file (in order)
        self.art = art
        self.all_art = art
        self._thumbs = {}
        # 3-column layout
        self.grid_rowconfigure(0, weight=1)
        # left column keeps a fixed width; the left panel itself is only as
        # tall as its content so the wallpaper shows below it
        self.grid_columnconfigure(0, weight=0, minsize=420 + 2 * self._gap)
        self.grid_columnconfigure(1, weight=450)
        self.grid_columnconfigure(2, weight=0)
        # FIX: real backgrounds (bg="" means "paint nothing" for a tk.Frame,
        # which leaves garbage/black patches since frames can't be transparent)
        left  = tk.Frame(self, bg=self._colors["panel_bg"], highlightthickness=0); left.grid(row=0, column=0, sticky="new", padx=self._gap, pady=self._gap)
        mid   = tk.Frame(self, bg=self._colors["panel_bg"], highlightthickness=0); mid.grid(row=0, column=1, sticky="nsew", padx=self._gap, pady=self._gap)
        right = ttk.Frame(self); right.grid(row=0, column=2, sticky="nsew", padx=self._gap, pady=self._gap)
        self._left_frame = left
        self._mid_frame = mid
        self._right_frame = right
        mid.grid_propagate(False)
        mid.grid_rowconfigure(1, weight=1)
        right.grid_rowconfigure(1, weight=1)

        self.build_left(left)
        self.build_middle(mid)
        self.build_right(right)

        # Global wheel handler: scrolls whichever canvas the pointer is over.
        # Binding once (instead of per-widget) keeps refresh_right() cheap.
        self.bind_all("<MouseWheel>", self._on_mousewheel)
        self.bind_all("<Button-4>", self._on_btn4)
        self.bind_all("<Button-5>", self._on_btn5)

        self._search_after = None

        if self.cards:
            self.selected_num = self.cards[0]["CardNumber"]
            self.update_preview(self.cards[0]["CardNumber"])

        self.after(50, self.refresh_right)
        self.refresh_middle()
        self.update_count()

        # pre-scale thumbnails in the background so rows load instantly
        threading.Thread(target=_prewarm_thumbs,
                         args=(list(dict.fromkeys(self.all_art.values())),),
                         daemon=True).start()

    # ---- thumbnails ------------------------------------------------------
    def _thumb(self, num, size):
        key = (num, size)
        if key in self._thumbs:
            return self._thumbs[key]
        photo = None
        path = self.all_art.get(num)
        if path and os.path.exists(path):
            try:
                photo = ImageTk.PhotoImage(load_thumb_image(path, size))
            except Exception as e:
                print(f"Warning: could not load thumb for {num}: {e}")
        self._thumbs[key] = photo
        return photo

    def _add_photo(self):
        photo = self._add_btn_photo
        if photo is None:
            img = Image.open(os.path.join(BASE_DIR, "icons", "arrow.png")).convert("RGBA")
            height = 62
            w = 30
            img = img.resize((w, height), LANCZOS)
            arrow_fg = self._colors.get("arrow_fg")
            if arrow_fg:
                solid = Image.new("RGBA", img.size, _hex_rgba(arrow_fg))
                solid.putalpha(img.getchannel("A"))
                img = solid
            photo = self._add_btn_photo = ImageTk.PhotoImage(img)
        return photo

    # ---- theme machinery ------------------------------------------------------
    def _set_ttk_styles(self):
        c = self._colors
        style = ttk.Style()
        style.configure("TFrame", background=c["panel_bg"])
        style.configure("TLabel", background=c["panel_bg"], foreground=c["panel_fg"])
        # text in the search box and the dropdowns is always black
        style.configure("TEntry", fieldbackground=c["input_bg"], foreground="black",
                        insertcolor="black")
        style.configure("TCombobox", fieldbackground=c["input_bg"], background=c["panel_bg"],
                        foreground="black", selectforeground="black",
                        selectbackground=c["input_bg"], arrowcolor="black")
        # readonly/focused states otherwise fall back to the system text color
        style.map("TCombobox",
                  foreground=[("readonly", "black"), ("disabled", "black")],
                  fieldbackground=[("readonly", c["input_bg"])],
                  selectforeground=[("readonly", "black")],
                  selectbackground=[("readonly", c["input_bg"])])
        style.map("TEntry", foreground=[("disabled", "black")])
        # the popup list of each dropdown is a plain Tk listbox
        self.option_add("*TCombobox*Listbox.foreground", "black")
        self.option_add("*TCombobox*Listbox.selectForeground", "black")

    def _schedule_wall(self):
        if self._wall_after is not None:
            try:
                self.after_cancel(self._wall_after)
            except Exception:
                pass
        self._wall_after = self.after(150, self._update_wallpaper)

    def _build_wall_img(self):
        path = self._themes[self._theme_name].get("image")
        if not path:
            self._wall_img = None
            self._wall_image_path = None
            return None
        if self._wall_image_path == path:
            return self._wall_img
        try:
            self._wall_img = Image.open(path).convert("RGB")
        except Exception:
            self._wall_img = None
        self._wall_image_path = path
        return self._wall_img

    def _update_wallpaper(self):
        self._wall_after = None
        c = self._colors
        self.wall.configure(bg=c["window_bg"])
        try:
            w = self.wall.winfo_width()
            h = self.wall.winfo_height()
        except Exception:
            return
        if w < 10 or h < 10:
            return
        img = self._build_wall_img()
        self.wall.delete("wall")
        self._wall_photo = None
        if img is None:
            self._wall_full = None
            self._refresh_mid_bg()
            return
        scale = max(w / img.width, h / img.height)
        new_w = max(1, int(img.width * scale + 0.5))
        new_h = max(1, int(img.height * scale + 0.5))
        target = img.resize((new_w, new_h), LANCZOS)
        crop_x = max(0, (new_w - w) // 2)
        crop_y = max(0, (new_h - h) // 2)
        target = target.crop((crop_x, crop_y, crop_x + w, crop_y + h))
        self._wall_full = target
        self._wall_photo = ImageTk.PhotoImage(target)
        self.wall.create_image(0, 0, anchor="nw", image=self._wall_photo, tags="wall")
        self._refresh_mid_bg()

    def _persist_theme(self):
        try:
            os.makedirs(THEMES_DIR, exist_ok=True)
            with open(THEME_PICK_FILE, "w", encoding="utf-8") as fh:
                fh.write(self._theme_name)
        except Exception:
            pass

    def _pick_initial_theme(self):
        try:
            with open(THEME_PICK_FILE, "r", encoding="utf-8") as fh:
                saved = fh.read().strip()
        except Exception:
            saved = ""
        if saved and saved in self._themes:
            return saved
        return default_theme(self._themes)

    def _clear_combo_highlight(self, e):
        """Drop the text selection and keyboard focus from a dropdown once a
        value has been picked, so it doesn't stay highlighted."""
        cb = e.widget

        def _clear():
            try:
                cb.selection_clear()
                self.focus_set()      # move focus off the dropdown
            except tk.TclError:
                pass
        self.after_idle(_clear)

    def _on_theme_select(self, e=None):
        name = self._theme_combo.get()
        if not name or name == self._theme_name:
            return
        self._theme_name = name
        self._persist_theme()
        self.apply_theme()

    def apply_theme(self):
        theme = self._themes.get(self._theme_name)
        if theme is None:
            self._theme_name = default_theme(self._themes)
            theme = self._themes[self._theme_name]
        self._colors = theme["colors"]
        self._gap = theme["gap_px"]
        c = self._colors

        self.configure(bg=c["window_bg"])
        self._set_ttk_styles()
        self._schedule_wall()

        for frame in (self._left_frame, self._mid_frame, self._right_frame):
            frame.grid_configure(padx=self._gap, pady=self._gap)
        self.grid_columnconfigure(0, minsize=420 + 2 * self._gap)

        # FIX: panels get real backgrounds instead of bg=""
        for frame in (self._left_frame, self._mid_frame):
            frame.configure(bg=c["panel_bg"])

        for lbl in self._title_labels:
            lbl.configure(bg=c["panel_bg"], fg=c["title_fg"])
        for btn in self._left_buttons:
            btn.configure(bg=c["button_bg"], fg=c["button_fg"],
                          activebackground=c["button_active_bg"],
                          activeforeground=c["button_fg"])
        self._link_row.configure(bg=c["panel_bg"])
        self.preview_canvas.configure(bg=c["preview_bg"])
        if self.clear_btn is not None:
            self.clear_btn.configure(bg=c["clear_btn_bg"],
                                     activebackground=c["clear_btn_active_bg"],
                                     fg=c["panel_fg"], activeforeground=c["panel_fg"])
        if self._theme_frame is not None:
            self._theme_frame.configure(bg=c["panel_bg"])
        if self._theme_label is not None:
            self._theme_label.configure(bg=c["panel_bg"], fg=c["panel_fg"])
        self.mid_head.configure(bg=c["window_bg"])
        self.mid_canvas.configure(bg=c["window_bg"])
        self.right_canvas.configure(bg=c["right_canvas_bg"])

        # keep the dropdown in sync
        try:
            self._theme_combo.set(self._theme_name)
        except Exception:
            pass

        # reset cached preview art/arrow so the new colors take effect
        self._preview_last_key = None
        self._add_btn_photo = None
        self._fit_preview_image()

        # redraw the middle panel (header text + deck cards) in the new colors
        self._draw_mid_header()
        self.refresh_middle()

        # re-draw the visible rows with the new colors, keeping scroll position
        try:
            canvas = self.right_canvas
            h = canvas.winfo_height()
            frac = 0.0
            if h > 1 and self._shown:
                content_h = len(self._shown) * ROW_H + RIGHT_SCROLL_PAD
                max_scroll = max(0, content_h - h)
                top = canvas.canvasy(0)
                frac = (top / max_scroll) if max_scroll else 0.0
            canvas.delete("rowitem")
            self._row_refs.clear()
            self._row_w = 0
            try:
                canvas.yview_moveto(frac)
            except Exception:
                pass
            self._render_visible()
        except Exception:
            pass

    # ---- left panel ------------------------------------------------------
    def build_left(self, parent):
        title = tk.Label(parent, text="Deck Manager", font=("Segoe UI", 18, "bold"),
                         bg=self._colors["panel_bg"], fg=self._colors["title_fg"])
        title.pack(pady=(10, 6))
        self._title_labels.append(title)
        for text, cmd in [("Load Deck", self.load_deck),
                         ("Save Deck", self.save_deck),
                         ("Export Decklist", self.export_decklist),
                         ("Export to Tabletop", self.export_to_tabletop),
                         ("Clear Deck", self.clear_deck)]:
            btn = tk.Button(parent, text=text, command=cmd, height=1,
                            bg=self._colors["button_bg"], fg=self._colors["button_fg"],
                            activebackground=self._colors["button_active_bg"],
                            activeforeground=self._colors["button_fg"])
            btn.pack(fill="x", padx=12, pady=3)
            self._left_buttons.append(btn)

        # Join Discord and Credits share one row, split evenly
        row = tk.Frame(parent, bg=self._colors["panel_bg"])
        row.pack(fill="x", padx=12, pady=3)
        self._link_row = row
        for col, (text, cmd) in enumerate([("Join Discord", self.join_discord),
                                           ("Credits", self.show_credits)]):
            btn = tk.Button(row, text=text, command=cmd, height=1,
                            bg=self._colors["button_bg"], fg=self._colors["button_fg"],
                            activebackground=self._colors["button_active_bg"],
                            activeforeground=self._colors["button_fg"])
            btn.grid(row=0, column=col, sticky="ew",
                     padx=(0, 3) if col == 0 else (3, 0))
            row.grid_columnconfigure(col, weight=1, uniform="links")
            self._left_buttons.append(btn)

        # ---- preview: canvas-based area; the image is drawn inside the canvas,
        #      never packed into layout, so it cannot grow/re-scale in a loop ----
        ptitle = tk.Label(parent, text="Card Preview", font=("Segoe UI", 12, "bold"),
                          bg=self._colors["panel_bg"], fg=self._colors["title_fg"])
        ptitle.pack(pady=(8, 2))
        self._title_labels.append(ptitle)
        self.preview_canvas = tk.Canvas(parent, bg=self._colors["preview_bg"], bd=1, relief="solid",
                                        highlightthickness=0, cursor="hand2")
        self.preview_canvas.pack(fill="x", padx=6, pady=(0, 4))

        # re-fit only when the canvas geometry actually changes
        self.preview_canvas.bind("<Configure>", self._on_preview_configure)
        self.preview_canvas.bind("<Button-1>",
                                  lambda e: self.show_fullsize(self._preview_num))

        # ---- theme selector: pinned to the bottom of the left panel ----
        tf = tk.Frame(parent, bg=self._colors["panel_bg"])
        lbl = tk.Label(tf, text="Theme:", font=("Segoe UI", 10, "bold"),
                       bg=self._colors["panel_bg"], fg=self._colors["panel_fg"])
        lbl.pack(side="left", padx=(12, 6), pady=(8, 10))
        self._theme_label = lbl
        self._theme_combo = ttk.Combobox(tf, values=list(self._themes.keys()),
                                        state="readonly", width=16)
        self._theme_combo.pack(side="left", fill="x", expand=True, padx=(0, 12), pady=(8, 10))
        self._theme_combo.set(self._theme_name)
        self._theme_combo.bind("<<ComboboxSelected>>", self._on_theme_select)
        self._theme_combo.bind("<<ComboboxSelected>>", self._clear_combo_highlight, add="+")
        tf.pack(side="bottom", fill="x")
        self._theme_frame = tf

    # ---- preview helpers -------------------------------------------------
    def update_preview(self, num):
        self._preview_num = normalize_number(str(num))
        self._fit_preview_image()

    def _on_preview_configure(self, e):
        self._fit_preview_image()

    def _fit_preview_image(self):
        """Scale the preview image to fit the canvas width and size the grey
        section to fit the image itself (top-aligned).

        The image is drawn on a canvas via create_image (anchored to the top)
        and the canvas is re-sized to match the image, so the section's bottom
        always hugs the image's bottom edge.
        """
        num = self._preview_num
        w = self.preview_canvas.winfo_width()
        if w < 2:
            return  # not mapped yet / zero-size; '<Configure>' will retry

        path = self.art.get(num)

        # nothing changed -> skip redundant re-thumbnail
        key = (num, w, path)
        if key == self._preview_last_key:
            return

        self.preview_canvas.delete("all")
        self.preview_photo = None

        if not (path and os.path.exists(path)):
            self._preview_last_key = key
            self.preview_canvas.config(height=120)
            self.preview_canvas.create_text(
                w // 2, 60, text="No art", fill=self._colors["preview_no_art_fg"],
                font=("Segoe UI", 12, "bold"))
            return

        try:
            with Image.open(path) as im:
                img = im.convert("RGB")
                orig_w, orig_h = img.size
                avail_w = max(1, w - 8)
                scale = avail_w / orig_w
                new_w = avail_w
                new_h = max(1, round(orig_h * scale))
                target = img.resize((new_w, new_h), LANCZOS)
            self._preview_last_key = key
            self.preview_canvas.config(height=new_h + 8)
            photo = ImageTk.PhotoImage(target)
            self.preview_canvas.create_image(w // 2, 4, anchor="n",
                                             image=photo)
            self.preview_photo = photo
        except Exception as e:
            print(f"Warning: preview art failed for {num}: {e}")
            self._preview_last_key = key
            self.preview_canvas.delete("all")
            self.preview_canvas.config(height=120)
            self.preview_canvas.create_text(
                w // 2, 60, text="No art", fill=self._colors["preview_no_art_fg"],
                font=("Segoe UI", 12, "bold"))

    # ---- scroll helpers --------------------------------------------------
    def _canvas_under_pointer(self, widget):
        """Walk up the master chain to find which canvas the pointer is over."""
        w = widget
        while w is not None:
            if w is self.mid_canvas:
                return self.mid_canvas
            if w is self.right_canvas:
                return self.right_canvas
            w = w.master
        return None

    def _clamp_mid_scroll(self):
        """Pin the deck view at the top so the first card can't be scrolled past."""
        try:
            canvas_h = self.mid_canvas.winfo_height()
            if canvas_h <= 1:
                return
            content_h = self._mid_content_h
            if content_h <= canvas_h:
                # deck shorter than the visible area: nothing valid to scroll,
                # park the content at the top (first card)
                self.mid_canvas.yview_moveto(0)
        except Exception:
            pass

    def _scroll_canvas(self, canvas, units):
        canvas.yview_scroll(units, "units")
        if canvas is self.mid_canvas:
            self._clamp_mid_scroll()
        elif canvas is self.right_canvas:
            self._clamp_right_scroll()

    def _on_mousewheel(self, e):
        canvas = self._canvas_under_pointer(e.widget)
        if canvas is None or not e.delta:
            return
        step = max(1, abs(int(e.delta)) // 120)
        self._scroll_canvas(canvas, -step if e.delta > 0 else step)   # INVERTED

    def _on_btn4(self, e):
        canvas = self._canvas_under_pointer(e.widget)
        if canvas is not None:
            self._scroll_canvas(canvas, 1)    # INVERTED

    def _on_btn5(self, e):
        canvas = self._canvas_under_pointer(e.widget)
        if canvas is not None:
            self._scroll_canvas(canvas, -1)   # INVERTED

    # ---- middle panel: current deck ------------------------------------------
    # The whole panel is see-through: no panel/frame background is used. Tk
    # widgets can't be transparent, so the header and the card area are canvases
    # that each draw their own slice of the wallpaper behind the cards.
    def build_middle(self, parent):
        c = self._colors
        self._counter_text = ""
        self.mid_head = tk.Canvas(parent, height=62, highlightthickness=0,
                                  borderwidth=0, bg=c["window_bg"])
        self.mid_head.pack(side="top", fill="x")
        self.mid_head.bind("<Configure>", self._mid_head_configure)

        self.mid_canvas = tk.Canvas(parent, highlightthickness=0, borderwidth=0,
                                    bg=c["window_bg"])
        self.mid_sb = ttk.Scrollbar(parent, orient="vertical",
                                    command=self.mid_canvas.yview)
        self.mid_canvas.configure(yscrollcommand=self._mid_yscroll)
        self.mid_canvas.pack(side="left", fill="both", expand=True)
        self._mid_sb_visible = False
        self.mid_canvas.bind("<Configure>", self._mid_configure)

    def _mid_head_configure(self, e):
        self._draw_mid_header()
        self._schedule_mid_bg()

    def _draw_mid_header(self):
        cv = self.mid_head
        w = cv.winfo_width()
        cv.delete("hdr")
        if w < 2:
            return
        c = self._colors
        # backing panel behind the title/counter so they stay readable
        # flat full-width block, same as the left and right panels (no outline)
        cv.create_rectangle(0, 0, w, cv.winfo_height(), fill=c["panel_bg"],
                            outline="", tags="hdr")
        cv.create_text(w // 2, 24, text="Current Deck", font=("Segoe UI", 14, "bold"),
                       fill=c["title_fg"], tags="hdr")
        cv.create_text(w // 2, 48, text=self._counter_text,
                       font=("Segoe UI", 10, "bold"), fill=c["counter_fg"], tags="hdr")

    def _mid_configure(self, e):
        """Re-grid the cards for the new width (the grid is centered)."""
        if e.width > 1:
            self.refresh_middle()
        self._schedule_mid_bg()

    def _mid_yscroll(self, first, last):
        self.mid_sb.set(first, last)
        try:    # keep the wallpaper slice pinned to the visible area
            cv = self.mid_canvas
            cv.coords("bgimg", cv.canvasx(0), cv.canvasy(0))
        except tk.TclError:
            pass

    def _schedule_mid_bg(self):
        if self._mid_bg_after is not None:
            try:
                self.after_cancel(self._mid_bg_after)
            except Exception:
                pass
        self._mid_bg_after = self.after(60, self._refresh_mid_bg)

    def _refresh_mid_bg(self):
        """Draw the part of the wallpaper that lies behind the header and the
        card area onto those canvases (fake transparency)."""
        self._mid_bg_after = None
        c = self._colors
        full = self._wall_full
        for cv in (self.mid_head, self.mid_canvas):
            try:
                cv.delete("bgimg")
                cv._bg_photo = None
                cv.configure(bg=c["window_bg"])
                if full is None:
                    continue
                w, h = cv.winfo_width(), cv.winfo_height()
                if w < 2 or h < 2:
                    continue
                x = cv.winfo_rootx() - self.wall.winfo_rootx()
                y = cv.winfo_rooty() - self.wall.winfo_rooty()
                photo = ImageTk.PhotoImage(full.crop((x, y, x + w, y + h)))
                cv._bg_photo = photo
                cv.create_image(cv.canvasx(0), cv.canvasy(0), anchor="nw",
                                image=photo, tags="bgimg")
                cv.tag_lower("bgimg")
            except Exception as e:
                print(f"Warning: could not draw deck background: {e}")

    def _update_mid_scrollbar(self):
        """Show the deck scrollbar only when the cards overflow the view."""
        try:
            canvas_h = self.mid_canvas.winfo_height()
            if canvas_h <= 1:
                return
            need = self._mid_content_h > canvas_h
            if need and not self._mid_sb_visible:
                self.mid_sb.pack(side="right", fill="y", before=self.mid_canvas)
                self._mid_sb_visible = True
            elif not need and self._mid_sb_visible:
                self.mid_sb.pack_forget()
                self._mid_sb_visible = False
        except Exception:
            pass

    def refresh_middle(self):
        cv = self.mid_canvas
        colors = self._colors
        w = cv.winfo_width()
        if w > 1:
            self._mid_cols = max(1, (w - 8) // MID_CELL_W)
        cols = getattr(self, "_mid_cols", 3)
        x_off = max(0, (w - cols * MID_CELL_W) // 2) if w > 1 else 0
        tw, th = DECK_THUMB

        cv.configure(cursor="")
        cv.delete("carditem")
        for i, (num, qty) in enumerate(self.deck.items()):
            row, col = divmod(i, cols)
            cx = x_off + col * MID_CELL_W + MID_CELL_W // 2
            y0 = row * MID_CELL_H + 3
            tag = f"card{i}"
            tags = ("carditem", tag)

            thumb = self._thumb(num, DECK_THUMB)
            if thumb:
                cv.create_image(cx, y0 + 2, anchor="n", image=thumb, tags=tags)
            else:
                cv.create_rectangle(cx - tw // 2, y0 + 2, cx + tw // 2, y0 + 2 + th,
                                    fill=colors["thumb_fallback_bg"], outline="",
                                    tags=tags)
                cv.create_text(cx, y0 + 2 + th // 2, text=f"#{num}",
                               fill=colors["thumb_fallback_fg"],
                               font=self._fonts["thumb"], tags=tags)

            # quantity box with - / + buttons: one row, same height and colors
            by = y0 + 2 + th + 14
            cv.create_rectangle(cx - 19, by - 10, cx + 19, by + 10,
                                fill=colors["qty_bg"], outline=colors["qty_fg"],
                                tags=("carditem",))
            cv.create_text(cx, by, text=f"x{qty}", fill=colors["qty_fg"],
                           font=self._fonts["val"], tags=("carditem",))
            self._draw_qty_button(cx - 34, by, "\u2212", f"minus{i}", True,
                                  lambda e, n=num: self.remove_from_deck(n))
            self._draw_qty_button(cx + 34, by, "+", f"plus{i}", self._can_add(num),
                                  lambda e, n=num: self.add_to_deck(n))

            # left click: show in Card Preview; right click: full card art
            cv.tag_bind(tag, "<Button-1>", lambda e, n=num: self._select_card(n))
            full = lambda e, n=num: self.show_fullsize(n)
            if sys.platform == "darwin":    # Mac right click / Control-click
                cv.tag_bind(tag, "<Button-2>", full)
                cv.tag_bind(tag, "<Control-Button-1>", full)
            cv.tag_bind(tag, "<Button-3>", full)
            cv.tag_bind(tag, "<Enter>", lambda e: cv.configure(cursor="hand2"))
            cv.tag_bind(tag, "<Leave>", lambda e: cv.configure(cursor=""))

        rows = (len(self.deck) + cols - 1) // cols
        self._mid_content_h = rows * MID_CELL_H + 6 if rows else 0
        canvas_h = max(cv.winfo_height(), 1)
        cv.configure(scrollregion=(0, 0, max(w, 1), max(self._mid_content_h, canvas_h)))
        self._update_mid_scrollbar()
        self.update_count()
        self._clamp_mid_scroll()

    def _draw_qty_button(self, x, y, label, tag, enabled, command):
        """Draw one small -/+ button on the deck canvas, centred on (x, y)."""
        cv = self.mid_canvas
        colors = self._colors
        # a disabled button gets no click tag, so it has no bindings at all
        tags = ("carditem", tag) if enabled else ("carditem",)
        cv.create_rectangle(x - 11, y - 10, x + 11, y + 10, fill=colors["qty_bg"],
                            outline=colors["qty_fg"], tags=tags)
        # a disabled symbol is dimmed halfway toward the box color
        fg = colors["qty_fg"]
        if not enabled:
            mix = zip(self.winfo_rgb(fg), self.winfo_rgb(colors["qty_bg"]))
            fg = "#" + "".join(f"{(a + b) // 512:02x}" for a, b in mix)
        cv.create_text(x, y, text=label, font=("Segoe UI", 11, "bold"),
                       fill=fg, tags=tags)
        if enabled:
            cv.tag_bind(tag, "<Button-1>", command)
            cv.tag_bind(tag, "<Enter>", lambda e: cv.configure(cursor="hand2"))
            cv.tag_bind(tag, "<Leave>", lambda e: cv.configure(cursor=""))

    # ---- right panel ------------------------------------------------------
    def build_right(self, parent):
        title = tk.Label(parent, text="Available Cards", font=("Segoe UI", 14, "bold"),
                         bg=self._colors["panel_bg"], fg=self._colors["title_fg"])
        title.pack(pady=(10, 4))
        self._title_labels.append(title)

        # ---- responsive filter bar: stretches/wraps instead of overflowing ----
        filt = ttk.Frame(parent)
        filt.pack(fill="x", padx=6, pady=6)
        filt.grid_columnconfigure(1, weight=1)
        filt.grid_columnconfigure(3, weight=1)
        filt.grid_columnconfigure(5, weight=1)

        # row 0: Search + Clear filters button
        ttk.Label(filt, text="Search:").grid(row=0, column=0, sticky="w", padx=(0, 4), pady=2)
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._schedule_refresh())
        ttk.Entry(filt, textvariable=self.search_var).grid(row=0, column=1, columnspan=4, sticky="ew", pady=2)
        self.clear_btn = tk.Button(filt, text="Clear filters", command=self._clear_filters,
                  bg=self._colors["clear_btn_bg"], activebackground=self._colors["clear_btn_active_bg"],
                  fg=self._colors["panel_fg"], activeforeground=self._colors["panel_fg"],
                  highlightthickness=0, borderwidth=2,
                  padx=8, pady=1, font=("Segoe UI", 8))
        self.clear_btn.grid(row=0, column=5, sticky="ew", padx=(4, 0), pady=2)

        # rows 1-2: Color+Volume+Trait, Type+Subtype+Area level
        def _add_combo(label_text, attr, key, row, pair, values=None, height=None):
            lc = pair * 2
            cc = pair * 2 + 1
            ttk.Label(filt, text=label_text).grid(row=row, column=lc, sticky="w", padx=(0, 4), pady=2)
            var = tk.StringVar(value="All")
            vals = values if values is not None else self.unique(key)
            cb = ttk.Combobox(filt, textvariable=var, values=vals, state="readonly",
                              width=12,
                              height=height if height is not None else max(len(vals), 1))
            cb.grid(row=row, column=cc, sticky="ew", pady=2)
            cb.bind("<<ComboboxSelected>>", self._clear_combo_highlight, add="+")
            var.trace_add("write", lambda *_: self.refresh_right())
            setattr(self, attr, var)
            return var

        self.color_var   = _add_combo("Color:", "color_var", "Color", 1, 0)
        self.volume_var  = _add_combo("Volume:", "volume_var", "Volume", 1, 1,
                                      values=VOLUME_OPTIONS)
        self.trait_var   = _add_combo("Trait:", "trait_var", "Trait", 1, 2)
        self.type_var    = _add_combo("Type:", "type_var", "Type", 2, 0)
        self.subtype_var = _add_combo("Subtype:", "subtype_var", "Subtype", 2, 1, height=15)
        self.level_var   = _add_combo("Area level:", "level_var", "Level", 2, 2)
        ttk.Label(filt, text="Sort:").grid(row=3, column=0, sticky="w", padx=(0, 4), pady=2)
        self.sort_var = tk.StringVar(value="Default")
        sort_cb = ttk.Combobox(filt, textvariable=self.sort_var,
                             values=SORT_OPTIONS, state="readonly",
                             height=len(SORT_OPTIONS))
        sort_cb.grid(row=3, column=1, columnspan=5, sticky="ew", pady=2)
        sort_cb.bind("<<ComboboxSelected>>", self._clear_combo_highlight, add="+")
        self.sort_var.trace_add("write", lambda *_: self.refresh_right())

        # ---- scrollable card list (virtualized) ----
        # Only the rows near the viewport exist as widgets. One giant frame
        # taller than ~32767 px stops rendering in Tk, which broke long lists.
        self.right_canvas = tk.Canvas(parent, highlightthickness=0, borderwidth=1,
                                      yscrollincrement=ROW_H // 2,
                                      bg=self._colors["right_canvas_bg"])
        self.right_sb = ttk.Scrollbar(parent, orient="vertical",
                                      command=self.right_canvas.yview)
        self.right_canvas.configure(yscrollcommand=self._right_yscroll)

        self.right_canvas.pack(side="left", fill="both", expand=True, padx=6, pady=6)
        self.right_sb.pack(side="right", fill="y")

        self.right_canvas.bind("<Configure>", self._right_configure)

    def _right_yscroll(self, first, last):
        self.right_sb.set(first, last)
        self._schedule_render()

    def _right_configure(self, e):
        self._update_right_region()
        self._schedule_render()

    def _schedule_render(self):
        """Coalesce bursts of scroll events into one render per idle cycle."""
        if not self._render_pending:
            self._render_pending = True
            self.after_idle(self._do_render)

    def _do_render(self):
        self._render_pending = False
        self._render_visible()

    def _update_right_region(self):
        w = max(1, self.right_canvas.winfo_width())
        self.right_canvas.configure(
            scrollregion=(0, 0, w, len(self._shown) * ROW_H + RIGHT_SCROLL_PAD))

    def _clamp_right_scroll(self):
        """Pin the view at the top when the list is shorter than the view."""
        try:
            if len(self._shown) * ROW_H <= self.right_canvas.winfo_height():
                self.right_canvas.yview_moveto(0)
        except Exception:
            pass

    def _render_visible(self):
        """Draw only the rows inside (or near) the viewport as canvas items."""
        shown = self._shown
        canvas = self.right_canvas
        h = canvas.winfo_height()
        if h <= 1:
            return
        w = max(1, canvas.winfo_width())
        if w != self._row_w:                 # width changed: redraw everything
            canvas.delete("rowitem")
            self._row_refs.clear()
            self._row_w = w
        top = canvas.canvasy(0)
        first = max(0, int(top // ROW_H) - ROW_BUFFER)
        last = min(len(shown), int((top + h) // ROW_H) + ROW_BUFFER + 1)

        wanted = {shown[i]["CardNumber"]: i for i in range(first, last)}
        for num in list(self._row_refs):
            if wanted.get(num) != self._row_refs[num]["idx"]:
                canvas.delete(f"r{self._row_refs.pop(num)['idx']}")
        for num, idx in wanted.items():
            if num not in self._row_refs:
                self._draw_row(shown[idx], idx, w)

    def _draw_rounded_row(self, x0, y0, x1, y1, fill, outline, tags):
        canvas = self.right_canvas
        r = min(8, (y1 - y0) / 2, (x1 - x0) / 2)
        n = 8
        pts = []
        for i in range(n + 1):
            a = -math.pi / 2 + (i / n) * (math.pi / 2)
            pts.append((x1 - r + r * math.cos(a), y0 + r + r * math.sin(a)))
        for i in range(n + 1):
            a = (i / n) * (math.pi / 2)
            pts.append((x1 - r + r * math.cos(a), y1 - r + r * math.sin(a)))
        for i in range(n + 1):
            a = math.pi / 2 + (i / n) * (math.pi / 2)
            pts.append((x0 + r + r * math.cos(a), y1 - r + r * math.sin(a)))
        for i in range(n + 1):
            a = math.pi + (i / n) * (math.pi / 2)
            pts.append((x0 + r + r * math.cos(a), y0 + r + r * math.sin(a)))
        canvas.create_polygon(pts, fill=fill, outline=outline, width=2, tags=tags)

    def _draw_mixed(self, x, y, text, fg, font, icon_h, bg, tags):
        """Draw text with inline <w/>-style icons on the canvas. Returns end x."""
        canvas = self.right_canvas
        for part in _TAG_RE.split(text):
            if not part:
                continue
            if part in TAG_ICONS:
                photo = _icon_photo(part, icon_h, bg=bg)
                if photo is not None:
                    canvas.create_image(x + 1, y, image=photo, anchor="w", tags=tags)
                    x += photo.width() + 2
                    continue
            canvas.create_text(x, y, text=part, anchor="w", fill=fg, font=font, tags=tags)
            x += font.measure(part)
        return x

    def _draw_row(self, c, idx, w):
        canvas = self.right_canvas
        num = c["CardNumber"]
        selected = (num == self.selected_num)
        colors = self._colors
        # only the box itself is tinted when selected; the thumbnail and text
        # always sit on the normal row color
        bg = colors["row_bg"]
        title_fg = colors["row_title_fg"]
        val_fg = colors["row_val_fg"]
        cap_fg = colors["row_cap_fg"]
        f = self._fonts
        y0 = idx * ROW_H + 2
        rh = ROW_H - 4
        cy = y0 + rh // 2
        rt = ("rowitem", f"r{idx}", f"row{idx}")
        at = ("rowitem", f"r{idx}", f"add{idx}")

        if selected:
            # highlight = a colored frame around the box; the inside stays normal
            self._draw_rounded_row(5, y0 + 2, w - 5, y0 + rh - 2,
                                   fill=colors["selected_row_bg"],
                                   outline=colors["selected_title_fg"], tags=rt)
            hl = ROW_HILITE_PX
            self._draw_rounded_row(5 + hl, y0 + 2 + hl, w - 5 - hl, y0 + rh - 2 - hl,
                                   fill=bg, outline="", tags=rt)
        else:
            self._draw_rounded_row(5, y0 + 2, w - 5, y0 + rh - 2, fill=bg,
                                   outline=colors["row_outline"], tags=rt)

        # add button
        photo = self._add_photo()
        bx = 7
        canvas.create_image(bx + 4, cy, image=photo, anchor="w", tags=at)
        x = bx + photo.width() + 8 + 6

        # thumbnail
        small = self._thumb(num, SMALL_THUMB)
        if small:
            canvas.create_image(x, cy, image=small, anchor="w", tags=rt)
        else:
            canvas.create_rectangle(x, cy - 16, x + SMALL_THUMB[0], cy + 16,
                                    fill=colors["thumb_fallback_bg"], outline="", tags=rt)
            canvas.create_text(x + SMALL_THUMB[0] // 2, cy, text=f"#{num}",
                               fill=colors["thumb_fallback_fg"], font=f["thumb"], tags=rt)
        x += SMALL_THUMB[0] + 10

        # title
        self._draw_mixed(x, y0 + 16, c["CardTitle"], title_fg, f["title"], 15, bg, rt)

        # stat cells: caption above value
        values = [("Cost", c.get("Costs", "") or "-"),
                  ("Level", c.get("Level", "") or "-"),
                  ("Range", c.get("Range", "") or "-"),
                  ("P/HP", f"{c.get('Power', '') or '-'} / {c.get('HP', '') or '-'}"),
                  ("Type", c.get("Type", "") or "-")]
        for label, value in values:
            canvas.create_text(x, y0 + 38, text=label, anchor="w", fill=cap_fg,
                               font=f["cap"], tags=rt)
            end = self._draw_mixed(x, y0 + 55, value, val_fg, f["val"], 11, bg, rt)
            x = max(end, x + f["cap"].measure(label)) + 10

        canvas.tag_bind(f"row{idx}", "<Button-1>", lambda e, n=num: self._select_card(n))
        canvas.tag_bind(f"add{idx}", "<Button-1>", lambda e, n=num: self.add_to_deck(n))
        for t in (f"row{idx}", f"add{idx}"):
            canvas.tag_bind(t, "<Enter>", lambda e: canvas.configure(cursor="hand2"))
            canvas.tag_bind(t, "<Leave>", lambda e: canvas.configure(cursor=""))

        self._row_refs[num] = {"idx": idx, "selected": selected}

    def unique(self, key):
        """Return ['All', ...] sorted unique values for a column, as strings."""
        vals = set()
        for c in self.cards:
            v = str(c.get(key, "") or "").strip()
            if not v:
                continue
            if key == "Subtype":
                for part in v.split("/"):
                    part = part.strip()
                    if part:
                        vals.add(part)
            else:
                vals.add(v)
        return ["All"] + sorted(vals, key=lambda s: (len(s), s.lower()))

    def _schedule_refresh(self):
        """Debounce: don't rebuild the card list on every keystroke."""
        if self._search_after is not None:
            self.after_cancel(self._search_after)
        self._search_after = self.after(250, self.refresh_right)

    def refresh_right(self):
        q = self.search_var.get().lower().strip()
        color = self.color_var.get();      color = None if color == "All" else color
        volume = self.volume_var.get();    volume = None if volume == "All" else volume
        ty = self.type_var.get();          ty = None if ty == "All" else ty
        sub = self.subtype_var.get();      sub = None if sub == "All" else sub
        trait = self.trait_var.get();      trait = None if trait == "All" else trait.lower().strip()
        level = self.level_var.get();     level = None if level == "All" else level

        shown = []
        for c in self.cards:
            num = c["CardNumber"]
            title = c.get("CardTitle", "")
            if color and c.get("Color", "") != color: continue
            if ty and c.get("Type", "") != ty: continue
            if sub:
                subs = {p.strip() for p in (c.get("Subtype", "") or "").split("/") if p.strip()}
                if sub not in subs: continue
            if trait and (c.get("Trait", "") or "").strip().lower() != trait: continue
            if level and c.get("Level", "") != level: continue
            if volume and volume_for_card_number(num) != volume: continue
            if q:
                fields = [title, num] + [c.get(f"Ability{i}", "") for i in range(1, 6)]
                if not any(q in f.lower() for f in fields): continue
            shown.append(c)

        # sort (stable "Default" leaves the album order untouched)
        sort = self.sort_var.get()
        if sort == "Alphabetical ascending":
            shown.sort(key=lambda c: c.get("CardTitle", "").lower())
        elif sort == "Alphabetical descending":
            shown.sort(key=lambda c: c.get("CardTitle", "").lower(), reverse=True)
        elif sort == "Cost ascending":
            shown.sort(key=lambda c: c.get("TotalCost", 0.0))
        elif sort == "Cost descending":
            shown.sort(key=lambda c: -c.get("TotalCost", 0.0))
        elif sort == "Power ascending":
            shown.sort(key=lambda c: numeric_value(c.get("Power", "")))
        elif sort == "Power descending":
            shown.sort(key=lambda c: -numeric_value(c.get("Power", "")))
        elif sort == "HP ascending":
            shown.sort(key=lambda c: numeric_value(c.get("HP", "")))
        elif sort == "HP descending":
            shown.sort(key=lambda c: -numeric_value(c.get("HP", "")))
        elif sort == "Area level ascending":
            shown.sort(key=lambda c: numeric_value(c.get("Level", "")))
        elif sort == "Area level descending":
            shown.sort(key=lambda c: -numeric_value(c.get("Level", "")))
        elif sort == "Range ascending":
            shown.sort(key=lambda c: numeric_value(c.get("Range", "")))
        elif sort == "Range descending":
            shown.sort(key=lambda c: -numeric_value(c.get("Range", "")))

        # the list changed: clear drawn rows; the visible ones are redrawn below
        self.right_canvas.delete("rowitem")
        self._row_refs.clear()

        self._shown = shown
        self._update_right_region()
        self.right_canvas.yview_moveto(0)
        self._render_visible()

    # ---- selection helpers --------------------------------------------------
    def _select_card(self, num, e=None):
        self.selected_num = num
        self.update_preview(num)
        self._apply_selection()

    def _apply_selection(self):
        """Redraw only the rows whose selected state changed."""
        shown = self._shown
        w = max(1, self.right_canvas.winfo_width())
        for num, refs in list(self._row_refs.items()):
            sel = (num == self.selected_num)
            if refs["selected"] == sel:
                continue
            idx = refs["idx"]
            self.right_canvas.delete(f"r{idx}")
            self._row_refs.pop(num)
            self._draw_row(shown[idx], idx, w)

    # ---- deck operations ------------------------------------------------------
    def _copy_limit(self, num):
        """Max copies allowed for a card number, or None if unlimited."""
        for c in self.cards:
            if c["CardNumber"] == num:
                if c.get("CardTitle", "").strip().lower() in UNLIMITED_TITLES:
                    return None
                break
        return MAX_COPIES

    def _can_add(self, num):
        limit = self._copy_limit(num)
        return limit is None or self.deck.get(num, 0) < limit

    def add_to_deck(self, num):
        self.selected_num = num
        if not self._can_add(num):
            self.bell()          # already at the copy limit
        else:
            self.deck[num] = self.deck.get(num, 0) + 1
        self.refresh_middle()
        self.update_preview(num)
        self._apply_selection()

    def remove_from_deck(self, num):
        if self.deck.get(num, 0) <= 1:
            self.deck.pop(num, None)
        else:
            self.deck[num] -= 1
        self.refresh_middle()

    def _clear_filters(self):
        """Reset the search box and all filter combos to their default."""
        self.search_var.set("")
        for var in (self.color_var, self.volume_var, self.trait_var,
                    self.type_var, self.subtype_var, self.level_var):
            var.set("All")

    def clear_deck(self):
        if self.deck and not messagebox.askyesno("Clear", "Empty the deck?"):
            return
        self.deck = {}
        self.refresh_middle()

    def update_count(self):
        total = sum(self.deck.values())
        by_num = {c["CardNumber"]: c for c in self.cards}
        char_count = 0
        effect_count = 0
        for num, qty in self.deck.items():
            card = by_num.get(num)
            ty = (card.get("Type", "") or "").strip().lower() if card else ""
            if "character" in ty:
                char_count += qty
            elif "effect" in ty:
                effect_count += qty
        self._counter_text = f"Cards: {total}   Character: {char_count}   Effect: {effect_count}"
        self._draw_mid_header()

    def show_fullsize(self, num):
        self.update_preview(num)

        path = self.art.get(num)
        if not path or not os.path.exists(path):
            messagebox.showinfo("No art", "No art found for this card.")
            return
        img = Image.open(path).convert("RGB")
        disp = img.copy()
        disp.thumbnail((700, 1000), LANCZOS)
        show = ImageTk.PhotoImage(disp)
        win = tk.Toplevel(self)
        win.title(f"Card #{num}")
        win.attributes("-topmost", True)
        lb = tk.Label(win, image=show)
        lb.pack()
        lb.bind("<Button-1>", lambda e: win.destroy())
        win.bind("<Escape>", lambda e: win.destroy())
        win._photo = show  # keep ref alive so it doesn't get garbage-collected

    def join_discord(self):
        try:
            opened = webbrowser.open(DISCORD_URL)
        except webbrowser.Error:
            opened = False
        if not opened:
            messagebox.showinfo("Join Discord",
                                f"Open this link in your browser:\n{DISCORD_URL}")

    def show_credits(self):
        messagebox.showinfo("Credits", CREDITS_TEXT)

    # ---- save / load / export ------------------------------------------------
    def save_deck(self):
        if not self.deck:
            return messagebox.showwarning("Empty", "Deck is empty.")
        try:
            os.makedirs(DECKS_DIR, exist_ok=True)
        except OSError as e:
            print(f"Warning: could not create the decks folder: {e}")
        f = filedialog.asksaveasfilename(defaultextension=".json",
                                         initialdir=DECKS_DIR,
                                         initialfile="berserk_deck.json",
                                         filetypes=[("JSON", "*.json")])
        if not f:
            return
        with open(f, "w") as fh:
            json.dump({"CardNumber": list(self.deck),
                       "Qty": list(self.deck.values())}, fh, indent=2)
        messagebox.showinfo("Saved", f)

    def load_deck(self):
        try:
            os.makedirs(DECKS_DIR, exist_ok=True)
        except OSError as e:
            print(f"Warning: could not create the decks folder: {e}")
        f = filedialog.askopenfilename(initialdir=DECKS_DIR,
                                       filetypes=[("JSON", "*.json")])
        if not f:
            return
        try:
            with open(f) as fh:
                data = json.load(fh)
            nums = data.get("CardNumber", [])
            qtys = data.get("Qty", [])
            deck = {}
            for n, q in zip(nums, qtys):
                n = normalize_number(n)
                q = int(q)
                if q > 0:
                    deck[n] = deck.get(n, 0) + q
            valid = {c["CardNumber"] for c in self.cards}
            unknown = [n for n in deck if n not in valid]
            if unknown:
                messagebox.showwarning("Unknown cards",
                    "These card numbers are not in the data:\n" + ", ".join(unknown))
            deck = {n: q for n, q in deck.items() if n in valid}
            trimmed = []
            for n, q in deck.items():
                limit = self._copy_limit(n)
                if limit is not None and q > limit:
                    deck[n] = limit
                    trimmed.append(n)
            self.deck = deck
            self.refresh_middle()
            if trimmed:
                messagebox.showwarning("Copy limit",
                    f"These cards were reduced to {MAX_COPIES} copies:\n"
                    + ", ".join(trimmed))
        except Exception as e:
            messagebox.showerror("Load error", f"Could not load deck:\n{e}")

    def export_decklist(self):
        if not self.deck:
            return messagebox.showwarning("Empty", "Deck is empty.")
        items = []
        total = 0
        by_num = {c["CardNumber"]: c for c in self.cards}
        for num, qty in self.deck.items():
            card = by_num.get(num)
            title = card["CardTitle"] if card and card["CardTitle"] else num
            items.append((num, title, qty))
            total += qty
        lines = [f"// Decklist - {total} cards", ""]
        for num, title, qty in items:
            lines.append(f"{qty}x  #{num}  {title}")
        f = filedialog.asksaveasfilename(defaultextension=".txt",
                                         initialdir=desktop_dir(),
                                         initialfile="decklist.txt",
                                         filetypes=[("Text", "*.txt")])
        if not f:
            return
        try:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
        except OSError as e:
            messagebox.showerror("Error", f"Could not write decklist:\n{e}")
            return
        messagebox.showinfo("Exported", f)

    def export_to_tabletop(self):
        if not self.deck:
            return messagebox.showwarning("Empty", "Deck is empty.")
        cards_path = os.path.join(TTS_DIR, "cards.txt")
        map_path = os.path.join(TTS_DIR, "map.txt")
        for p in (cards_path, map_path):
            if not os.path.exists(p):
                return messagebox.showerror(
                    "Error", f"{os.path.basename(p)} not found in the 'export to TTS' folder.")
        deck_data = {"CardNumber": list(self.deck),
                     "Qty": list(self.deck.values())}
        try:
            tts_save, summary = build_tts_deck(deck_data, "berserk_deck.json",
                                               cards_path, map_path)
        except Exception as e:
            return messagebox.showerror("Error", f"TTS export failed:\n{e}")
        print(summary)
        f = filedialog.asksaveasfilename(defaultextension=".json",
                                         initialdir=tts_saved_objects_dir(),
                                         initialfile="berserk_deck_tts.json",
                                         filetypes=[("JSON", "*.json")])
        if not f:
            return messagebox.showinfo("Cancelled", "Export cancelled.")
        try:
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(tts_save, fh, indent=2, ensure_ascii=False)
        except OSError as e:
            return messagebox.showerror("Error", f"Could not write the TTS file:\n{e}")
        messagebox.showinfo("Exported", f)

# ---------------- splash screen ----------------

class Splash(tk.Tk):
    """Borderless loading window shown while the card data and art load."""

    def __init__(self):
        super().__init__()
        self.overrideredirect(True)
        bg, fg = "#1d1d1d", "#f0f0f0"
        w, h = 420, 160
        x = (self.winfo_screenwidth() - w) // 2
        y = (self.winfo_screenheight() - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.configure(bg=bg)
        tk.Label(self, text="Berserk TCG Deck Builder", bg=bg, fg=fg,
                 font=("Segoe UI", 18, "bold")).pack(pady=(30, 8))
        self.status = tk.Label(self, text="Starting...", bg=bg, fg=fg,
                               font=("Segoe UI", 10))
        self.status.pack()
        self.bar = ttk.Progressbar(self, mode="indeterminate", length=320)
        self.bar.pack(pady=(14, 0))
        self.bar.start(12)
        self.lift()
        self.update()          # paint right away

    def run(self, work):
        """Run work(report) in a background thread, keeping the splash animated.

        The thread never touches Tk: report() only stores the status text.
        """
        state = {"text": "Starting..."}

        def report(text):
            print(text)
            state["text"] = text

        def target():
            try:
                state["result"] = work(report)
            except BaseException as e:
                state["error"] = e

        thread = threading.Thread(target=target, daemon=True)
        thread.start()

        def poll():
            self.status.configure(text=state["text"])
            if thread.is_alive():
                self.after(100, poll)
            else:
                self.quit()

        poll()
        self.mainloop()
        if "error" in state:
            raise state["error"]
        return state["result"]

    def close(self):
        self.bar.stop()
        self.destroy()


# ---------------- main --------------------

def load_data(ods, report):
    """Load the cards and their art. Returns (cards, art_map)."""
    report("Starting up...")
    _import_heavy()

    report("Loading card data...")
    cards = load_ods(ods)
    print(f"Loaded {len(cards)} cards from {ods}")

    # group cards by ODS sheet (volume), keeping their sorted order
    sheets = {}
    for c in cards:
        sheets.setdefault(c["PageIndex"], []).append(c)

    pdfs = []
    for pattern in PDF_PATTERNS:
        pdfs.extend(glob.glob(pattern))
    pdfs = sorted(set(pdfs),
                  key=lambda f: (volume_number(os.path.basename(f)) or 10**9))
    print("PDFs found:", pdfs if pdfs else "NONE - art will be missing")

    ods_abs = os.path.abspath(ods)
    pdfs_abs = [os.path.abspath(p) for p in pdfs]

    art_map = load_art_map(ods_abs, pdfs_abs)
    if art_map is not None:
        print(f"Using cached art ({len(art_map)} crops)")
    else:
        sheet_pdf = pair_sheets_with_pdfs(sheets, pdfs)

        report("Preparing card art (this can take a few minutes)...")
        _clear_cache(ART_CACHE)

        art_by_sheet = {}
        for sheet_idx, pdf in sheet_pdf.items():
            report(f"Extracting art from {os.path.basename(pdf)}...")
            files = extract_art_for_pdf(pdf, ART_CACHE, tag=f"s{sheet_idx}")
            art_by_sheet[sheet_idx] = files
            print(f"Sheet {sheet_idx} ({pdf}): "
                  f"{len(files)} art crops for {len(sheets[sheet_idx])} cards")

        print(f"Extracted {sum(len(v) for v in art_by_sheet.values())} art crops")

        # assign art to cards WITHIN their volume
        art_map = {}
        for sheet_idx, sheet_cards in sheets.items():
            files = art_by_sheet.get(sheet_idx, [])
            for position, card in enumerate(sheet_cards):
                if position < len(files):
                    art_map[card["CardNumber"]] = files[position]
                else:
                    print(f"WARNING: no art for card {card['CardNumber']} "
                          f"(sheet {sheet_idx}, position {position + 1}/{len(sheet_cards)})")

        write_manifest(ods_abs, pdfs_abs, art_map)
    return cards, art_map


def main():
    import traceback
    splash = None
    try:
        splash = Splash()
        ods = sys.argv[1] if len(sys.argv) > 1 else ODS_PATH
        print("Looking for ODS:", ods)
        if not os.path.exists(ods):
            print("ODS NOT FOUND - try: python -m berserk_deck_builder \"path/to/file.ods\"")
            splash.withdraw()          # don't cover the file dialog
            ods = filedialog.askopenfilename(filetypes=[("OpenDocument", "*.ods")])
            if not ods:
                print("No ODS selected - exiting")
                sys.exit(1)
            splash.deiconify()

        cards, art_map = splash.run(lambda report: load_data(ods, report))

        # the splash must be gone before the main window (a second Tk) is made
        splash.close()
        splash = None
        gc.collect()      # free its Tk objects here, not later in another thread

        app = App(cards, art_map)
        app.mainloop()
    except Exception as e:
        traceback.print_exc()
        try:
            if splash is not None:
                splash.close()
            messagebox.showerror("Error", str(e))
        except Exception:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()
