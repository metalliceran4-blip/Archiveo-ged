# -*- coding: utf-8 -*-
"""Archiveo 13.10 - moteur : chemins, journal, base, OCR + vieux scans, reconnaissance de styles renforcee, conservation legale, mises a jour."""
import re, os, io, sys, json, hashlib, sqlite3, shutil, platform, traceback, zipfile, subprocess, difflib, unicodedata, uuid, time
import urllib.request, urllib.parse, statistics, functools
from datetime import datetime, date, timedelta
from pathlib import Path

APP_NAME = "Archiveo"
APP_VERSION = "13.10"
BUILD_DATE = "2026-12-13"
OCR_LANG = "fra"
KNOWN_THRESHOLD = 0.90     # >= : style reconnu automatiquement
SIMILAR_THRESHOLD = 0.65   # entre les deux : confirmation demandee ; en dessous : nouveau style
GOOD_OCR = 0.50
LOW_OCR = 0.30
SCAN_MODE = "auto"
MAKE_SEARCHABLE = False
CONVERT_FRANCS = True
FRANC_RATE = 6.55957
ARCHIVE_ENHANCED = True   # archiver la version nettoyee + OCR (l'original est conserve dans Data/Originaux)
AI_MODE = "auto"          # auto | ai | tesseract
AI_PRECISION = "standard" # standard | precise | max


def set_strictness(known):
    """Exigence de reconnaissance : known = seuil de reconnaissance automatique (0.70 a 0.95)."""
    global KNOWN_THRESHOLD, SIMILAR_THRESHOLD
    KNOWN_THRESHOLD = float(known)
    SIMILAR_THRESHOLD = max(0.40, KNOWN_THRESHOLD - 0.25)


def app_dir():
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def _writable(p):
    try:
        p.mkdir(parents=True, exist_ok=True)
        t = p / ".w"
        t.write_text("x"); t.unlink()
        return True
    except Exception:
        return False


APP = app_dir()
POINTER_FILE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Archiveo" / "emplacement.json"


def _default_data_dir():
    if _writable(APP / "Data"):
        return APP / "Data"
    d = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Archiveo" / "Data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read_pointer():
    try:
        return json.loads(POINTER_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


DATA_NOTICE = ""   # message affiche au demarrage si l'emplacement choisi est inaccessible
DATA_CUSTOM = False
_wanted = os.environ.get("ARCHIVEO_DATA") or _read_pointer().get("data", "")
if _wanted:
    if _writable(Path(_wanted)):
        DATA = Path(_wanted); DATA_CUSTOM = True
    else:
        DATA = _default_data_dir()
        DATA_NOTICE = (f"Le dossier de données choisi est inaccessible :\n{_wanted}\n\n(disque externe débranché, lecteur réseau absent...). "
                       f"Archiveo utilise temporairement le dossier par défaut :\n{DATA}\n\nRebranchez le disque et relancez Archiveo pour retrouver vos documents, ou changez l'emplacement dans Paramètres.")
else:
    DATA = _default_data_dir()
LOG_DIR_ROOT = APP if _writable(APP) else DATA.parent
LOG_FILE = LOG_DIR_ROOT / "Archiveo.log"
DIRS = {"base": DATA / "Base", "lib": DATA / "Bibliotheque", "config": DATA / "Config", "journaux": DATA / "Journaux",
        "maj": DATA / "Mises_a_jour", "backup": DATA / "Sauvegardes", "ocr": DATA / "tessdata", "tmp": DATA / "Temp", "orig": DATA / "Originaux"}
for _d in DIRS.values():
    _d.mkdir(parents=True, exist_ok=True)


def data_root():
    return DATA


def resource_path(rel):
    return str(Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / rel)


def log(message, level="INFO"):
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] [{level}] {message}"
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > 2_000_000:
            LOG_FILE.replace(DIRS["journaux"] / f"Archiveo_{datetime.now():%Y%m%d_%H%M%S}.log")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def log_exception(where):
    log(f"{where}\n{traceback.format_exc()}", "ERROR")


def fatal_box(title, text):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)
    except Exception:
        print(title, text)


def cleanup_tmp(max_age_h=24):
    now = time.time()
    for p in DIRS["tmp"].glob("*"):
        try:
            if now - p.stat().st_mtime > max_age_h * 3600:
                p.unlink()
        except Exception:
            pass


log("=" * 60)
log(f"{APP_NAME} {APP_VERSION} - demarrage | Python {platform.python_version()} | {platform.platform()}")
log(f"Racine : {APP} | Donnees : {DATA} | Journal : {LOG_FILE}")
cleanup_tmp()

try:
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    log(f"PyMuPDF charge : {getattr(fitz, '__version__', '?')}")
except Exception:
    fitz = None
    log_exception("Impossible de charger PyMuPDF")
try:
    from PIL import Image, ImageFilter
except Exception:
    Image = ImageFilter = None
    log_exception("Impossible de charger Pillow")
try:
    import numpy as np
except Exception:
    np = None
    log("NumPy absent : le nettoyage des vieux scans est desactive.", "WARNING")

OCR_TESSDATA = ""
OCR_URLS = ["https://github.com/tesseract-ocr/tessdata_best/raw/main/fra.traineddata",
            "https://github.com/tesseract-ocr/tessdata_fast/raw/main/fra.traineddata"]


def setup_tesseract():
    global OCR_TESSDATA
    cands = [os.environ.get("TESSDATA_PREFIX", ""), resource_path("assets/tessdata"), str(DIRS["ocr"]), str(APP / "tessdata"),
             r"C:\Program Files\Tesseract-OCR\tessdata", r"C:\Program Files (x86)\Tesseract-OCR\tessdata"]
    for c in cands:
        if c and Path(c, f"{OCR_LANG}.traineddata").exists():
            OCR_TESSDATA = c
            os.environ["TESSDATA_PREFIX"] = c
            log(f"OCR : donnees de langue trouvees dans {c}")
            return True
    log("OCR : fra.traineddata introuvable (telechargement proposable depuis l'application).", "WARNING")
    return False


OCR_READY = setup_tesseract()


def download_ocr_data(progress=None):
    global OCR_READY
    DIRS["ocr"].mkdir(parents=True, exist_ok=True)
    last = None
    for url in OCR_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": f"Archiveo/{APP_VERSION}"})
            buf = bytearray()
            with urllib.request.urlopen(req, timeout=40) as r:
                total = int(r.headers.get("Content-Length") or 0)
                for chunk in iter(lambda: r.read(256 * 1024), b""):
                    buf += chunk
                    if progress and total:
                        progress(int(len(buf) * 100 / total))
            if len(buf) < 500_000:
                raise ValueError(f"fichier trop petit ({len(buf)} octets)")
            tmp = DIRS["ocr"] / "fra.traineddata.part"
            tmp.write_bytes(bytes(buf))
            tmp.replace(DIRS["ocr"] / "fra.traineddata")
            OCR_READY = setup_tesseract()
            log(f"OCR : fra.traineddata telecharge ({len(buf) / 1048576:.1f} Mo) depuis {url}")
            return True
        except Exception as e:
            last = e
            log(f"Telechargement OCR impossible depuis {url} : {e}", "WARNING")
    raise RuntimeError(f"Téléchargement impossible : {last}")


DEFAULT_CATEGORIES = ["Factures", "Fiches de paie", "Contrats", "Banque", "Impôts", "Assurance", "Divers"]
FIELDS = {"logo": "Logo / identité visuelle", "emetteur": "Émetteur / société", "type": "Type de document (titre)",
          "numero": "Numéro (facture, contrat...)", "date": "Date exacte", "periode": "Période (mois / année)",
          "montant": "Valeur finale (total, net à payer)", "client": "Client / destinataire", "siret": "SIRET / SIREN",
          "iban": "IBAN", "autre": "Autre (nom libre)"}
FIELD_COLORS = {"logo": "#e11d48", "emetteur": "#7c3aed", "type": "#0ea5e9", "numero": "#2563eb", "date": "#16a34a",
                "periode": "#0d9488", "montant": "#d97706", "client": "#db2777", "siret": "#0891b2", "iban": "#4b5563", "autre": "#f97316"}
LAYOUTS = {"cat/annee": "Rangement / Année"}      # 13.5 : classement par date uniquement (plus de dossiers par mois ni par emetteur)
DEFAULT_LAYOUT = "cat/annee"
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MONTH_ALIASES = {"fevrier": 2, "aout": 8, "decembre": 12}
BASE_KEYS = ("emetteur", "numero", "montant", "date", "periode", "type")


def clean(t):
    return re.sub(r"\s+", " ", t or "").strip()


def fold(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("’", "'").replace("'", " ")).lower()
    return re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c)))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def safe_name(s, n=60):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", s or "")
    return clean(s)[:n].strip(" .") or "document"


_DIGIT_FIX = str.maketrans("OoQDlI|SBZ", "0000111582")


def normalize_ocr_numbers(text):
    def fix(m):
        s = m.group(0)
        return s.translate(_DIGIT_FIX) if sum(c.isdigit() for c in s) >= 2 else s
    t = re.sub(r"(?<![\w])[0-9OoIl|SBZ]{1,2}[/.\-][0-9OoIl|SBZ]{1,2}[/.\-][0-9OoIl|SBZ]{2,4}(?![\w])", fix, text or "")
    t = re.sub(r"(?<![\w])[0-9OoIlSB][0-9OoIlSB ]{0,10}[,.][0-9OoIlSB]{2}(?![\w])", fix, t)
    return t


def _yy(y):
    y = int(y)
    return y if y >= 100 else (1900 + y if y >= 40 else 2000 + y)


def parse_date(text):
    t = clean(text).lower()
    m = re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b", t)
    if m:
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}", f"{y:04d}", f"{mo:02d}"
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t)
    if m and 1 <= int(m[2]) <= 12:
        return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}", m[1], f"{int(m[2]):02d}"
    names = "|".join(MONTHS_FR + list(MONTH_ALIASES))
    mo_of = lambda s: MONTH_ALIASES.get(s) or MONTHS_FR.index(s) + 1
    m = re.search(rf"\b(\d{{1,2}})(?:er)?\s+({names})\s+(\d{{4}})\b", t)
    if m:
        mo = mo_of(m[2]); return f"{int(m[3]):04d}-{mo:02d}-{int(m[1]):02d}", m[3], f"{mo:02d}"
    m = re.search(rf"\b(\d{{1,2}})(?:er)?\s+({names})\s+(\d{{2}})\b", t)
    if m:
        y = _yy(m[3]); mo = mo_of(m[2]); return f"{y:04d}-{mo:02d}-{int(m[1]):02d}", f"{y:04d}", f"{mo:02d}"
    m = re.search(rf"\b({names})\s+(\d{{4}})\b", t)
    if m:
        return "", m[2], f"{mo_of(m[1]):02d}"
    m = re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})\b", t)
    if m and 1 <= int(m[2]) <= 12 and 1 <= int(m[1]) <= 31:
        y = _yy(m[3]); return f"{y:04d}-{int(m[2]):02d}-{int(m[1]):02d}", f"{y:04d}", f"{int(m[2]):02d}"
    m = re.search(r"\b(\d{1,2})[/.\-](\d{4})\b", t)
    if m and 1 <= int(m[1]) <= 12:
        return "", m[2], f"{int(m[1]):02d}"
    return "", "", ""


def parse_amount(text):
    m = re.search(r"-?\d[\d \u00a0.]*[,.]\d{2}|-?\d[\d \u00a0]*", clean(text))
    return m.group(0).replace("\u00a0", " ").strip() if m else ""


def convert_francs(context, amount):
    if not CONVERT_FRANCS or not amount:
        return amount
    if re.search(r"(?i)€|\beur(os?)?\b", context):
        return amount
    if re.search(r"(?i)\b(frf|francs?|ff)\b|\d\s?F\b", context):
        try:
            v = float(amount.replace(" ", "").replace(",", "."))
            return f"{v / FRANC_RATE:.2f}".replace(".", ",") + f" € (soit {amount} F)"
        except ValueError:
            return amount
    return amount


def fuzzy_issuer(name, known):
    if not name or not known:
        return name
    low = {k.lower(): k for k in known if k}
    m = difflib.get_close_matches(name.lower(), list(low), n=1, cutoff=0.82)
    return low[m[0]] if m else name


def norm_rect(page, z):
    r = page.rect
    return fitz.Rect(r.x0 + z["x0"] * r.width, r.y0 + z["y0"] * r.height, r.x0 + z["x1"] * r.width, r.y0 + z["y1"] * r.height)


def logo_hash(page, rect):
    pix = page.get_pixmap(clip=rect, dpi=100, colorspace=fitz.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples).resize((17, 16))
    px = list(img.getdata())
    return "".join("1" if px[y * 17 + x] > px[y * 17 + x + 1] else "0" for y in range(16) for x in range(16))


def page_hash(page):
    return logo_hash(page, page.rect)


def hash_similarity(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    return 1 - sum(x != y for x, y in zip(a, b)) / len(a)


def crop_png(page, rect):
    return page.get_pixmap(clip=rect, dpi=150).tobytes("png")


# ================================================================== MODE VIEUX SCANS
_STOP = set("le la les de des du et en un une pour par sur que est au aux dans avec ce se qui ne pas vous votre nous il elle ou son sa ses plus total montant date facture compte mois annee numero".split())


def text_quality(text):
    t = fold(text)
    toks = re.findall(r"[a-z]{2,}", t)
    if len(toks) < 5:
        return 0.0
    valid = sum(1 for w in toks if re.search(r"[aeiouy]", w) and not re.search(r"(.)\1\1", w) and len(w) <= 18)
    stop = sum(1 for w in toks if w in _STOP)
    junk = len(re.findall(r"[^\w\s.,;:!?'\"()\-/€%°+=&@#*]", text)) / max(1, len(text))
    score = 0.5 * valid / len(toks) + 0.5 * min(1.0, (stop / len(toks)) / 0.15) - min(0.3, junk * 3)
    return max(0.0, min(1.0, score))


def render_gray(page, dpi=300):
    r = page.rect
    px = (r.width * dpi / 72) * (r.height * dpi / 72)
    if px > 40e6:
        dpi = int(dpi * (40e6 / px) ** 0.5)
    pix = page.get_pixmap(dpi=int(round(dpi)), colorspace=fitz.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def is_blank(gray):
    if np is None:
        return False
    return float(np.asarray(gray.resize((200, 280))).std()) < 6.0


def estimate_skew(arr):
    h, w = arr.shape
    s = 800.0 / max(h, w)
    small = np.asarray(Image.fromarray(arr.astype("uint8")).resize((max(1, int(w * s)), max(1, int(h * s)))))
    fg = small < small.mean() * 0.8
    if fg.mean() < 0.004:
        return 0.0
    im = Image.fromarray((fg * 255).astype("uint8"))

    def score(a):
        prof = np.asarray(im.rotate(a, resample=Image.NEAREST, fillcolor=0)).sum(axis=1) / 255.0
        return float(np.sum(np.diff(prof) ** 2))
    coarse = max(np.arange(-10.0, 10.01, 1.0), key=score)
    return float(max(np.arange(coarse - 1.0, coarse + 1.01, 0.25), key=score))


def sauvola(a, window=15, k=0.2, R=128.0):
    h, w = a.shape
    half = Image.fromarray(a.astype("float32"), mode="F").resize((max(1, w // 2), max(1, h // 2)), Image.BILINEAR)
    hh = np.asarray(half, dtype=np.float64)
    p = window // 2
    ap = np.pad(hh, p, mode="reflect")
    I = np.zeros((ap.shape[0] + 1, ap.shape[1] + 1)); I2 = np.zeros_like(I)
    I[1:, 1:] = ap.cumsum(0).cumsum(1); I2[1:, 1:] = (ap * ap).cumsum(0).cumsum(1)
    H, W = hh.shape

    def box(M):
        return M[window:window + H, window:window + W] - M[0:H, window:window + W] - M[window:window + H, 0:W] + M[0:H, 0:W]
    n = float(window * window)
    mean = box(I) / n
    std = np.sqrt(np.maximum(box(I2) / n - mean ** 2, 0))
    up = lambda m: np.asarray(Image.fromarray(m.astype("float32"), mode="F").resize((w, h), Image.BILINEAR))
    mean_f, std_f = up(mean), up(std)
    thr = mean_f * (1 + k * (std_f / R - 1))
    return np.where(a > thr, 255, 0).astype("uint8")


def enhance(gray, binarize=False, angle=None):
    if np is None or Image is None:
        return gray, 0.0
    w, h = gray.size
    a = np.asarray(gray, dtype=np.float32)
    small = gray.resize((max(1, w // 8), max(1, h // 8)), Image.BILINEAR).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(3))
    bg = np.maximum(np.asarray(small.resize((w, h), Image.BILINEAR), dtype=np.float32), 1.0)
    norm = np.clip(a / bg * 255.0, 0, 255)
    lo, hi = np.percentile(norm, (1, 99))
    if hi - lo < 10:
        return gray, 0.0
    st = np.clip((norm - lo) / (hi - lo) * 255.0, 0, 255)
    if angle is None:
        angle = estimate_skew(st)
    img = Image.fromarray(st.astype("uint8"))
    if abs(angle) >= 0.3:
        img = img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=255)
    if binarize:
        b = sauvola(np.asarray(img, dtype=np.float32))
        img = Image.fromarray(b).filter(ImageFilter.MedianFilter(3))
        bw, bh = img.size
        m = int(min(bw, bh) * 0.015)
        if m:
            arr = np.array(img)
            for sl in (arr[:m, :], arr[-m:, :], arr[:, :m], arr[:, -m:]):
                if sl.mean() < 90:
                    sl[:] = 255
            img = Image.fromarray(arr)
    return img, float(angle)


# ---------------------------------------------------------------- moteurs OCR : IA (RapidOCR) + Tesseract
_AI = {"engine": None, "failed": False, "error": "", "label": ""}


def ai_installed():
    try:
        import importlib.util as u
        return u.find_spec("rapidocr") is not None and u.find_spec("onnxruntime") is not None
    except Exception:
        return False


def reset_ai():
    _AI.update(engine=None, failed=False, error="", label="")


def _ai_attempts():
    """Configurations RapidOCR a essayer, de la plus precise a la plus sure. Les noms absents de la version installee sont ignores."""
    out = []
    try:
        import rapidocr as R
    except Exception:
        return [("modèle par défaut", None)]

    def cfg(label, **kv):
        try:
            params = {}
            for key, (enum, member) in kv.items():
                params[key] = getattr(getattr(R, enum), member)
            out.append((label, params))
        except Exception:
            pass
    if AI_PRECISION == "max":
        cfg("PP-OCRv6 multilingue (maximale)", **{"Det.ocr_version": ("OCRVersion", "PPOCRV6"), "Det.lang_type": ("LangDet", "MULTI"), "Det.model_type": ("ModelType", "MEDIUM"),
                                                  "Rec.ocr_version": ("OCRVersion", "PPOCRV6"), "Rec.lang_type": ("LangRec", "MULTI"), "Rec.model_type": ("ModelType", "MEDIUM")})
    if AI_PRECISION in ("max", "precise"):
        cfg("PP-OCRv5 latin, détection précise (serveur)", **{"Det.ocr_version": ("OCRVersion", "PPOCRV5"), "Det.model_type": ("ModelType", "SERVER"),
                                                              "Rec.lang_type": ("LangRec", "LATIN"), "Rec.model_type": ("ModelType", "MOBILE"), "Rec.ocr_version": ("OCRVersion", "PPOCRV5")})
    cfg("PP-OCRv5 latin (français)", **{"Rec.lang_type": ("LangRec", "LATIN"), "Rec.model_type": ("ModelType", "MOBILE"), "Rec.ocr_version": ("OCRVersion", "PPOCRV5")})
    out.append(("modèle par défaut", None))
    return out


def get_ai_engine():
    """Charge (une seule fois) le moteur OCR a base d'IA : RapidOCR + modeles PP-OCR (ONNX Runtime). Precision reglable."""
    if _AI["engine"] is not None:
        return _AI["engine"]
    if _AI["failed"] or not ai_installed():
        return None
    try:
        from rapidocr import RapidOCR
    except Exception as e:
        _AI.update(failed=True, error=str(e)); log_exception("IA : import de rapidocr impossible")
        return None
    for label, params in _ai_attempts():
        try:
            eng = RapidOCR(params=params) if params else RapidOCR()
            _AI.update(engine=eng, label=label, error="")
            log(f"IA : moteur OCR charge ({label}) [precision demandee : {AI_PRECISION}]")
            return eng
        except Exception as e:
            _AI["error"] = str(e)
            log(f"IA : {label} impossible : {e}", "WARNING")
    _AI["failed"] = True
    return None


def pick_engine():
    if AI_MODE in ("auto", "ai") and get_ai_engine() is not None:
        return "ai"
    return "tesseract" if OCR_READY else None


def ocr_possible():
    return pick_engine() is not None


def ocr_engine_label():
    e = pick_engine()
    return f"IA - {_AI['label']}" if e == "ai" else ("Tesseract (français)" if e else "aucun moteur disponible")


def _ai_items(img, dpi):
    res = get_ai_engine()(np.asarray(img.convert("RGB")))
    txts, boxes = getattr(res, "txts", None), getattr(res, "boxes", None)
    if txts is None or boxes is None:
        return []
    k = 72.0 / dpi
    items = []
    for t, b in zip(txts, boxes):
        xs = [float(p[0]) for p in b]; ys = [float(p[1]) for p in b]
        items.append((str(t), (min(xs) * k, min(ys) * k, max(xs) * k, max(ys) * k)))
    return items


def _tess_items(img, dpi):
    buf = io.BytesIO()
    img.save(buf, "PNG", dpi=(dpi, dpi))
    pix = fitz.Pixmap(buf.getvalue())
    try:
        pix.set_dpi(dpi, dpi)
    except Exception:
        pass
    d = fitz.open("pdf", pix.pdfocr_tobytes(language=OCR_LANG, tessdata=OCR_TESSDATA))
    pg = d[0]
    kx = (img.width * 72.0 / dpi) / pg.rect.width
    items = [(w[4], (w[0] * kx, w[1] * kx, w[2] * kx, w[3] * kx)) for w in pg.get_text("words")]
    text = pg.get_text() or ""
    d.close()
    return items, text


def ocr_pack(img, method, dpi=300, bw=False):
    """OCR d'une image -> {img, items[(texte,(x0,y0,x1,y1) en points)], text, score, method, pdf(None tant que non finalise)}."""
    eng = pick_engine()
    if eng is None:
        raise RuntimeError("Aucun moteur OCR disponible")
    items = text = None
    if eng == "ai":
        try:
            items = _ai_items(img, dpi)
            text = "\n".join(t for t, _ in items)
        except Exception:
            log_exception("OCR IA : echec, bascule sur Tesseract")
            items = None
            eng = "tesseract"
    if items is None:
        if not OCR_READY:
            raise RuntimeError("Aucun moteur OCR disponible")
        items, text = _tess_items(img, dpi)
    return {"img": img, "items": items, "dpi": dpi, "bw": bw, "text": text, "score": text_quality(text), "method": method, "pdf": None, "engine": eng}


def _invisible_text(page, items):
    for text, (x0, y0, x1, y1) in items:
        text = (text or "").strip()
        h = y1 - y0
        if not text or h < 1:
            continue
        fs = max(2.0, min(h * 0.85, 60.0))
        try:
            tl = fitz.get_text_length(text, fontname="helv", fontsize=fs)
        except Exception:
            tl = 0
        if tl > (x1 - x0) > 0:
            fs = max(2.0, fs * (x1 - x0) / tl)
        pt = fitz.Point(x0, y1 - h * 0.2)
        try:
            page.insert_text(pt, text, fontsize=fs, fontname="helv", render_mode=3)
        except Exception:
            try:
                page.insert_text(pt, text.encode("latin-1", "replace").decode("latin-1"), fontsize=fs, fontname="helv", render_mode=3)
            except Exception:
                pass


def make_searchable_pdf(img, items, dpi=300, quality=85, bw=False):
    """PDF 1 page : image compressee (JPEG, ou PNG 1 bit pour le noir et blanc) + texte OCR invisible (recherche, copie)."""
    page_doc = fitz.open()
    page = page_doc.new_page(width=img.width * 72.0 / dpi, height=img.height * 72.0 / dpi)
    buf = io.BytesIO()
    if bw:
        img.convert("L").point(lambda v: 255 if v > 127 else 0, "1").save(buf, "PNG", optimize=True)
    else:
        im = img if img.mode in ("L", "RGB") else img.convert("RGB")
        im.save(buf, "JPEG", quality=int(quality), optimize=True, dpi=(dpi, dpi))
    page.insert_image(page.rect, stream=buf.getvalue())
    _invisible_text(page, items)
    data = page_doc.tobytes(deflate=True, garbage=3)
    page_doc.close()
    return data


def finalize_pdf(c, quality=82):
    if c.get("pdf") is None and c.get("img") is not None:
        c["pdf"] = make_searchable_pdf(c["img"], c["items"], c["dpi"], quality, c.get("bw", False))
    return c


def best_orientation(gray, base_score):
    small = gray.resize((max(1, gray.width // 2), max(1, gray.height // 2)))
    best_k, best_s = 0, base_score + 0.12
    for k in (90, 180, 270):
        try:
            s = ocr_pack(small.rotate(k, expand=True, fillcolor=255), "", 150)["score"]
        except Exception:
            continue
        if s > best_s:
            best_k, best_s = k, s
    return best_k


def scan_page(page, mode=None):
    """Lit une page scannee : brut -> nettoye -> noir et blanc, garde le meilleur. En mode 'embelli' (archivage), la
    version nettoyee est preferee. Retourne un dict avec text, score, method, pdf (PDF consultable)."""
    mode = mode or SCAN_MODE
    gray = render_gray(page)
    if is_blank(gray):
        return {"text": "", "pdf": None, "score": 1.0, "method": "page vide", "angle": 0.0, "rot": 0}
    raw = ocr_pack(gray, "brut")
    raw.update(angle=0.0, rot=0)
    beauty = ARCHIVE_ENHANCED and mode != "never" and np is not None
    if mode == "never" or np is None or (mode == "auto" and raw["score"] >= GOOD_OCR and not beauty):
        return finalize_pdf(raw)
    rot, base = 0, gray
    if raw["score"] < 0.30:
        rot = best_orientation(gray, raw["score"])
        if rot:
            base = gray.rotate(rot, expand=True, fillcolor=255)
    cands = [] if rot else [raw]
    img1, angle = enhance(base, binarize=False)
    c1 = ocr_pack(img1, "nettoyé")
    c1.update(angle=angle, rot=rot)
    cands.append(c1)
    if c1["score"] < GOOD_OCR:
        img2, _ = enhance(base, binarize=True, angle=angle)
        c2 = ocr_pack(img2, "nettoyé + noir et blanc", bw=True)
        c2.update(angle=angle, rot=rot)
        cands.append(c2)
    best = max(cands, key=lambda c: c["score"] + (0.08 if beauty and c is not raw else 0.0))
    parts = [best["method"]]
    if best["rot"]:
        parts.append(f"pivoté {best['rot']}°")
    if abs(best["angle"]) >= 0.3 and best["method"] != "brut":
        parts.append(f"redressé {best['angle']:.1f}°")
    parts.append("moteur " + ("IA" if best.get("engine") == "ai" else "Tesseract"))
    best["method"] = ", ".join(parts)
    return finalize_pdf(best)


def _image_cover(page):
    try:
        area = sum(fitz.Rect(i["bbox"]).get_area() for i in page.get_image_info())
        return area / max(1.0, page.rect.get_area())
    except Exception:
        return 0.0


def needs_ocr(page):
    t = page.get_text("text") or ""
    n = len(clean(t).split())
    if n < 5:
        return True
    return n >= 5 and _image_cover(page) >= 0.6 and text_quality(t) < 0.20


def read_document(doc):
    texts, infos, scores, pdfs = [], [], [], []
    scanned = False
    for i, page in enumerate(doc):
        if needs_ocr(page) and ocr_possible():
            try:
                r = scan_page(page)
                texts.append(r["text"]); pdfs.append(r["pdf"]); scores.append(r["score"]); scanned = True
                infos.append(f"p.{i + 1} : {r['method']} (qualité {r['score']:.0%})")
                continue
            except Exception:
                log_exception(f"OCR page {i + 1}")
        texts.append(page.get_text("text") or ""); pdfs.append(None)
    work_path = ""
    if scanned and any(pdfs):
        try:
            work = fitz.open()
            for i, pdf in enumerate(pdfs):
                if pdf:
                    d = fitz.open("pdf", pdf); work.insert_pdf(d); d.close()
                else:
                    work.insert_pdf(doc, from_page=i, to_page=i)
            work_path = str(DIRS["tmp"] / f"work_{uuid.uuid4().hex[:10]}.pdf")
            work.save(work_path, deflate=True, garbage=3)
            work.close()
        except Exception:
            log_exception("Creation du PDF nettoye")
            work_path = ""
    text = "\n".join(texts)
    if scanned:
        text = normalize_ocr_numbers(text)
    return {"text": text, "ocr": scanned, "score": (sum(scores) / len(scores)) if scores else 1.0,
            "info": " | ".join(infos), "work_path": work_path}


READ_CACHE = {}


def working_copy(path):
    try:
        doc = fitz.open(path)
        if SCAN_MODE != "never" and needs_ocr(doc[0]) and ocr_possible():
            r = scan_page(doc[0])
            if r["pdf"]:
                p = DIRS["tmp"] / f"work_{uuid.uuid4().hex[:10]}.pdf"
                p.write_bytes(r["pdf"])
                return str(p)
    except Exception:
        log_exception("working_copy")
    return str(path)


def reprocess_pdf(path):
    doc = fitz.open(path)
    r = read_document(doc)
    doc.close()
    return r


# ================================================================== SIGNATURE DE STYLE (etiquettes fixes + position)
def label_signature(page, max_tokens=160):
    """Mots 'etiquettes' de la page (sans chiffres) avec leur position relative : [[mot, x, y], ...]."""
    W, H = page.rect.width, page.rect.height
    seen, out = set(), []
    for w in page.get_text("words"):
        tok = re.sub(r"[^a-z]", "", fold(w[4]))
        if len(tok) < 3 or tok in seen or tok in _STOP:
            continue
        seen.add(tok)
        out.append([tok, round(((w[0] + w[2]) / 2) / W, 3), round(((w[1] + w[3]) / 2) / H, 3)])
        if len(out) >= max_tokens:
            break
    return out


def _occurrences(page):
    W, H = page.rect.width, page.rect.height
    occ = {}
    for w in page.get_text("words")[:2500]:
        tok = re.sub(r"[^a-z]", "", fold(w[4]))
        if len(tok) >= 3:
            occ.setdefault(tok, []).append((((w[0] + w[2]) / 2) / W, ((w[1] + w[3]) / 2) / H))
    return occ


def _pos_hit(positions, x, y, tx=0.06, ty=0.045):
    return any(abs(px - x) <= tx and abs(py - y) <= ty for px, py in positions)


def score_labels(sig, page):
    """(part des etiquettes au meme endroit, part des etiquettes presentes ailleurs ou ici)."""
    if not sig:
        return 0.0, 0.0
    occ = _occurrences(page)
    pos = txt = 0
    for tok, x, y in sig:
        p = occ.get(tok)
        if p:
            txt += 1
            if _pos_hit(p, x, y):
                pos += 1
    n = float(len(sig))
    return pos / n, txt / n


def merge_signature(old_sig, page):
    """Ne garde que les etiquettes de l'ancienne signature retrouvees au meme endroit sur ce document :
    le contenu variable (noms, adresses, montants) disparait, l'identite du style se precise."""
    occ = _occurrences(page)
    kept = [t for t in old_sig if t[0] in occ and _pos_hit(occ[t[0]], t[1], t[2])]
    return kept if len(kept) >= max(12, int(0.4 * len(old_sig))) else old_sig


def zone_text(page, rect):
    t = (page.get_text("text", clip=rect) or "").strip()
    if t:
        return clean(t), False
    if Image is not None and pick_engine() == "ai":
        try:
            from PIL import ImageOps
            pix = page.get_pixmap(dpi=300, clip=rect, colorspace=fitz.csGRAY)
            img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            if np is not None and float(np.asarray(img).std()) < 6.0:
                return "", False          # zone vide
            img = ImageOps.expand(ImageOps.autocontrast(img.resize((img.width * 2, img.height * 2), Image.LANCZOS), cutoff=2), border=30, fill=255)
            txt = (ocr_pack(img, "zone", 600)["text"] or "").strip()
            if txt:
                return clean(txt), True
        except Exception:
            log_exception("OCR IA d'une zone")
    if not OCR_READY:
        return "", False
    try:
        pix = page.get_pixmap(clip=rect, dpi=300)
        d = fitz.open("pdf", pix.pdfocr_tobytes(language=OCR_LANG, tessdata=OCR_TESSDATA))
        return clean(d[0].get_text()), True
    except Exception as e:
        log(f"OCR de zone impossible : {e}", "WARNING")
        return "", False


AMOUNT_TYPES = ("Facture", "Avoir", "Devis", "Relevé bancaire", "Fiche de paie", "Quittance", "Taxe foncière", "Avis d'imposition", "Assurance", "Contrat")


# ----- vieux scans : seconde lecture ciblee des lignes de date, de valeur finale et de client (zoom x2, contraste, noir et blanc)
def _field_lines(page, kinds=("date",), per_kind=6):
    """Lignes du calque texte qui ressemblent a une date, a une valeur finale ou a un client : [(score, rect)]."""
    words = page.get_text("words") or []
    lines = {}
    for w in words[:4000]:
        lines.setdefault((w[5], w[6]), []).append(w)
    H = max(1.0, page.rect.y1 - page.rect.y0)
    found = {k: [] for k in kinds}
    for ws in list(lines.values())[:400]:
        ws = sorted(ws, key=lambda w: w[0])
        raw = " ".join(w[4] for w in ws)
        f = _fold_keep(raw)
        dig = sum(ch.isdigit() for ch in f)
        x0, y0 = min(w[0] for w in ws), min(w[1] for w in ws)
        x1, y1 = max(w[2] for w in ws), max(w[3] for w in ws)
        h = max(4.0, y1 - y0)
        rect = (x0 - 14, y0 - 0.45 * h, x1 + 14, y1 + 0.45 * h)
        if "date" in found:
            sep = bool(re.search(r"(?<![\d/.\-,])[0-9oils]{1,2} ?([/.\-,]) ?[0-9oils]{1,2} ?\1 ?[0-9oils']{2,4}(?![\d/.\-,]\d)", f)) or bool(re.search(r"(?<!\d)\d{2}[li|]\d{2}[li|]\d{4}(?!\d)", f))
            month = any(_month_from_token(tok) for tok in re.findall(r"[a-z0-9|]{3,10}", f))
            lab = bool(re.search(r"\bdate\b|\bfait\b|\bemis|\betabli|\bedite|\bdu\b|\ble\b", f))
            sc = (3 if month and dig >= 1 else 0) + (2 if dig >= 3 and sep else 0) + (1 if lab and dig >= 1 else 0)
            if sc >= 2:
                found["date"].append((sc, rect))
        if "amount" in found:
            key = any(rx.search(f) for rx, _ in _AMT_KEYS) or bool(re.search(r"\bnet\b|\bpayer\b|\bregler\b|\bttc\b|\bsolde\b|\btotal\b|\bmontant\b", f))
            num = bool(re.search(r"[0-9oilsb]{1,3}(?: ?[0-9oilsb]{3})* ?[,.] ?[0-9oilsb]{2}(?!\d)", f))
            sc = (3 if key and (num or dig >= 2) else 0) + (2 if num and re.search(r"€|eur|\bf\b", f) else 0)
            if sc >= 2:
                found["amount"].append((sc, rect))
        if "client" in found and (y0 - page.rect.y0) < 0.7 * H:
            sc = (3 if re.match(r"^\W*" + _CIV + r"\b", raw.strip(), flags=re.I) else 0) + (3 if any(rx.search(f) for rx, _, _ in _CLIENT_LABELS) else 0)
            if sc >= 3:
                found["client"].append((sc, rect))
    out = []
    for k in kinds:
        out += sorted(found[k], key=lambda x: (-x[0], x[1][1]))[:per_kind]
    seen, res = [], []
    for sc, r in out:
        if not any(abs(r[1] - s[1]) < 3 and abs(r[0] - s[0]) < 20 for s in seen):
            seen.append(r); res.append((sc, r))
    return res


def _date_lines(page, limit=8):
    return _field_lines(page, ("date",), limit)


def rescue_field_text(doc, kinds=("date",), budget=14.0, max_pages=2):
    """Relit en detail (zoom x2, contraste, noir et blanc) les lignes de date / valeur / client d'un scan mal lu. Retourne un texte supplementaire a joindre pour chercher ces champs."""
    if fitz is None or Image is None or not ocr_possible():
        return ""
    from PIL import ImageOps
    t0, texts = time.time(), []
    pages = sorted({0, len(doc) - 1})[:max_pages]
    for pn in pages:
        page = doc[pn]
        for sc, r in _field_lines(page, tuple(kinds)):
            if time.time() - t0 > budget:
                break
            try:
                rect = fitz.Rect(*r) & page.rect
                pix = page.get_pixmap(dpi=300, clip=rect, colorspace=fitz.csGRAY)
                img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
                img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
                img = ImageOps.autocontrast(img, cutoff=2)
                for im in (img, img.point(lambda v: 255 if v > 150 else 0)):
                    im = ImageOps.expand(im, border=40, fill=255)
                    txt = (ocr_pack(im, "zone", 600)["text"] or "").strip()
                    if txt and txt not in texts:
                        texts.append(txt)
            except Exception:
                log_exception("Relecture ciblee d'une ligne")
    if texts:
        log(f"Relecture ciblee ({', '.join(kinds)}) : {len(texts)} lecture(s) supplementaire(s) en {time.time() - t0:.1f} s")
    return "\n".join(texts)


def rescue_date_text(doc, budget=14.0, max_pages=2):
    return rescue_field_text(doc, ("date",), budget, max_pages)

def heuristic(text, known_issuers=None, known_clients=None):
    """Analyse du texte (type, emetteur, numero, valeur, date) avec propositions alternatives ; 'Document' si rien n'est reconnu."""
    try:
        r = extract_fields(text, known_issuers, known_clients=known_clients)
    except Exception:
        log_exception("Extraction des champs")
        t = clean(text)
        iso, y, mo = parse_date(t)
        lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
        return {"doc_type": "Document", "category": "Divers", "issuer": lines[0][:80] if lines else "", "number": "", "amount": "", "date": iso, "year": y, "month": mo}
    return r


def _lines(page):
    words = page.get_text("words")
    if not words and OCR_READY:
        try:
            tp = page.get_textpage_ocr(language=OCR_LANG, dpi=200, full=True, tessdata=OCR_TESSDATA)
            words = page.get_text("words", textpage=tp)
        except Exception:
            words = []
    lines = {}
    for w in words:
        r = fitz.Rect(w[:4])
        l = lines.setdefault((w[5], w[6]), {"r": r, "t": []})
        l["r"] = l["r"] | r
        l["t"].append(w[4])
    out = [(clean(" ".join(v["t"])), v["r"]) for v in lines.values()]
    return sorted(out, key=lambda x: (round(x[1].y0), x[1].x0))


def suggest_zones(doc):
    page = doc[0]
    W, H = page.rect.width, page.rect.height
    out = {}

    def put(field, r, pad=3):
        r = fitz.Rect(r) + (-pad, -pad, pad, pad)
        out[field] = (max(0.0, r.x0 / W), max(0.0, r.y0 / H), min(1.0, r.x1 / W), min(1.0, r.y1 / H))

    best = None
    try:
        for info in page.get_image_info():
            r = fitz.Rect(info["bbox"])
            if r.y0 < H * 0.3 and 20 < r.width < W * 0.6 and r.height > 10 and (best is None or r.get_area() > best.get_area()):
                best = r
    except Exception:
        pass
    put("logo", best or fitz.Rect(W * .04, H * .03, W * .35, H * .13), 2)
    lines = _lines(page)
    top = [(t, r) for t, r in lines if r.y0 < H * .25 and not (best is not None and r.intersects(best))][:4]
    if top:
        put("emetteur", max(top, key=lambda x: x[1].height)[1])
    pats = [("type", r"(?i)\b(facture|bulletin|fiche de paie|contrat|relevé|avis|attestation|devis|avoir|quittance)\b", H * .4),
            ("numero", r"(?i)\b(facture|n°|numéro|numero|référence|ref\.?|contrat)\b.*\d", H),
            ("periode", r"(?i)(période|periode|bulletin|mois de)", H),
            ("client", r"(?i)(client|destinataire|facturé à|adressé à)", H)]
    for field, pat, ymax in pats:
        for t, r in lines:
            if r.y0 < ymax and re.search(pat, t) and (field != "periode" or parse_date(normalize_ocr_numbers(t))[1]):
                put(field, r)
                break
    dated = [(t, r) for t, r in lines if parse_date(normalize_ocr_numbers(t))[0]]
    if dated:
        put("date", next((x for x in dated if "date" in x[0].lower()), dated[0])[1])
    amounts = [(t, r) for t, r in lines if re.search(r"(?i)(total|net à payer|montant|à payer)", t) and re.search(r"\d[.,]\d{2}", normalize_ocr_numbers(t))]
    if amounts:
        pref = [x for x in amounts if re.search(r"(?i)ttc|net à payer", x[0])]
        put("montant", (pref or amounts)[-1][1])
    return out


_STOPWORDS = set("""avec dans pour vous nous votre vos notre nos cette cela sont etre avez avons ainsi aussi alors mais donc ont par sur sous entre tout tous toute toutes
plus moins tres sans leur leurs lequel lesquels dont ou que qui quoi comme apres avant depuis pendant selon chez vers madame monsieur merci cordialement
bonjour page date total montant numero ref reference paiement euros euro mois annee jour jours""".split())
_TOK_CACHE = [None, set()]


def text_tokens(text):
    """Mots significatifs (sans accents, 4 lettres et plus, hors mots courants) : base du score de texte, insensible a la position et au decalage du scan."""
    return {w for w in re.findall(r"[a-z]{4,}", fold(text or "")) if w not in _STOPWORDS}


def _doc_tokens(low):
    key = (len(low), hash(low[:400]), hash(low[-400:]))
    if _TOK_CACHE[0] != key:
        _TOK_CACHE[0], _TOK_CACHE[1] = key, text_tokens(low)
    return _TOK_CACHE[1]


def text_style_score(low, tpl):
    prof = tpl.get("text_profile")
    if not prof or not prof.get("w"):
        return None
    toks = _doc_tokens(low)
    tot = sum(prof["w"].values())
    return (sum(w for t, w in prof["w"].items() if t in toks) / tot) if tot else None


def score_details(page, low, tpl):
    """Retourne (score 0-1, detail texte). Composantes : logo, etiquettes fixes (position + texte),
    empreintes de mise en page, mots reperes. Les variantes confirmees par l'utilisateur renforcent le style."""
    comps = []   # (nom, score, poids)
    for z in tpl["zones"]:
        if z["field"] == "logo" and z.get("logo_hash") and not z.get("page"):
            s = max(0.0, (hash_similarity(logo_hash(page, norm_rect(page, z)), z["logo_hash"]) - 0.65) / 0.35)
            comps.append(("logo", s, 2.0))
    hashes = []
    try:
        hashes = json.loads(tpl.get("page_hashes") or "[]")
    except Exception:
        pass
    if tpl.get("page_hash") and tpl["page_hash"] not in hashes:
        hashes.append(tpl["page_hash"])
    if hashes:
        ph = page_hash(page)
        s = max(max(0.0, (hash_similarity(ph, h) - 0.70) / 0.30) for h in hashes)
        comps.append(("mise en page", s, 0.6))
    try:
        sig = json.loads(tpl.get("label_sig") or "[]")
    except Exception:
        sig = []
    if len(sig) >= 8:
        f = 1.0 if int(tpl.get("sig_samples") or 0) >= 2 else 0.5
        pos, txt = score_labels(sig, page)
        comps.append(("étiquettes (position)", pos, 3.0 * f))
        comps.append(("étiquettes (texte)", txt, 1.5 * f))
    anchors = [fold(a.strip()) for a in (tpl.get("anchors") or "").split(",") if a.strip()]
    if anchors:
        lf = fold(low)
        comps.append(("mots repères", sum(a in lf for a in anchors) / len(anchors), 1.0))
    den = sum(w for _, _, w in comps)
    score = (sum(s * w for _, s, w in comps) / den) if den else 0.0
    detail = " | ".join(f"{n} {s:.0%}" for n, s, _ in comps)
    ts = text_style_score(low, tpl)
    if ts is not None:
        detail += (" | " if detail else "") + f"texte habituel du style {ts:.0%}"
        if ts >= 0.55:
            # scan decale / mal cadre : le texte habituel du style le rattache a lui, sans jamais depasser le seuil de reconnaissance automatique
            cap = 0.80 if (tpl.get("text_profile") or {}).get("rel", 1.0) < 0.7 else 0.89
            resc = min(cap, 0.25 * score + 0.75 * ts)
            if resc > score:
                detail += f" => rattaché par le texte ({resc:.0%})"; score = resc
    return score, detail


def score_template(page, low, tpl):
    return score_details(page, low, tpl)[0]


def zone_page(doc, z):
    """Page de la zone : 0 = premiere, n = page n+1, -1 = derniere page du document. None si le document n'a pas cette page."""
    p = z.get("page")
    p = 0 if p is None else int(p)
    if p == -1:
        return doc[len(doc) - 1]
    return doc[p] if 0 <= p < len(doc) else None


def apply_template(doc, tpl):
    out, ocr = {}, False
    for z in tpl["zones"]:
        if z["field"] == "logo":
            continue
        page = zone_page(doc, z)
        if page is None:
            continue
        text, o = zone_text(page, norm_rect(page, z))
        ocr = ocr or o
        key = z["label"] if z["field"] == "autre" else z["field"]
        if z["field"] in ("date", "periode", "montant"):
            text = normalize_ocr_numbers(text)
        if z["field"] == "montant":
            text = convert_francs(text, parse_amount(text)) if parse_amount(text) else text
        elif z["field"] == "siret":
            d = re.sub(r"\D", "", text); text = d if len(d) in (9, 14) else text
        elif z["field"] == "iban":
            m = re.search(r"[A-Z]{2}\d{2}[A-Z0-9 ]{10,30}", text.upper()); text = m[0].strip() if m else text
        elif z["field"] == "numero":
            text = re.sub(r"(?i)^(?:facture|contrat|n°|no|numéro|ref\.?|référence)\s*[:#]?\s*", "", text).strip()
        out[key] = out.get(key, "") or text
    return out, ocr


def analyze_pdf(path, templates, force_tpl_id=None, known_issuers=None, orig_path=None, known_clients=None):
    if fitz is None:
        raise RuntimeError("PyMuPDF n'est pas charge (voir Archiveo.log)")
    src = fitz.open(path)
    rd = READ_CACHE.get(str(path))
    if rd is None:
        rd = read_document(src)
        if rd["ocr"]:
            if len(READ_CACHE) >= 24:
                READ_CACHE.pop(next(iter(READ_CACHE)), None)      # memoire bornee : on garde les 24 dernieres lectures
            READ_CACHE[str(path)] = rd
    text = rd["text"]
    work = fitz.open(rd["work_path"]) if rd["work_path"] else None
    doc = work or src
    info = heuristic(text, known_issuers, known_clients)
    try:
        fx = facturx_fields(path)
        if fx:
            for k_src, k_dst in (("issuer", "issuer"), ("number", "number"), ("amount", "amount")):
                if fx.get(k_src):
                    info[k_dst] = fx[k_src]
            if fx.get("date"):
                info.update(date=fx["date"], year=fx["date"][:4], month=fx["date"][5:7], date_weak=False, date_reason="Lue dans le XML Factur-X (exacte)")
            info.update(amount_weak=False, amount_reason="Lue dans le XML Factur-X (exacte)", facturx=True)
            if info.get("doc_type") in (None, "", "Document"):
                info["doc_type"] = "Facture"; info["category"] = info.get("category") or "Factures"
            log(f"Factur-X lu : {fx}")
    except Exception:
        log_exception("Factur-X")
    dtext = text
    try:
        if (rd["ocr"] or orig_path) and ocr_possible():
            kinds = []
            if not info.get("date") or info.get("date_weak") or rd["score"] < 0.75:
                kinds.append("date")
            if (not info.get("amount") or info.get("amount_weak") or rd["score"] < 0.75) and info.get("doc_type") in AMOUNT_TYPES:
                kinds.append("amount")
            if not info.get("client") and rd["score"] < 0.75:
                kinds.append("client")
            extra = rescue_field_text(doc, kinds) if kinds else ""           # vieux scan : seconde lecture ciblee des lignes utiles
            if extra:
                dtext = text + "\n\n" + extra
                info2 = heuristic(dtext, known_issuers, known_clients)
                if "date" in kinds and info2.get("date"):
                    for k in ("date", "year", "month", "date_alts", "date_reason", "date_weak"):
                        if k in info2:
                            info[k] = info2[k]
                    info["date_reason"] = (info.get("date_reason", "") + " · après relecture ciblée (zoom + contraste)").strip(" ·")
                if "amount" in kinds and info2.get("amount") and (not info.get("amount") or info.get("amount_weak")):
                    for k in ("amount", "amount_alts", "amount_cands", "amount_reason", "amount_weak"):
                        if k in info2:
                            info[k] = info2[k]
                    info["amount_reason"] = (info.get("amount_reason", "") + " · après relecture ciblée (zoom + contraste)").strip(" ·")
                if "client" in kinds and info2.get("client") and not info.get("client"):
                    for k in ("client", "client_alts", "client_reason"):
                        if k in info2:
                            info[k] = info2[k]
    except Exception:
        log_exception("Relecture ciblee")
        dtext = text
    try:
        p_hash, p_sig = page_hash(doc[0]), json.dumps(label_signature(doc[0]), ensure_ascii=False)
    except Exception:
        p_hash, p_sig = "", "[]"
    res = {"path": str(path), "original_name": Path(orig_path or path).name, "original_path": str(orig_path or ""), "sha256": sha256_file(orig_path or path), "pages": len(src),
           "text": text, "date_text": dtext, "ocr": rd["ocr"], "ocr_score": round(rd["score"], 2), "scan_info": rd["info"], "work_path": rd["work_path"],
           "low_conf": bool(rd["ocr"] and rd["score"] < LOW_OCR), "page_hash": p_hash, "page_sig": p_sig, "score_detail": "",
           "template_id": None, "template_name": "", "template_score": 0.0,
           "fields": {}, "title": Path(path).stem, "layout": DEFAULT_LAYOUT, "status": "unknown",
           "cand_id": None, "cand_name": "", "cand_score": 0.0, "rule_id": "", **info}
    try:
        res["pages_sig"] = pages_signature(doc) if len(doc) > 1 else ""
    except Exception:
        res["pages_sig"] = ""
    if orig_path:
        q = text_quality(text)
        res.update(ocr=True, ocr_score=round(q, 2), low_conf=q < LOW_OCR, scan_info="Scan retouché / lu avant l'import")
    best, bs, bdet, low = None, 0.0, "", text.lower()
    cands = []
    for tpl in templates:
        try:
            s, det = score_details(doc[0], low, tpl)
            ps = pages_score(doc, tpl)
            if ps is not None:
                s = (1 - PAGES_WEIGHT) * s + PAGES_WEIGHT * ps
                det += f" ; pages suivantes {ps:.0%}"
        except Exception:
            log_exception(f"Comparaison du style {tpl['name']}")
            continue
        cands.append((s, tpl, det))
        if force_tpl_id is not None:
            if tpl["id"] == force_tpl_id:
                best, bs, bdet = tpl, max(s, 0.0), det
        elif s > bs:
            best, bs, bdet = tpl, s, det
    res["candidates"] = [{"id": t["id"], "name": t["name"], "doc_type": t.get("doc_type") or "", "category": t.get("category") or "", "issuer": t.get("issuer_name") or "",
                          "score": round(s_, 2), "detail": d_} for s_, t, d_ in sorted(cands, key=lambda x: -x[0])[:15]]
    if best:
        res.update(cand_id=best["id"], cand_name=best["name"], cand_score=round(bs, 2), score_detail=bdet)
        if force_tpl_id is not None or bs >= KNOWN_THRESHOLD:
            res["status"] = "known"
        elif bs >= SIMILAR_THRESHOLD:
            res["status"] = "similar"
    if res["status"] == "known":
        fields, ocr = apply_template(doc, best)
        res.update(template_id=best["id"], template_name=best["name"], template_score=round(bs, 2),
                   doc_type=best["doc_type"] or res["doc_type"], category=best["category"] or res["category"],
                   layout=best.get("layout") or DEFAULT_LAYOUT, ocr=res["ocr"] or ocr)
        zi = clean(fields.get("emetteur") or "")
        if best.get("issuer_name"):
            res["issuer"] = best["issuer_name"]           # le style designe son emetteur : plus de lecture approximative a corriger
        elif plausible_issuer(zi):
            res["issuer"] = zi
        zn = clean(fields.get("numero") or "")
        if zn and re.search(r"\d", zn) and 3 <= len(zn) <= 30:
            res["number"] = zn
        za = clean(fields.get("montant") or "")
        if za and _amount_float(za) is not None:
            res["amount"] = za
        elif za and amount_from_text(za):
            res["amount"] = amount_from_text(za)          # zone de style lue par un vieux scan : « 5S,OO » -> 55,00
        order = ("periode", "date") if best.get("date_pref") == "periode" else ("date", "periode")
        try:
            seen_dates = {x["iso"]: x for x in find_dates(dtext, period_end_bonus=5.0 if res["doc_type"] in ("Relevé bancaire", "Fiche de paie") else 0.0) if x["iso"]}
        except Exception:
            seen_dates = {}
        for k in order:
            if fields.get(k):
                iso, y, mo = best_date(fields[k])
                if not y:
                    iso, y, mo = parse_date(fields[k])
                if y and plausible_year(y):
                    zd = seen_dates.get(iso)
                    if zd and res["date"] and iso != res["date"] and (zd["score"] <= -2.5 or zd.get("recent") or zd.get("stamp")):
                        log(f"Date de la zone ecartee ({iso} : echeance / impression / jour d'import) au profit de la date lue dans le texte ({res['date']})")
                        res["date_reason"] = "Zone du style écartée (échéance, impression ou jour d'import) : " + res.get("date_reason", "date lue dans le texte")
                        break
                    res.update(date=iso or res["date"], year=y, month=mo, date_reason="Lue dans la zone « date » du style", date_weak=False)
                    break
        res["fields"] = {k: v for k, v in fields.items() if k not in BASE_KEYS and v}
        try:
            last = json.loads(best.get("last_values") or "{}")
        except Exception:
            last = {}
        if last:
            for k_res, k_last in (("title", "title"), ("category", "category"), ("layout", "layout"), ("doc_type", "doc_type")):
                if last.get(k_last):
                    res[k_res] = last[k_last]
            if last.get("client"):
                res["fields"]["client"] = last["client"]
            res["defaults_applied"] = True
            res["last_rule"] = last["rule_id"] if "rule_id" in last else None
    if res["ocr"] and known_issuers:
        res["issuer"] = fuzzy_issuer(res["issuer"], known_issuers)
    try:
        tid_ = res.get("template_id") or (best["id"] if (best and force_tpl_id is not None) else None)
        hh, aa = hints_for(tid_, res.get("issuer")), hints_for(tid_, res.get("issuer"), anti=True)
        if hh or aa:
            dts_ = [x for x in find_dates(dtext, period_end_bonus=5.0 if res["doc_type"] in ("Relevé bancaire", "Fiche de paie") else 0.0, hints=hh or None, anti=aa or None) if x["iso"] and x["score"] > -2.5]
            cur_ = next((x for x in find_dates(dtext, hints=hh or None, anti=aa or None) if x["iso"] == res["date"]), None)
            if dts_ and ((dts_[0].get("hint") or (cur_ and cur_.get("anti"))) and dts_[0]["iso"] != res["date"] or dts_[0].get("hint")):
                top = dts_[0]
                res.update(date=top["iso"], year=top["year"], month=top["month"], date_weak=False,
                           date_reason=(f"Libellé appris « {top['label']} » (style / émetteur)" if top.get("hint") else f"Libellé écarté après vos corrections : date lue après « {top.get('label') or top.get('ctx')} »"))
    except Exception:
        log_exception("Libelles de date appris")
    try:
        tid_ = res.get("template_id") or (best["id"] if (best and force_tpl_id is not None) else None)
        iss_ = res.get("issuer")
        if iss_ and ISSUER_ALIAS.get(fold(iss_)):
            iss_ = res["issuer"] = ISSUER_ALIAS[fold(iss_)]          # orthographe deja validee par l'utilisateur
        rej = hints_for(tid_, None, "issuer", anti=True) if tid_ else []
        if iss_ and rej and fold(iss_) in rej:
            alts_ = [x for x in res.get("issuer_alts", []) if fold(x) not in rej]
            if alts_:
                iss_ = res["issuer"] = ISSUER_ALIAS.get(fold(alts_[0]), alts_[0])          # émetteur déjà refusé pour ce style
        if res.get("status") != "known" or not res.get("number"):
            nh, na = hints_for(tid_, iss_, "number"), hints_for(tid_, iss_, "number", anti=True)
            if nh or na:
                nx = find_numbers_ex(dtext, nh or None, na or None)
                cur_x = next((x for x in nx if x["value"] == res.get("number")), None)
                if nx and ((nx[0]["hint"] and nx[0]["value"] != res.get("number")) or (cur_x and cur_x["anti"] and nx[0]["value"] != res.get("number"))):
                    res["number"] = nx[0]["value"]
                    res["number_reason"] = f"Libellé appris « {nx[0]['label']} » (style / émetteur)" if nx[0]["hint"] else f"Libellé écarté après vos corrections : numéro lu après « {nx[0]['label']} »"
        ah, aa2 = hints_for(tid_, iss_, "amount"), hints_for(tid_, iss_, "amount", anti=True)
        if ah or aa2:
            axs = find_amounts_ex(dtext, ah or None, aa2 or None)
            cur_v = res.get("amount") or ""
            cur_a = next((x for x in axs if cur_v.startswith(x["value"])), None) if cur_v else None
            if axs and ((axs[0]["hint"] and not cur_v.startswith(axs[0]["value"])) or (cur_a and cur_a["anti"] and not cur_v.startswith(axs[0]["value"]))):
                res["amount"] = convert_francs(axs[0]["ctx"], axs[0]["value"])
                res["amount_weak"] = False
                res["amount_reason"] = (f"Libellé appris « {axs[0]['label']} » (style / émetteur)" if axs[0]["hint"] else f"Libellé écarté après vos corrections : valeur lue après « {axs[0]['label']} »")
        ch, ca = hints_for(tid_, iss_, "client"), hints_for(tid_, iss_, "client", anti=True)
        cls = find_clients(dtext, known_clients, ch or None, ca or None, issuer=iss_ or "")
        if cls:
            seen_c = []
            for x in cls:
                if not any(difflib.SequenceMatcher(None, fold(x["value"]), fold(y)).ratio() >= 0.85 for y in seen_c):
                    seen_c.append(x["value"])
            res["client_alts"] = seen_c[:6]
            if not (res.get("fields") or {}).get("client"):
                top = cls[0]
                res["client"] = top["value"]
                res["client_reason"] = ("Client déjà connu" if top["source"] == "connu" else f"Lu après « {top['label']} »" + (" (libellé appris)" if top["hint"] else "") if top["source"] == "libelle" else "Lu dans le bloc d'adresse" if top["source"] == "adresse" else "Lu après la civilité")
    except Exception:
        log_exception("Valeur finale / client")
    res.setdefault("fields", {})
    if res.get("client") and not res["fields"].get("client"):
        res["fields"]["client"] = res["client"]
    res["fields"].setdefault("client", "")
    if res["status"] == "known" and not res.get("defaults_applied") and (res["issuer"] or res["number"]):
        res["title"] = safe_name(f"{res['doc_type']} {res['issuer']} {res['number']}")
    res["rule_id"] = detect_rule(res["text"], res["title"], res["doc_type"])
    if res.get("last_rule") is not None:
        res["rule_id"] = res["last_rule"]
    log(f"Pre-scan : {res['original_name']} | statut={res['status']} | style={res['cand_name'] or 'aucun'} ({res['cand_score']}) [{res['score_detail']}] | type={res['doc_type']} | regle={res['rule_id'] or '-'} | OCR={res['ocr']} qualite={res['ocr_score']} {res['scan_info']}")
    if work:
        work.close()
    src.close()
    return res


def orig_dest(dest):
    """Emplacement de l'original d'un document archive : Data/Originaux/<meme sous-dossier>."""
    dest = Path(dest)
    try:
        rel = dest.relative_to(DIRS["lib"])
    except ValueError:
        rel = Path(dest.name)
    return DIRS["orig"] / rel


_CIVILITES = {"m", "mr", "mme", "mlle", "melle", "monsieur", "madame", "mademoiselle"}


def is_payslip(doc_type):
    """Fiche / bulletin de paie : seul type range par destinataire (13.7)."""
    f = fold(doc_type or "")
    return any(k in f for k in ("fiche de paie", "bulletin de paie", "bulletin de salaire", "fiche de paye", "fiche de salaire"))


def person_key(name):
    """Cle de comparaison d'un nom de personne : insensible a la casse, aux accents, a la civilite et a l'ordre prenom / nom."""
    return " ".join(sorted(t for t in re.findall(r"[a-z]+", fold(name)) if t not in _CIVILITES))


def recipient_dir_name(parent, client, prefer=None):
    """Nom du dossier du destinataire : reutilise un dossier existant du meme nom (« DUPONT Claire » = « Claire Dupont » = « Mme Claire DUPONT »).
    prefer {cle: nom} impose l'orthographe choisie par l'utilisateur (fusion de destinataires)."""
    key = person_key(client)
    if key and prefer and key in prefer:
        return safe_name(prefer[key], 40)
    if key and Path(parent).exists():
        try:
            for d in sorted(Path(parent).iterdir()):
                if d.is_dir() and person_key(d.name) == key:
                    return d.name
        except OSError:
            pass
    return safe_name(_civ_strip(client or "") or "Sans destinataire", 40)


def year_dir(category, year, doc_type="", client="", prefer=None):
    """Dossier de classement : Bibliotheque / Rangement / Annee ; fiches de paie : Bibliotheque / Rangement / Destinataire / Annee (« Sans date » si l'annee est inconnue)."""
    y = str(year or "").strip()
    base = DIRS["lib"] / safe_name(category or "Divers")
    if is_payslip(doc_type):
        base = base / recipient_dir_name(base, client, prefer)
    return base / (y if re.fullmatch(r"\d{4}", y) else "Sans date")


def build_destination(category, year, month, filename, issuer="", layout=None, doc_type="", client=""):
    """Classement par date (Rangement / Annee) ; fiches de paie par destinataire puis annee. Les parametres month, issuer et layout sont ignores (compatibilite)."""
    base = year_dir(category, year, doc_type, client)
    base.mkdir(parents=True, exist_ok=True)
    dest, i = base / filename, 1
    while dest.exists():
        dest = base / f"{Path(filename).stem} ({i}).pdf"
        i += 1
    return dest


FTS_OK = False


def ensure_perf(c):
    """Index et recherche plein texte (FTS5, insensible aux accents) : recherche quasi instantanee meme avec des milliers de documents."""
    global FTS_OK
    t0 = time.time()
    try:
        c.execute("PRAGMA temp_store=MEMORY"); c.execute("PRAGMA cache_size=-20000")
    except sqlite3.Error:
        pass
    for sql in ("CREATE INDEX IF NOT EXISTS idx_docs_ym ON documents(year, month)", "CREATE INDEX IF NOT EXISTS idx_docs_cat ON documents(category)",
                "CREATE INDEX IF NOT EXISTS idx_docs_status ON documents(status)", "CREATE INDEX IF NOT EXISTS idx_docs_tpl ON documents(template_id)",
                "CREATE INDEX IF NOT EXISTS idx_docs_issuer ON documents(issuer COLLATE NOCASE)", "CREATE INDEX IF NOT EXISTS idx_docs_imported ON documents(imported_at)",
                "CREATE INDEX IF NOT EXISTS idx_docs_keep ON documents(keep_until)", "CREATE INDEX IF NOT EXISTS idx_docs_type ON documents(doc_type)",
                "CREATE INDEX IF NOT EXISTS idx_doc_tags_doc ON doc_tags(doc_id)", "CREATE INDEX IF NOT EXISTS idx_doc_tags_tag ON doc_tags(tag_id)",
                "CREATE INDEX IF NOT EXISTS idx_doc_fields_doc ON doc_fields(doc_id)", "CREATE INDEX IF NOT EXISTS idx_doc_versions_doc ON doc_versions(doc_id)"):
        try:
            c.execute(sql)
        except sqlite3.Error:
            pass
    try:
        c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        c.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(title, issuer, doc_type, number, text, fields_json,
                     content='documents', content_rowid='id', tokenize='unicode61 remove_diacritics 2')""")
        cols = "title, issuer, doc_type, number, text, fields_json"
        c.execute(f"CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN INSERT INTO documents_fts(rowid, {cols}) VALUES (new.id, new.title, new.issuer, new.doc_type, new.number, new.text, new.fields_json); END")
        c.execute(f"CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN INSERT INTO documents_fts(documents_fts, rowid, {cols}) VALUES ('delete', old.id, old.title, old.issuer, old.doc_type, old.number, old.text, old.fields_json); END")
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE OF title, issuer, doc_type, number, text, fields_json ON documents BEGIN
                      INSERT INTO documents_fts(documents_fts, rowid, {cols}) VALUES ('delete', old.id, old.title, old.issuer, old.doc_type, old.number, old.text, old.fields_json);
                      INSERT INTO documents_fts(rowid, {cols}) VALUES (new.id, new.title, new.issuer, new.doc_type, new.number, new.text, new.fields_json); END""")
        built = c.execute("SELECT value FROM meta WHERE key='fts_built'").fetchone()
        if not built:
            c.execute("INSERT INTO documents_fts(documents_fts) VALUES ('rebuild')")
            c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('fts_built', ?)", (datetime.now().isoformat(timespec="seconds"),))
        c.commit(); FTS_OK = True
    except sqlite3.Error as e:
        FTS_OK = False
        log(f"Recherche plein texte (FTS5) indisponible : {e}", "WARNING")
    dt = time.time() - t0
    if dt > 0.5:
        log(f"Index et recherche plein texte prepares en {dt:.1f} s")


class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DIRS["base"] / "archiveo.db")
        self.conn.row_factory = sqlite3.Row
        c = self.conn
        c.execute("CREATE TABLE IF NOT EXISTS categories (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS templates (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, doc_type TEXT, category TEXT, anchors TEXT, created_at TEXT)")
        for col in ("pages_sig TEXT", "page_hash TEXT", "layout TEXT", "date_pref TEXT", "issuer_name TEXT", "label_sig TEXT", "sig_samples INTEGER", "page_hashes TEXT", "last_values TEXT"):
            try:
                c.execute(f"ALTER TABLE templates ADD COLUMN {col}")
            except sqlite3.OperationalError:
                pass
        c.execute("CREATE TABLE IF NOT EXISTS zones (id INTEGER PRIMARY KEY AUTOINCREMENT, template_id INTEGER, field TEXT, label TEXT, x0 REAL, y0 REAL, x1 REAL, y1 REAL, logo_hash TEXT, logo_png BLOB)")
        try:
            c.execute("ALTER TABLE zones ADD COLUMN page INTEGER DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        c.execute("""CREATE TABLE IF NOT EXISTS documents (id INTEGER PRIMARY KEY AUTOINCREMENT, original_name TEXT, stored_path TEXT, sha256 TEXT UNIQUE,
            title TEXT, category TEXT, doc_type TEXT, issuer TEXT, number TEXT, amount TEXT, doc_date TEXT, year TEXT, month TEXT, pages INTEGER,
            text TEXT, ocr INTEGER, template_id INTEGER, template_score REAL, fields_json TEXT, status TEXT, imported_at TEXT)""")
        for col in ("rule_id TEXT", "keep_until TEXT", "keep_mode TEXT", "event_date TEXT", "keep_note TEXT",
                    "ocr_score REAL", "ocr_path TEXT", "scan_info TEXT", "original_path TEXT", "rule_manual INTEGER", "keep_manual INTEGER", "fp_text TEXT", "fp_page TEXT"):
            try:
                c.execute(f"ALTER TABLE documents ADD COLUMN {col}")
            except sqlite3.OperationalError:
                pass
        for n in DEFAULT_CATEGORIES:
            c.execute("INSERT OR IGNORE INTO categories(name) VALUES (?)", (n,))
        c.commit()
        ensure_extras(c)
        ensure_perf(c)

    def categories(self):
        return [r[0] for r in self.conn.execute("SELECT name FROM categories ORDER BY name")]

    def add_category(self, name):
        name = clean(name)
        if not name:
            return False
        try:
            self.conn.execute("INSERT INTO categories(name) VALUES (?)", (name,)); self.conn.commit()
            log(f"Rangement cree : {name}")
            return True
        except sqlite3.IntegrityError:
            return False

    def rename_category(self, old, new):
        old, new = clean(old), clean(new)
        if not old or not new or old == new:
            return False
        if self.conn.execute("SELECT 1 FROM categories WHERE name=?", (new,)).fetchone():
            return False
        self.conn.execute("UPDATE categories SET name=? WHERE name=?", (new, old))
        self.conn.execute("UPDATE documents SET category=? WHERE category=?", (new, old))
        self.conn.execute("UPDATE templates SET category=? WHERE category=?", (new, old))
        self.conn.commit(); log(f"Rangement renomme : {old} -> {new}")
        return True

    def category_counts(self):
        return {r[0]: r[1] for r in self.conn.execute("SELECT category, COUNT(*) FROM documents GROUP BY category")}

    def apply_rule_category(self, category, rule_id, event_date="", only_unset=False):
        """Applique une regle de conservation a tous les documents d'un rangement. Retourne le nombre de documents modifies."""
        rows = self.conn.execute("SELECT id, doc_date, year, month FROM documents WHERE category=?" + (" AND (rule_id='' OR rule_id IS NULL)" if only_unset else ""), (category,)).fetchall()
        keep = compute_keep(get_rule(rule_id), None, None, None, event_date)
        for d in rows:
            k = compute_keep(get_rule(rule_id), d["doc_date"], d["year"], d["month"], event_date)
            self.conn.execute("UPDATE documents SET rule_id=?, event_date=?, keep_until=?, keep_mode=?, keep_note=?, rule_manual=1, keep_manual=0 WHERE id=?",
                              (rule_id, event_date, k["until"], k["mode"], k["label"], d["id"]))
        self.conn.commit()
        if rows:
            self.log_action("conservation", None, f"Regle {rule_id} appliquee au rangement {category} ({len(rows)} document(s))")
        return len(rows)

    def delete_category(self, name):
        if self.conn.execute("SELECT COUNT(*) FROM documents WHERE category=?", (name,)).fetchone()[0]:
            return False
        self.conn.execute("DELETE FROM categories WHERE name=?", (name,)); self.conn.commit()
        return True

    def known_issuers(self):
        out = {r[0] for r in self.conn.execute("SELECT DISTINCT issuer FROM documents WHERE issuer<>'' AND status='classé'")}
        out |= {r[0] for r in self.conn.execute("SELECT DISTINCT issuer_name FROM templates WHERE issuer_name<>''")}
        return sorted(out)

    def templates(self):
        out = []
        try:
            prof = self.text_profiles()
        except Exception:
            log_exception("Profils de texte"); prof = {}
        try:
            global HINTS, ANTI, ISSUER_ALIAS
            HINTS = self.all_hints(); ANTI = self.all_hints(anti=True)
            ISSUER_ALIAS = {r[0]: r[1] for r in self.conn.execute("SELECT alias, canonical FROM issuer_alias")}
        except Exception:
            log_exception("Libelles appris")
        for t in self.conn.execute("SELECT * FROM templates ORDER BY name"):
            d = dict(t)
            d["zones"] = [dict(z) for z in self.conn.execute("SELECT * FROM zones WHERE template_id=?", (t["id"],))]
            d["text_profile"] = prof.get(t["id"])
            out.append(d)
        return out

    def save_template(self, name, doc_type, category, anchors, zones, page_hash="", layout=DEFAULT_LAYOUT, date_pref="date",
                      issuer_name="", label_sig="", sig_samples=0, page_hashes="", pages_sig=""):
        tid = self.conn.execute("""INSERT INTO templates(name,doc_type,category,anchors,created_at,page_hash,layout,date_pref,issuer_name,label_sig,sig_samples,page_hashes,pages_sig)
                                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                (name, doc_type, category, anchors, datetime.now().isoformat(), page_hash, layout, date_pref, issuer_name,
                                 label_sig, sig_samples, page_hashes or (json.dumps([page_hash]) if page_hash else ""), pages_sig)).lastrowid
        for z in zones:
            self.conn.execute("INSERT INTO zones(template_id,field,label,x0,y0,x1,y1,logo_hash,logo_png,page) VALUES (?,?,?,?,?,?,?,?,?,?)",
                              (tid, z["field"], z["label"], z["x0"], z["y0"], z["x1"], z["y1"], z.get("logo_hash"), z.get("logo_png"), int(z.get("page") or 0)))
        self.conn.commit()
        log(f"Style enregistre : {name} ({len(zones)} zones, rangement={layout}, etiquettes={len(json.loads(label_sig)) if label_sig else 0})")
        return tid

    def reinforce_template(self, tid, doc_hash, doc_sig_json, doc_path=None):
        """Apres confirmation de l'utilisateur : ajoute la mise en page comme variante et affine la signature
        (ne garde que les etiquettes communes). Les prochains documents du style depassent alors le seuil."""
        t = self.conn.execute("SELECT * FROM templates WHERE id=?", (tid,)).fetchone()
        if not t:
            return
        try:
            hashes = json.loads(t["page_hashes"] or "[]")
        except Exception:
            hashes = []
        if t["page_hash"] and t["page_hash"] not in hashes:
            hashes.append(t["page_hash"])
        if doc_hash and all(hash_similarity(doc_hash, h) < 0.98 for h in hashes):
            hashes.append(doc_hash)
        hashes = hashes[-5:]
        try:
            old = json.loads(t["label_sig"] or "[]")
        except Exception:
            old = []
        try:
            new = json.loads(doc_sig_json or "[]")
        except Exception:
            new = []
        samples = int(t["sig_samples"] or 0)
        if not old:
            sig, samples = new, 1
        else:
            occ = {}
            for tok, x, y in new:
                occ.setdefault(tok, []).append((x, y))
            kept = [o for o in old if o[0] in occ and _pos_hit(occ[o[0]], o[1], o[2])]
            sig = kept if len(kept) >= max(12, int(0.4 * len(old))) else old
            samples += 1
        self.conn.execute("UPDATE templates SET page_hashes=?, label_sig=?, sig_samples=? WHERE id=?",
                          (json.dumps(hashes), json.dumps(sig, ensure_ascii=False), samples, tid))
        self.conn.commit()
        log(f"Style renforce : #{tid} ({len(sig)} etiquettes fixes, {samples} echantillons, {len(hashes)} mises en page)")

    def delete_template(self, tid):
        self.conn.execute("DELETE FROM zones WHERE template_id=?", (tid,))
        self.conn.execute("DELETE FROM templates WHERE id=?", (tid,)); self.conn.commit()
        log(f"Style supprime : #{tid}")

    def exists(self, sha):
        return self.conn.execute("SELECT 1 FROM documents WHERE sha256=?", (sha,)).fetchone() is not None

    def insert_document(self, a, v, status):
        try:
            cl_ = (v.get("fields") or {}).get("client")
            if cl_:
                v["fields"]["client"] = self.canonical_client(cl_)
        except Exception:
            log_exception("Graphie du destinataire")
        fname = safe_name(f"{v['date'] or v['year'] or 'sans-date'} {v['doc_type']} {v['issuer']} {v['number']}", 110) + ".pdf"
        if status == "classé":
            dest = build_destination(v["category"], v["year"], v["month"], fname, v["issuer"], v.get("layout") or DEFAULT_LAYOUT, v["doc_type"], (v.get("fields") or {}).get("client", ""))
        else:
            dest = build_destination("_En attente" if status == "en attente" else "_A verifier", "", "", safe_name(a["original_name"], 110))
        main_src, orig_src = a["path"], a.get("original_path") or a["path"]
        if not a.get("original_path") and ARCHIVE_ENHANCED and a.get("work_path") and Path(a["work_path"]).exists():
            main_src = a["work_path"]
        shutil.copy2(main_src, dest)
        orig_path, ocr_path = "", ""
        if str(main_src) != str(orig_src):
            orig_path = str(orig_dest(dest))
            Path(orig_path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(orig_src, orig_path)
        keep = compute_keep(get_rule(v.get("rule_id", "")), v["date"], v["year"], v["month"], v.get("event_date", ""))
        self.conn.execute("""INSERT INTO documents(original_name,stored_path,sha256,title,category,doc_type,issuer,number,amount,doc_date,year,month,pages,text,ocr,
            template_id,template_score,fields_json,status,imported_at,rule_id,keep_until,keep_mode,event_date,keep_note,ocr_score,ocr_path,scan_info,original_path)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (a["original_name"], str(dest), a["sha256"], v["title"], v["category"], v["doc_type"], v["issuer"], v["number"], v["amount"], v["date"],
             v["year"], v["month"], a["pages"], a["text"], int(a["ocr"]), a["template_id"], a["template_score"],
             json.dumps(v.get("fields", {}), ensure_ascii=False), status, datetime.now().isoformat(),
             v.get("rule_id", ""), keep["until"], keep["mode"], v.get("event_date", ""), keep["label"],
             a.get("ocr_score", 1.0), ocr_path, a.get("scan_info", ""), orig_path))
        if status == "classé" and a.get("template_id"):
            last = {"title": v["title"], "category": v["category"], "layout": v.get("layout") or DEFAULT_LAYOUT,
                    "doc_type": v["doc_type"], "client": (v.get("fields") or {}).get("client", ""), "rule_id": v.get("rule_id", "")}
            self.conn.execute("UPDATE templates SET last_values=? WHERE id=?", (json.dumps(last, ensure_ascii=False), a["template_id"]))
        self.conn.commit()
        log(f"Document {status} : {a['original_name']} -> {dest} | conservation : {keep['label']}")
        try:
            self.last_id = self.conn.execute("SELECT id FROM documents WHERE sha256=?", (a["sha256"],)).fetchone()[0]
        except Exception:
            self.last_id = None
        try:
            self.conn.execute("UPDATE documents SET fp_text=?, fp_page=? WHERE id=?", (text_fingerprint(a.get("text", "")), a.get("page_hash") or "", self.last_id)); self.conn.commit()
        except Exception:
            log_exception("Empreintes du document")
        return dest

    def update_ocr(self, doc_id, text, score, scan_info, ocr_path=""):
        self.conn.execute("UPDATE documents SET text=?, ocr=1, ocr_score=?, scan_info=?, ocr_path=COALESCE(NULLIF(?, ''), ocr_path) WHERE id=?",
                          (text, score, scan_info, ocr_path, doc_id))
        self.conn.commit()

    def update_retention(self, doc_id, rule_id, event_date, custom_until=None):
        d = self.conn.execute("SELECT doc_date, year, month FROM documents WHERE id=?", (doc_id,)).fetchone()
        keep = compute_keep(get_rule(rule_id), d["doc_date"], d["year"], d["month"], event_date)
        manual = 0
        if custom_until:
            keep = {"until": custom_until, "mode": "date", "label": f"Jusqu'au {date.fromisoformat(custom_until).strftime('%d/%m/%Y')} (date fixée à la main)"}; manual = 1
        self.conn.execute("UPDATE documents SET rule_id=?, event_date=?, keep_until=?, keep_mode=?, keep_note=?, rule_manual=1, keep_manual=? WHERE id=?",
                          (rule_id, event_date, keep["until"], keep["mode"], keep["label"], manual, doc_id))
        self.conn.commit()
        log(f"Conservation document #{doc_id} : regle={rule_id or 'aucune'} -> {keep['label']}")

    def recompute_retention(self, reassess=True, only_rule=None):
        """Recalcule les dates de conservation de tous les documents avec la table actuelle.
        reassess=True : redetecte aussi la regle (sauf si vous l'avez choisie a la main dans « Changer la regle »)."""
        self.snapshot("recalcul_conservation")
        rows = [r for r in self.conn.execute("SELECT id, title, doc_type, text, doc_date, year, month, event_date, rule_id, rule_manual, keep_until, keep_mode, keep_note, keep_manual FROM documents").fetchall()
                if not r["keep_manual"] and (only_rule is None or r["rule_id"] == only_rule)]
        batch = datetime.now().strftime("%Y%m%d%H%M%S%f")
        out = {"batch": batch, "documents": len(rows), "regle_changee": 0, "date_changee": 0, "attribuees": 0, "exemples": []}
        for d in rows:
            old = d["rule_id"] or ""
            new = old
            if reassess and not d["rule_manual"]:
                new = detect_rule(d["text"] or "", d["title"] or "", d["doc_type"] or "") or old
            if not new:
                continue
            keep = compute_keep(get_rule(new), d["doc_date"], d["year"], d["month"], d["event_date"] or "")
            if new != old or keep["until"] != (d["keep_until"] or "") or keep["mode"] != (d["keep_mode"] or ""):
                self.conn.execute("INSERT INTO retention_log(batch, doc_id, rule_id, keep_until, keep_mode, keep_note, ts) VALUES (?,?,?,?,?,?,?)",
                                  (batch, d["id"], old, d["keep_until"], d["keep_mode"], d["keep_note"], datetime.now().isoformat(timespec="seconds")))
                self.conn.execute("UPDATE documents SET rule_id=?, keep_until=?, keep_mode=?, keep_note=? WHERE id=?", (new, keep["until"], keep["mode"], keep["label"], d["id"]))
                if not old:
                    out["attribuees"] += 1
                elif new != old:
                    out["regle_changee"] += 1
                if keep["until"] != (d["keep_until"] or ""):
                    out["date_changee"] += 1
                if len(out["exemples"]) < 8 and (new != old or keep["until"] != (d["keep_until"] or "")):
                    out["exemples"].append((d["title"] or "", (get_rule(old) or {}).get("nom", "aucune"), (get_rule(new) or {}).get("nom", ""), d["keep_until"] or "", keep["until"]))
        self.conn.commit()
        log(f"Recalcul des durees de conservation : {out['documents']} documents, regles changees={out['regle_changee']}, attribuees={out['attribuees']}, dates changees={out['date_changee']}")
        return out

    def retention_rows(self):
        return self.conn.execute("SELECT * FROM documents WHERE rule_id IS NOT NULL AND rule_id<>'' ORDER BY (keep_until IS NULL OR keep_until=''), keep_until").fetchall()

    def search(self, q="", category=None, doc_type=None, year=None, month=None, status=None, tag=None, subject_id=None, field=None, light=False):
        rows = self._search(q, category, doc_type, year, month, status, tag, subject_id, field, True, light)
        if q and not rows and len(q.strip()) >= 3:
            rows = self._search(q, category, doc_type, year, month, status, tag, subject_id, field, False, light)   # recherche « contient » (milieu de mot)
        return rows

    def light_columns(self):
        """Toutes les colonnes sauf le texte integral : les listes n'ont pas besoin de charger plusieurs Ko par document."""
        if not getattr(self, "_light_cols", None):
            self._light_cols = ", ".join(r[1] for r in self.conn.execute("PRAGMA table_info(documents)") if r[1] != "text")
        return self._light_cols

    def _search(self, q, category, doc_type, year, month, status, tag, subject_id, field, use_fts, light=False):
        sql, p = "SELECT " + (self.light_columns() if light else "*") + " FROM documents WHERE 1=1", []
        terms = re.findall(r"\w+", fold(q or ""))
        if q and use_fts and FTS_OK and terms:
            match = " ".join('"' + t.replace('"', "") + '"*' for t in terms)
            sql += (" AND (documents.id IN (SELECT rowid FROM documents_fts WHERE documents_fts MATCH ?)"
                    " OR EXISTS(SELECT 1 FROM doc_tags dt JOIN tags t ON t.id=dt.tag_id WHERE dt.doc_id=documents.id AND t.name LIKE ?)"
                    " OR EXISTS(SELECT 1 FROM doc_fields df WHERE df.doc_id=documents.id AND df.value LIKE ?))")
            p += [match, f"%{q}%", f"%{q}%"]
        elif q:
            sql += (" AND (title LIKE ? OR text LIKE ? OR issuer LIKE ? OR number LIKE ? OR fields_json LIKE ?"
                    " OR EXISTS(SELECT 1 FROM doc_tags dt JOIN tags t ON t.id=dt.tag_id WHERE dt.doc_id=documents.id AND t.name LIKE ?)"
                    " OR EXISTS(SELECT 1 FROM doc_fields df WHERE df.doc_id=documents.id AND df.value LIKE ?))")
            p += [f"%{q}%"] * 7
        for col, val in (("category", category), ("doc_type", doc_type), ("year", year), ("month", month), ("status", status)):
            if val:
                sql += f" AND {col}=?"; p.append(val)
        if tag == "(sans étiquette)":
            sql += " AND NOT EXISTS(SELECT 1 FROM doc_tags dt WHERE dt.doc_id=documents.id)"
        elif tag:
            sql += " AND EXISTS(SELECT 1 FROM doc_tags dt JOIN tags t ON t.id=dt.tag_id WHERE dt.doc_id=documents.id AND t.name=?)"; p.append(tag)
        if subject_id == -1:
            sql += " AND (subject_id IS NULL OR subject_id=0)"
        elif subject_id:
            sql += " AND subject_id=?"; p.append(subject_id)
        if field:
            sql += " AND EXISTS(SELECT 1 FROM doc_fields df WHERE df.doc_id=documents.id AND df.field_id=? AND df.value LIKE ?)"; p += [field[0], f"%{field[1]}%"]
        return self.conn.execute(sql + " ORDER BY imported_at DESC", p).fetchall()

    def stats(self):
        c = self.conn
        limit_ = (date.today() + timedelta(days=180)).isoformat()
        watch = c.execute("SELECT COUNT(*) FROM documents WHERE rule_id IS NOT NULL AND rule_id<>'' AND keep_until IS NOT NULL AND keep_until<>'' "
                          "AND COALESCE(keep_mode,'') NOT IN ('permanent','variable','event','none') AND keep_until<=?", (limit_,)).fetchone()[0]
        return {"watch": watch,
                "total": c.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
                "pending": c.execute("SELECT COUNT(*) FROM documents WHERE status='en attente'").fetchone()[0],
                "review": c.execute("SELECT COUNT(*) FROM documents WHERE status='à vérifier'").fetchone()[0],
                "templates": c.execute("SELECT COUNT(*) FROM templates").fetchone()[0],
                "by_cat": c.execute("SELECT category, COUNT(*) n FROM documents WHERE status='classé' GROUP BY category ORDER BY n DESC LIMIT 8").fetchall(),
                "recent": c.execute("SELECT * FROM documents ORDER BY imported_at DESC LIMIT 6").fetchall()}

    def update_document(self, doc_id, **kw):
        self.conn.execute(f"UPDATE documents SET {', '.join(k + '=?' for k in kw)} WHERE id=?", [*kw.values(), doc_id]); self.conn.commit()


# ================================================================== CONSERVATION LEGALE (Service-Public)
_RULES = None
_META = {}


RULE_MODES = {"years_doc": "X ans à partir de la date du document", "years_event": "X ans à partir d'un événement (date à saisir)", "fiscal": "Jusqu'au 31 décembre de l'année du document + X",
              "event_only": "Jusqu'à un événement (date à saisir)", "permanent": "Permanente", "variable": "Variable (voir le contrat)"}
PERSO_FILE_NAME = "conservation_perso.json"


def _perso_path():
    return DIRS["config"] / PERSO_FILE_NAME


def _load_perso():
    p = _perso_path()
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        log_exception("conservation_perso.json illisible")
        return []


def _save_perso(items):
    _perso_path().write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    global _RULES
    _RULES = None


def describe_duration(r):
    mode, n, d = r.get("mode"), int(r.get("annees") or 0), int(r.get("jours") or 0)
    span = (f"{n} an" + ("s" if n > 1 else "") if n else "") + (" et " if n and d else "") + (f"{d} jour" + ("s" if d > 1 else "") if d else "")
    span = span or "0 an"
    ev = r.get("evenement") or "l'événement"
    return {"permanent": "Permanente", "variable": "Durée variable selon l'organisme (voir le contrat)", "years_doc": f"{span} à partir de la date du document",
            "years_event": f"{span} à partir de {ev}", "event_only": f"Jusqu'à {ev}", "fiscal": f"Jusqu'au 31 décembre de l'année du document + {n} an(s)"}.get(mode, r.get("duree", ""))


def rules():
    global _RULES, _META
    if _RULES is None:
        _RULES = []
        try:
            data = json.loads(Path(resource_path("assets/conservation_fr.json")).read_text(encoding="utf-8"))
            _RULES = [dict(r) for r in data["regles"]]
            _META = {k: v for k, v in data.items() if k != "regles"}
        except Exception:
            log_exception("Referentiel de conservation illisible")
        for r in _RULES:
            r["officiel"] = {k: r.get(k) for k in ("mode", "annees", "jours", "evenement", "duree", "mots")}
        by_id = {r["id"]: r for r in _RULES}
        for p in _load_perso():
            try:
                if p.get("id") in by_id and not p.get("custom"):
                    r = by_id[p["id"]]
                    for k in ("mode", "annees", "jours", "evenement", "mots", "precisions"):
                        if k in p:
                            r[k] = p[k]
                    r["duree"] = describe_duration(r); r["perso"] = True
                else:
                    for k, v in (("theme", "Personnel"), ("mots", []), ("annees", 0), ("jours", 0), ("evenement", ""), ("duree", ""), ("precisions", ""), ("rangement", "Divers")):
                        p.setdefault(k, v)
                    p["perso"] = p["custom"] = True
                    p["duree"] = describe_duration(p)
                    _RULES.append(p)
            except Exception:
                log_exception("Regle personnelle ignoree")
    return _RULES


def rule_override_save(rule_id, mode, annees, jours, evenement="", mots=None):
    """Modifie la duree (et les mots-cles) d'une regle officielle ; l'original reste rappelable."""
    items = [p for p in _load_perso() if p.get("id") != rule_id]
    ent = {"id": rule_id, "mode": mode, "annees": int(annees), "jours": int(jours), "evenement": evenement}
    if mots is not None:
        ent["mots"] = [x for x in (clean(w) for w in mots) if x]
    items.append(ent); _save_perso(items)


def rule_override_reset(rule_id):
    _save_perso([p for p in _load_perso() if p.get("id") != rule_id])


def custom_rule_save(rule_id, theme, nom, mots, mode, annees, jours, evenement="", rangement="Divers", precisions=""):
    """Cree (rule_id vide) ou modifie une regle personnelle."""
    items = _load_perso()
    if not rule_id:
        rule_id = "perso_" + re.sub(r"[^a-z0-9]+", "_", fold(nom))[:30] + "_" + uuid.uuid4().hex[:4]
    items = [p for p in items if p.get("id") != rule_id]
    items.append({"id": rule_id, "custom": True, "theme": theme or "Personnel", "nom": nom, "mots": [x for x in (clean(w) for w in mots) if x], "mode": mode, "annees": int(annees),
                  "jours": int(jours), "evenement": evenement, "rangement": rangement, "precisions": precisions})
    _save_perso(items)
    return rule_id


def rules_meta():
    rules()
    return _META


def get_rule(rule_id):
    return next((r for r in rules() if r["id"] == rule_id), None) if rule_id else None


def _kw_regex(kw):
    return kw if kw.startswith("\\b") else r"(?<!\w)" + re.escape(kw) + r"(?!\w)"


_DOC_TYPE_RULE = {"Fiche de paie": "tra_bulletin", "Facture": "con_facture", "Relevé bancaire": "ban_releve", "Impôts": "imp_ir", "Assurance": "ass_contrat"}


def _doc_type_hint(doc_type):
    if doc_type in _DOC_TYPE_RULE:
        return _DOC_TYPE_RULE[doc_type]
    ft = fold(doc_type or "")
    if "releve" in ft and ("compte" in ft or "bancaire" in ft or ft.strip() == "releve"):
        return "ban_releve"
    if "fiche de paie" in ft or "bulletin de paie" in ft or "bulletin de salaire" in ft:
        return "tra_bulletin"
    if ft.startswith("facture"):
        return "con_facture"
    return ""


def detect_rule(text, title="", doc_type=""):
    """Choisit la regle de conservation. Un mot du titre ou du haut du document l'emporte sur un mot cite plus bas
    (ex. une ligne « taxe fonciere » ou « impot sur le revenu » dans un releve bancaire ne change pas sa regle)."""
    t_low = fold(title or "")
    body = fold(text or "")[:5000]
    head = body[:700]
    hint = _doc_type_hint(doc_type)
    best, bs = None, 0
    for r in rules():
        s = 0
        for kw in r.get("mots", []):
            k = fold(kw)
            rx = _kw_regex(k)
            if re.search(rx, t_low):
                s = max(s, len(k) + 300)
            elif re.search(rx, head):
                s = max(s, len(k) + 120)
            elif re.search(rx, body):
                s = max(s, min(len(k), 25) // 2 + 1)
        if not s:
            continue
        if r.get("generique"):
            s = 1
        if r["id"] == hint:
            s += 60
        if s > bs:
            best, bs = r, s
    if hint in ("ban_releve", "tra_bulletin") and not (best and bs >= 300 and best["id"] != hint):
        return hint    # un releve de compte / une fiche de paie le reste, sauf si le TITRE designe autre chose
    if best and (bs >= 100 or not hint):
        return best["id"]
    return hint


def _add_years(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


def _doc_base_date(doc_date, year, month):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})$", doc_date or "")
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    if year and month:
        y, mo = int(year), int(month)
        return date(y + (mo == 12), (mo % 12) + 1, 1) - timedelta(days=1)
    if year:
        return date(int(year), 12, 31)
    return None


def compute_keep(rule, doc_date, year, month, event_date=""):
    if not rule:
        return {"until": "", "mode": "none", "label": "Aucune règle de conservation"}
    mode, n, days = rule["mode"], int(rule.get("annees", 0)), int(rule.get("jours", 0))
    if mode == "permanent":
        return {"until": "", "mode": "permanent", "label": "Conservation permanente"}
    if mode == "variable":
        return {"until": "", "mode": "variable", "label": "Durée variable selon l'organisme (voir le contrat)"}
    ev = None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})$", (event_date or "").strip())
    if m:
        try:
            ev = date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            ev = None
    if mode in ("years_event", "event_only"):
        if not ev:
            plus = f" + {n} an(s)" if n else ""
            return {"until": "", "mode": "event", "label": f"À définir : date de {rule.get('evenement') or 'événement'}{plus}"}
        until = _add_years(ev, n) + timedelta(days=days)
        return {"until": until.isoformat(), "mode": "date", "label": f"Jusqu'au {until.strftime('%d/%m/%Y')} ({rule['duree']})"}
    base = _doc_base_date(doc_date, year, month)
    if not base:
        return {"until": "", "mode": "event", "label": "À définir : date du document inconnue"}
    if mode == "fiscal":
        until = date((int(year) if year else base.year) + n, 12, 31)
        return {"until": until.isoformat(), "mode": "date", "label": f"Jusqu'au {until.strftime('%d/%m/%Y')} ({rule['duree']}) - estimé sur l'année du document"}
    until = _add_years(base, n) + timedelta(days=days)
    return {"until": until.isoformat(), "mode": "date", "label": f"Jusqu'au {until.strftime('%d/%m/%Y')} ({rule['duree']})"}


def retention_status(mode, until, today=None):
    today = today or date.today()
    if mode == "permanent":
        return "Permanent"
    if mode == "variable":
        return "Variable"
    if mode in ("event", "none") or not until:
        return "À définir"
    try:
        d = date.fromisoformat(until)
    except ValueError:
        return "À définir"
    if d < today:
        return "Délai écoulé"
    if d <= today + timedelta(days=180):
        return "Expire bientôt"
    return "À conserver"


# ================================================================== MISES A JOUR
def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:4]) or (0,)


def _is_local(s):
    return bool(re.match(r"^[A-Za-z]:[\\/]|^\\\\|^/", s))


def _to_local(src):
    if src.lower().startswith("file:"):
        p = urllib.parse.urlparse(src).path
        return Path(urllib.request.url2pathname(p.lstrip("/") if os.name == "nt" else p))
    return Path(src)


def _check_source(src):
    s = (src or "").strip().strip('"')
    if not s:
        raise ValueError("Aucune adresse de mise à jour n'est configurée.")
    if s.lower().startswith("https://"):
        return s, False
    if s.lower().startswith("file:") or _is_local(s):
        return s, True
    raise ValueError("Adresse refusée : utilisez https:// ou un dossier local / réseau (sécurité).")


def _read_bytes(src, timeout=20):
    s, local = _check_source(src)
    if local:
        return _to_local(s).read_bytes()
    req = urllib.request.Request(s, headers={"User-Agent": f"Archiveo/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def resolve_manifest_url(url):
    """GitHub : « releases/latest » suit le drapeau « Latest » de GitHub, qui peut rester sur une ANCIENNE release (ex. 13.2) alors que des versions plus recentes existent.
    On interroge donc la liste des releases et on prend la PLUS HAUTE version publiee (ni brouillon ni pre-version) qui contient update.json. Repli : l'adresse donnee."""
    mm = re.match(r"^https://github\.com/([^/]+)/([^/]+)/releases/latest/download/update\.json$", (url or "").strip(), re.I)
    if not mm:
        return url
    st, rels = _http_json(f"https://api.github.com/repos/{mm.group(1)}/{mm.group(2)}/releases?per_page=50")
    if st != 200 or not isinstance(rels, list):
        return url
    best = None
    for r in rels:
        if not isinstance(r, dict) or r.get("draft") or r.get("prerelease"):
            continue
        asset = next((a for a in r.get("assets", []) if isinstance(a, dict) and a.get("name") == "update.json" and a.get("browser_download_url")), None)
        if not asset:
            continue
        v = vtuple(str(r.get("tag_name") or r.get("name") or ""))
        if best is None or v > best[0]:
            best = (v, asset["browser_download_url"], r.get("tag_name") or r.get("name"))
    if not best:
        return url
    if str(best[2]).lstrip("vV") != "":
        log(f"Mises a jour : release la plus recente trouvee = {best[2]} ({best[1]})")
    return best[1]


def check_update(manifest_src):
    manifest_src = resolve_manifest_url(manifest_src)
    m = json.loads(_read_bytes(manifest_src).decode("utf-8-sig"))
    for k in ("version", "sha256"):
        if not m.get(k):
            raise ValueError(f"Manifeste invalide : champ « {k} » manquant.")
    link = m.get("url") or m.get("fichier")
    if not link:
        raise ValueError("Manifeste invalide : « url » ou « fichier » manquant.")
    s, local = _check_source(manifest_src)
    if re.match(r"^https://", link, re.I) or _is_local(link):
        zip_src = link
    elif local:
        zip_src = str(_to_local(s).parent / link)
    else:
        zip_src = urllib.parse.urljoin(s, link)
    _check_source(zip_src)
    info = {"version": str(m["version"]), "zip": zip_src, "sha256": str(m["sha256"]).lower(), "notes": m.get("notes", ""),
            "date": m.get("date", ""), "current": APP_VERSION}
    info["available"] = vtuple(info["version"]) > vtuple(APP_VERSION)
    log(f"Verification des mises a jour : actuelle={APP_VERSION} distante={info['version']} disponible={info['available']}")
    return info


def normalize_update_url(s):
    """Accepte l'adresse du depot GitHub (https://github.com/VOUS/Archiveo ou VOUS/Archiveo) et en deduit l'adresse du update.json de la derniere release ;
    toute autre adresse (update.json, dossier local ou reseau) est conservee telle quelle."""
    s = (s or "").strip().strip('"')
    if not s or s.lower().endswith(".json"):
        return s
    m_ = re.match(r"^(?:https?://)?(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/.*)?$", s, re.I)
    if not m_ and re.fullmatch(r"[\w.-]+/[\w.-]+", s) and not _is_local(s) and not Path(s).exists():
        m_ = re.match(r"^([\w.-]+)/([\w.-]+?)(?:\.git)?$", s)
    if m_:
        return f"https://github.com/{m_.group(1)}/{m_.group(2)}/releases/latest/download/update.json"
    return s


def _http_json(url, timeout=15):
    """GET JSON (API GitHub, sans identifiant). Retourne (code HTTP, objet) ; (0, message) si GitHub est injoignable."""
    req = urllib.request.Request(url, headers={"User-Agent": f"Archiveo/{APP_VERSION}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        return 0, str(e)


def diagnose_update(url):
    """Explique en clair pourquoi la verification des mises a jour echoue (depot prive ou introuvable, aucune release, release sans update.json,
    compilation GitHub en cours ou en echec). Retourne une liste de lignes."""
    mm = re.match(r"https://github\.com/([^/]+)/([^/]+)/releases/", url or "")
    if not mm:
        return ["Adresse hors GitHub : vérifiez que le fichier update.json est bien accessible à cette adresse."]
    slug = f"{mm.group(1)}/{mm.group(2)}"
    api = f"https://api.github.com/repos/{slug}"
    out = []
    st, repo = _http_json(api)
    if st == 0:
        return [f"GitHub est injoignable ({repo}) : vérifiez la connexion Internet."]
    if st == 404:
        return [f"Le dépôt https://github.com/{slug} est introuvable ou PRIVÉ : le logiciel ne peut pas lire un dépôt privé.",
                "Solution : GitHub > Settings > Danger Zone > Change visibility > Public (ou relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat, qui le rend public)."]
    if st == 403:
        return ["GitHub limite temporairement les vérifications sans identifiant : réessayez dans une heure."]
    if st != 200 or not isinstance(repo, dict):
        return [f"Réponse inattendue de GitHub (code {st})."]
    out.append(f"Dépôt {slug} : " + ("PRIVÉ" if repo.get("private") else "public"))
    st_m, man = _http_json(url)
    if st_m == 200 and isinstance(man, dict) and man.get("version"):
        vo, dv = str(man["version"]), vtuple(str(man["version"]))
        verdict = ("une mise à jour est disponible" if dv > vtuple(APP_VERSION) else "identique : vous êtes à jour" if dv == vtuple(APP_VERSION)
                   else f"PLUS ANCIENNE que la vôtre : votre version {APP_VERSION} n'est pas encore publiée en ligne (lancez ARCHIVEO_TOUT_AUTOMATIQUE.bat)")
        out.append(f"Version annoncée en ligne par update.json : {vo}" + (f" (du {man['date']})" if man.get("date") else "") + f" ; version installée : {APP_VERSION} → {verdict}.")
    elif st_m == 404:
        out.append("update.json est introuvable à l'adresse de mise à jour : aucune release « latest » ne contient ce fichier.")
    if repo.get("private"):
        out.append("Un dépôt privé ne peut pas servir aux mises à jour : passez-le en Public (Settings > Danger Zone > Change visibility).")
    st, rels = _http_json(api + "/releases?per_page=5")
    pub = [r for r in (rels or []) if isinstance(r, dict) and not r.get("draft")] if st == 200 else []
    if not pub:
        out.append("Aucune release publiée : la première compilation GitHub n'est pas terminée ou a échoué (voir ci-dessous).")
    else:
        hautes = sorted((r for r in pub if not r.get("prerelease")), key=lambda r: vtuple(str(r.get("tag_name") or "")), reverse=True)
        st_l, flag = _http_json(api + "/releases/latest")
        if hautes and st_l == 200 and isinstance(flag, dict) and vtuple(str(flag.get("tag_name") or "")) < vtuple(str(hautes[0].get("tag_name") or "")):
            out.append(f"GitHub marque « Latest » la release {flag.get('tag_name')} alors que {hautes[0].get('tag_name')} existe : Archiveo choisit maintenant lui-même la plus haute version (les anciennes copies qui lisent « latest » seront corrigées par la prochaine publication).")
        r0 = next((r for r in pub if not r.get("prerelease")), None)
        if r0 is None:
            out.append("Seules des pré-versions existent : l'adresse « latest » les ignore. Publiez une release normale.")
        else:
            noms = [a.get("name", "") for a in r0.get("assets", [])]
            if "update.json" not in noms:
                out.append(f"La release {r0.get('tag_name')} existe mais n'a pas de fichier update.json (fichiers : {', '.join(noms) or 'aucun'}) : la compilation de publication est incomplète.")
            else:
                out.append(f"La release {r0.get('tag_name')} contient update.json : si l'erreur persiste, réessayez dans quelques minutes (propagation GitHub).")
    # compilation de publication : le workflow « release.yml » (et non la derniere compilation quelconque : les tests en lancent une autre)
    st, wf = _http_json(api + "/actions/workflows/release.yml/runs?per_page=1")
    if st == 404:
        out.append("Le workflow de publication (.github/workflows/release.yml) est ABSENT du dépôt : il n'a pas été envoyé (souvent : la connexion GitHub n'a pas l'autorisation « workflow »). Relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat, qui la demande.")
    elif st == 200 and isinstance(wf, dict) and not wf.get("workflow_runs"):
        out.append("Le workflow de publication n'a JAMAIS démarré : vérifiez GitHub > onglet Actions (activer les workflows) ou relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat.")
    elif st == 200 and isinstance(wf, dict):
        r = wf["workflow_runs"][0]
        url_run = r.get("html_url")
        if r.get("status") != "completed":
            out.append(f"Compilation de publication en cours ({r.get('status')}) : patientez 15 à 40 minutes, puis cliquez sur « Vérifier maintenant ». Suivi : {url_run}")
        else:
            stj, jobs = _http_json(f"{api}/actions/runs/{r.get('id')}/jobs")
            detail = []
            if stj == 200 and isinstance(jobs, dict):
                for jb in jobs.get("jobs", []):
                    etape = next((s_.get("name") for s_ in jb.get("steps", []) if s_.get("conclusion") == "failure"), "")
                    detail.append(f"{jb.get('name')} : {jb.get('conclusion') or jb.get('status')}" + (f" (étape en échec : {etape})" if etape else ""))
            if r.get("conclusion") == "success":
                skipped = [d for d in detail if d.startswith("publier") and "skipped" in d]
                out.append("Compilation de publication terminée sans erreur" + (", mais la publication a été IGNORÉE : cette version a déjà un numéro publié (tag existant). Relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat après un changement : le numéro de version augmente seul." if skipped else ".") + f" Détail : {'; '.join(detail)}")
            else:
                out.append(f"La compilation de publication a ÉCHOUÉ ({r.get('conclusion')}) : {url_run}")
                out.extend("   " + d for d in detail)
                out.append("Envoyez Journal_Automatique\\Tout_Automatique_dernier.log (ARCHIVEO_TOUT_AUTOMATIQUE.bat) ou le nom de l'étape en échec ci-dessus.")
    return out


def default_update_url():
    """Adresse d'update.json integree a la compilation (assets/update_url.txt, ecrite par la publication GitHub automatique) ; '' si absente."""
    try:
        p = Path(resource_path("assets/update_url.txt"))
        if p.exists():
            lines = [l.strip() for l in p.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
            if lines and lines[0].lower().startswith("https://"):
                return lines[0]
    except Exception:
        pass
    return ""


def download_update(info, progress=None):
    DIRS["maj"].mkdir(parents=True, exist_ok=True)
    dest = DIRS["maj"] / f"Archiveo_{info['version']}.zip"
    s, local = _check_source(info["zip"])
    h = hashlib.sha256()
    if local:
        shutil.copyfile(_to_local(s), dest)
        h.update(dest.read_bytes())
        if progress:
            progress(100)
    else:
        req = urllib.request.Request(s, headers={"User-Agent": f"Archiveo/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
            total, done = int(r.headers.get("Content-Length") or 0), 0
            for chunk in iter(lambda: r.read(1 << 20), b""):
                f.write(chunk); h.update(chunk); done += len(chunk)
                if progress and total:
                    progress(int(done * 100 / total))
    if h.hexdigest().lower() != info["sha256"]:
        dest.unlink(missing_ok=True)
        log("Mise a jour REFUSEE : empreinte SHA-256 differente", "ERROR")
        raise ValueError("Empreinte SHA-256 incorrecte : fichier corrompu ou modifié. Mise à jour annulée.")
    with zipfile.ZipFile(dest) as z:
        if "Archiveo.exe" not in z.namelist():
            dest.unlink(missing_ok=True)
            raise ValueError("Archive invalide : Archiveo.exe est absent à la racine du ZIP.")
    log(f"Mise a jour telechargee et verifiee : {dest}")
    return dest


def build_update_script(app, new, bak, version, log_file, purge_new=True, action="Mise a jour", pid=None, journal=None, marker=None):
    """Script .bat d'application : attend la fermeture d'Archiveo (par PID, arret force apres 15 s), sauvegarde, copie (nouvelles tentatives sur fichiers verrouilles),
    restaure en cas d'echec, journalise chaque etape et ecrit un fichier resultat que l'application lit au redemarrage.
    Le dossier Data n'est exclu qu'A LA RACINE (« /XD Data » seul exclurait aussi tout sous-dossier « data » des bibliotheques)."""
    purge = 'rmdir /s /q "%NEW%" 2>nul' if purge_new else "rem sauvegarde conservee"
    jour = journal or log_file
    mark = marker or (str(Path(str(log_file)).parent / "resultat_mise_a_jour.txt"))
    if pid:
        wait = (f'tasklist /FI "PID eq {pid}" /FO CSV /NH 2>nul | find """{pid}""" >nul\n'
                'if errorlevel 1 goto go\n'
                'set /a N+=1\n'
                f'if %N% EQU 15 call :jlog "Archiveo ne se ferme pas : arret force du processus {pid}"\n'
                f'if %N% EQU 15 taskkill /F /PID {pid} >nul 2>&1')
    else:
        wait = """tasklist /FI "IMAGENAME eq Archiveo.exe" 2>nul | find /I "Archiveo.exe" >nul
if errorlevel 1 goto go
set /a N+=1"""
    return f"""@echo off
setlocal
set "APP={app}"
set "NEW={new}"
set "BAK={bak}"
set "LOG={log_file}"
set "JOUR={jour}"
set "MARK={mark}"
call :jlog "{action} {APP_VERSION} vers {version} : attente de la fermeture d'Archiveo"
set /a N=0
:wait
{wait}
if %N% GTR 45 goto timeout
timeout /t 1 /nobreak >nul
goto wait
:go
call :jlog "Archiveo ferme : sauvegarde de la version actuelle"
robocopy "%APP%" "%BAK%" /E /R:2 /W:1 /XD "%APP%\\Data" /XF Archiveo.log /NFL /NDL /NJH /NJS /NP >nul
set "RC=%errorlevel%"
call :jlog "sauvegarde : code robocopy %RC% (0 a 7 = succes)"
if %RC% GEQ 8 goto fail
robocopy "%NEW%" "%APP%" /E /R:3 /W:2 /XD "%NEW%\\Data" /XF Archiveo.log /NFL /NDL /NJH /NJS /NP >nul
set "RC=%errorlevel%"
call :jlog "copie de la nouvelle version : code robocopy %RC% (0 a 7 = succes)"
if %RC% GEQ 8 goto rollback
call :jlog "{action} appliquee : version {version}"
>"%MARK%" echo ok
>>"%MARK%" echo {version}
{purge}
start "" "%APP%\\Archiveo.exe"
exit /b 0
:rollback
call :jlog "ECHEC de la copie : restauration de la sauvegarde"
robocopy "%BAK%" "%APP%" /E /R:3 /W:2 /XD "%BAK%\\Data" /XF Archiveo.log /NFL /NDL /NJH /NJS /NP >nul
>"%MARK%" echo echec
>>"%MARK%" echo Des fichiers de l'application sont verrouilles (antivirus ou autre programme) : l'ancienne version a ete remise en place.
start "" "%APP%\\Archiveo.exe"
exit /b 1
:fail
call :jlog "ECHEC : sauvegarde impossible, mise a jour annulee"
>"%MARK%" echo echec
>>"%MARK%" echo La sauvegarde de la version actuelle a echoue (disque plein ou dossier protege) : mise a jour annulee, rien n'a ete modifie.
start "" "%APP%\\Archiveo.exe"
exit /b 1
:timeout
call :jlog "ECHEC : Archiveo ne s'est pas ferme, mise a jour annulee"
>"%MARK%" echo echec
>>"%MARK%" echo Archiveo ne s'est pas ferme a temps : mise a jour annulee. Fermez Archiveo puis recommencez.
exit /b 1
:jlog
>>"%JOUR%" echo [%date% %time%] %~1
>>"%LOG%" echo [%date% %time%] [INFO] %~1
exit /b 0
"""


def update_paths():
    return DIRS["maj"] / "journal_mise_a_jour.txt", DIRS["maj"] / "resultat_mise_a_jour.txt"


def check_install_writable():
    """Le dossier d'installation doit etre modifiable (sinon la mise a jour echouerait apres la fermeture du logiciel)."""
    probe = Path(APP) / ".archiveo_test_ecriture"
    try:
        probe.write_text("ok")
        probe.unlink()
    except Exception as e:
        raise RuntimeError(f"Le dossier d'installation n'est pas modifiable ({APP}) : {e}.\nInstallez Archiveo dans un dossier de votre profil (installateur Archiveo_Setup) ou lancez-le en administrateur.")


def apply_update(zip_path, version):
    if not getattr(sys, "frozen", False):
        raise RuntimeError("La mise à jour automatique fonctionne uniquement avec la version compilée (Archiveo.exe).")
    check_install_writable()
    ex = DIRS["maj"] / "extract"
    shutil.rmtree(ex, ignore_errors=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(ex)
    if not (ex / "Archiveo.exe").exists():
        raise RuntimeError("Archive invalide après extraction.")
    if (Path(APP) / "_internal").exists() and not (ex / "_internal").exists():
        raise RuntimeError("Archive invalide : le dossier _internal est absent du paquet de mise à jour.")
    DIRS["backup"].mkdir(parents=True, exist_ok=True)
    for p in sorted(DIRS["backup"].glob("Archiveo_*"), key=lambda p: p.stat().st_mtime)[:-2]:
        shutil.rmtree(p, ignore_errors=True)
    bak = DIRS["backup"] / f"Archiveo_{APP_VERSION}_{datetime.now():%Y%m%d_%H%M%S}"
    bat = DIRS["maj"] / "appliquer_mise_a_jour.bat"
    jour, mark = update_paths()
    mark.unlink(missing_ok=True)
    script = build_update_script(APP, ex, bak, version, LOG_FILE, pid=os.getpid(), journal=jour, marker=mark)
    bat.write_text(script.replace("\n", "\r\n"), encoding="oem" if os.name == "nt" else "utf-8", errors="replace")
    log(f"Lancement du script de mise a jour : {bat} (sauvegarde : {bak} ; journal : {jour})")
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x00000008 | 0x00000200, close_fds=True)


def read_update_result():
    """Resultat de la derniere installation (ecrit par le script) : ('ok'|'echec', detail) ou None ; le fichier est consomme."""
    _, mark = update_paths()
    try:
        lines = [l.strip() for l in mark.read_text(encoding="oem" if os.name == "nt" else "utf-8", errors="replace").splitlines() if l.strip()]
        mark.unlink(missing_ok=True)
    except Exception:
        return None
    return (lines[0], lines[1] if len(lines) > 1 else "") if lines else None


def list_app_backups():
    """Sauvegardes des versions precedentes (la plus recente en premier)."""
    try:
        return sorted([p for p in DIRS["backup"].glob("Archiveo_*") if p.is_dir()], key=lambda p: p.stat().st_mtime, reverse=True)
    except Exception:
        return []


def rollback_update():
    """Revient a la version sauvegardee avant la derniere mise a jour (le dossier Data n'est pas touche). Retourne le numero de version restauree."""
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Le retour à la version précédente fonctionne uniquement avec la version compilée (Archiveo.exe).")
    bs = list_app_backups()
    if not bs:
        raise RuntimeError("Aucune sauvegarde d'une version précédente n'a été trouvée.")
    src = bs[0]
    mv = re.match(r"Archiveo_(\d+(?:\.\d+)*)_", src.name)
    ver = mv.group(1) if mv else "precedente"
    bak = DIRS["backup"] / f"Archiveo_{APP_VERSION}_{datetime.now():%Y%m%d_%H%M%S}_avant_retour"
    bat = DIRS["maj"] / "retour_version_precedente.bat"
    DIRS["maj"].mkdir(parents=True, exist_ok=True)
    jour, mark = update_paths()
    script = build_update_script(APP, src, bak, ver, LOG_FILE, purge_new=False, action="Retour a la version precedente", pid=os.getpid(), journal=jour, marker=mark)
    bat.write_text(script.replace("\n", "\r\n"), encoding="oem" if os.name == "nt" else "utf-8", errors="replace")
    log(f"Retour a la version precedente : {bat} (source : {src}, sauvegarde actuelle : {bak})")
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x00000008 | 0x00000200, close_fds=True)
    return ver


# ================================================================== ATELIER SCAN (retouche manuelle)
RETOUCH_DEFAULT = {"mode": "gris", "brightness": 0, "contrast": 0, "gamma": 1.0, "auto_levels": True, "background": True, "bg_strength": 100,
                   "sharpen": 0, "denoise": 0, "deskew": True, "angle": 0.0, "rotate": 0, "autocrop": False, "crop_margin": 1.0,
                   "remove_borders": True, "bw_threshold": 150, "crop": None}
RETOUCH_PRESETS = {
    "Automatique (recommandé)": {},
    "Vieux document jauni": {"contrast": 20, "gamma": 1.1, "denoise": 1, "background": True, "auto_levels": True},
    "Photocopie pâle": {"contrast": 45, "brightness": 5, "gamma": 1.3, "sharpen": 40, "auto_levels": True},
    "Fax / texte seul (noir et blanc)": {"mode": "nb", "denoise": 1, "contrast": 10},
    "Couleur propre": {"mode": "couleur", "sharpen": 20, "auto_levels": True, "background": True},
    "Photo de document (sans retouche forte)": {"background": False, "auto_levels": False, "deskew": True},
}
PRESETS_FILE = DIRS["config"] / "presets_scan.json"


def load_user_presets():
    try:
        return json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_user_preset(name, params):
    d = load_user_presets()
    d[name] = {k: v for k, v in params.items() if k != "crop"}
    PRESETS_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def delete_user_preset(name):
    d = load_user_presets()
    if d.pop(name, None) is not None:
        PRESETS_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _white(img):
    return (255, 255, 255) if img.mode == "RGB" else 255


def _remove_dark_borders(img):
    a = np.array(img)
    g = a if a.ndim == 2 else a.mean(axis=2)
    h, w = g.shape
    step = max(2, int(min(h, w) * 0.004)); maxd = int(min(h, w) * 0.12)
    top = bottom = left = right = 0
    while top < maxd and g[top:top + step, :].mean() < 80: top += step
    while bottom < maxd and g[h - bottom - step:h - bottom, :].mean() < 80: bottom += step
    while left < maxd and g[:, left:left + step].mean() < 80: left += step
    while right < maxd and g[:, w - right - step:w - right].mean() < 80: right += step
    if top: a[:top] = 255
    if bottom: a[h - bottom:] = 255
    if left: a[:, :left] = 255
    if right: a[:, w - right:] = 255
    return Image.fromarray(a)


def _autocrop(img, margin_pct):
    k = 4
    g = np.asarray(img.convert("L").resize((max(1, img.width // k), max(1, img.height // k))), dtype=np.float32)
    fg = g < (np.percentile(g, 50) - 30)
    rows = fg.sum(axis=1) > max(1.0, 0.004 * fg.shape[1])
    cols = fg.sum(axis=0) > max(1.0, 0.004 * fg.shape[0])
    if not rows.any() or not cols.any():
        return img
    ys, xs = np.where(rows)[0], np.where(cols)[0]
    m = int(margin_pct / 100.0 * max(img.size))
    box = (max(0, int(xs[0]) * k - m), max(0, int(ys[0]) * k - m), min(img.width, (int(xs[-1]) + 1) * k + m), min(img.height, (int(ys[-1]) + 1) * k + m))
    return img.crop(box) if box[2] - box[0] > 20 and box[3] - box[1] > 20 else img


def retouch_stage1(img, p, ov=None):
    """Rotation, bords noirs, fond, niveaux, luminosite / contraste / gamma, redressement. (avant recadrage)"""
    ov = ov or {}
    work = img.convert("RGB" if p.get("mode") == "couleur" else "L")
    rot = int(ov.get("rotate", p.get("rotate", 0))) % 360
    if rot:
        work = work.rotate(-rot, expand=True, fillcolor=_white(work))
    if np is None:
        return work
    if p.get("remove_borders", True):
        work = _remove_dark_borders(work)
    arr = np.asarray(work, dtype=np.float32)
    lum = lambda a: a if a.ndim == 2 else a.mean(axis=2)
    if p.get("background", True):
        gimg = work if work.mode == "L" else work.convert("L")
        w, h = gimg.size
        small = gimg.resize((max(1, w // 8), max(1, h // 8)), Image.BILINEAR).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(3))
        bg = np.maximum(np.asarray(small.resize((w, h), Image.BILINEAR), dtype=np.float32), 1.0)
        fac = 1.0 + (255.0 / bg - 1.0) * float(p.get("bg_strength", 100)) / 100.0
        arr = np.clip(arr * (fac if arr.ndim == 2 else fac[..., None]), 0, 255)
    if p.get("auto_levels", True):
        lo, hi = np.percentile(lum(arr), (1, 99))
        if hi - lo > 10:
            arr = np.clip((arr - lo) / (hi - lo) * 255.0, 0, 255)
    c, b, g = float(p.get("contrast", 0)), float(p.get("brightness", 0)), max(0.2, float(p.get("gamma", 1.0)))
    if c or b or g != 1.0:
        f = (259.0 * (c + 255.0)) / (255.0 * (259.0 - c))
        arr = np.clip(f * (arr - 128.0) + 128.0 + b * 1.28, 0, 255)
        if g != 1.0:
            arr = 255.0 * np.power(arr / 255.0, 1.0 / g)
    out = Image.fromarray(arr.astype("uint8"))
    ang = float(ov.get("angle", p.get("angle", 0.0)))
    if p.get("deskew", True):
        ang += estimate_skew(np.asarray(out.convert("L"), dtype=np.float32))
    if abs(ang) >= 0.1:
        out = out.rotate(ang, resample=Image.BICUBIC, expand=True, fillcolor=_white(out))
    return out


def retouch_stage2(img, p, ov=None):
    """Recadrage, debruitage, nettete, mode final (couleur / gris / noir et blanc)."""
    ov = ov or {}
    out = img
    crop = ov.get("crop", p.get("crop"))
    if crop:
        W, H = out.size
        box = (int(crop[0] * W), int(crop[1] * H), int(crop[2] * W), int(crop[3] * H))
        if box[2] - box[0] > 10 and box[3] - box[1] > 10:
            out = out.crop(box)
    elif p.get("autocrop") and np is not None:
        out = _autocrop(out, float(p.get("crop_margin", 1.0)))
    d = int(p.get("denoise", 0))
    if d == 1:
        out = out.filter(ImageFilter.MedianFilter(3))
    elif d == 2:
        out = out.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
    elif d >= 3:
        out = out.filter(ImageFilter.MedianFilter(5))
    s = int(p.get("sharpen", 0))
    if s > 0:
        out = out.filter(ImageFilter.UnsharpMask(radius=2, percent=int(s * 2), threshold=2))
    mode = p.get("mode", "gris")
    if mode in ("nb", "nb_seuil") and np is not None:
        arr = np.asarray(out.convert("L"), dtype=np.float32)
        if mode == "nb":
            b = sauvola(arr, window=max(7, int(15 * max(out.size) / 3500)) | 1)
        else:
            b = np.where(arr > float(p.get("bw_threshold", 150)), 255, 0).astype("uint8")
        out = Image.fromarray(b)
        if d >= 1:
            out = out.filter(ImageFilter.MedianFilter(3))
    return out


def retouch_image(img, p, ov=None):
    return retouch_stage2(retouch_stage1(img, p, ov), p, ov)


def auto_params(img):
    """Suggestion de reglages a partir d'une page (fond jauni, contraste faible...)."""
    p = dict(RETOUCH_DEFAULT)
    if np is None:
        return p
    g = np.asarray(img.convert("L").resize((max(1, img.width // 4), max(1, img.height // 4))), dtype=np.float32)
    lo, hi = np.percentile(g, (2, 98))
    if hi - lo < 110:
        p["contrast"] = 25
    if np.percentile(g, 50) < 170:
        p["gamma"] = 1.2
    return p


def render_page_img(page, dpi, color=False):
    r = page.rect
    px = (r.width * dpi / 72.0) * (r.height * dpi / 72.0)
    if px > 40e6:
        dpi = int(dpi * (40e6 / px) ** 0.5)
    if color:
        pix = page.get_pixmap(dpi=int(round(dpi)), colorspace=fitz.csRGB, alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return render_gray(page, dpi)


def retouch_pdf(src_path, p, overrides=None, dpi=300, quality=85, do_ocr=True, progress=None):
    """Applique les reglages a toutes les pages, relit par OCR (IA ou Tesseract) et ecrit un PDF net et consultable (Data/Temp)."""
    overrides = overrides or {}
    src = fitz.open(src_path)
    out = fitz.open()
    n = len(src)
    color = p.get("mode") == "couleur"
    bw = p.get("mode") in ("nb", "nb_seuil")
    for i in range(n):
        if progress:
            progress(int(i * 100 / n), f"Page {i + 1}/{n} : retouche")
        res = retouch_image(render_page_img(src[i], dpi, color), p, overrides.get(i))
        items = []
        if do_ocr and ocr_possible():
            if progress:
                progress(int((i + 0.5) * 100 / n), f"Page {i + 1}/{n} : lecture OCR ({ocr_engine_label()})")
            try:
                items = ocr_pack(res, "atelier", dpi, bw)["items"]
            except Exception:
                log_exception(f"OCR atelier page {i + 1}")
        d = fitz.open("pdf", make_searchable_pdf(res, items, dpi, quality, bw))
        out.insert_pdf(d)
        d.close()
    path = DIRS["tmp"] / f"retouche_{uuid.uuid4().hex[:10]}.pdf"
    out.save(str(path), deflate=True, garbage=3)
    out.close(); src.close()
    if progress:
        progress(100, "Terminé")
    log(f"Atelier scan : {Path(src_path).name} -> {path.name} ({n} page(s), {dpi} dpi, mode {p.get('mode')}, OCR={do_ocr})")
    return str(path)


def build_scan_pdf(images, path, dpi=300, quality=85, do_ocr=True, bw=False, progress=None):
    """Pages numerisees (PIL) -> PDF net, avec texte OCR invisible (IA ou Tesseract) si do_ocr."""
    out = fitz.open()
    n = len(images)
    for i, im in enumerate(images):
        im = im if im.mode in ("L", "RGB") else im.convert("L" if im.mode == "1" else "RGB")
        items = []
        if do_ocr and ocr_possible():
            if progress:
                progress(int(i * 100 / max(1, n)), f"Page {i + 1}/{n} : lecture OCR ({ocr_engine_label()})")
            try:
                items = ocr_pack(im, "numerisation", dpi, bw)["items"]
            except Exception:
                log_exception(f"OCR de numerisation page {i + 1}")
        elif progress:
            progress(int(i * 100 / max(1, n)), f"Page {i + 1}/{n}")
        d = fitz.open("pdf", make_searchable_pdf(im, items, dpi, quality, bw))
        out.insert_pdf(d)
        d.close()
    out.save(str(path), deflate=True, garbage=3)
    out.close()
    if progress:
        progress(100, "Terminé")
    log(f"PDF de numerisation : {path} ({n} page(s), OCR={do_ocr}, moteur={ocr_engine_label() if do_ocr else '-'})")
    return str(path)


# ================================================================== SAUVEGARDE / RESTAURATION
BACKUP_KEEP = 5


def default_backup_dir():
    return Path.home() / "Documents" / "Archiveo_Sauvegardes"


def _backup_files():
    files = []
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dbp = DIRS["base"] / "archiveo.db"
    tmpdb = None
    if dbp.exists():
        tmpdb = DIRS["tmp"] / f"db_{ts}.db"
        src, dst = sqlite3.connect(dbp), sqlite3.connect(tmpdb)
        try:
            src.backup(dst)
        finally:
            dst.close(); src.close()
        files.append((tmpdb, "Data/Base/archiveo.db"))
    for part in ("Config", "Bibliotheque", "Originaux"):
        root = DATA / part
        for p in sorted(root.rglob("*")) if root.exists() else []:
            if p.is_file():
                files.append((p, f"Data/{part}/{p.relative_to(root).as_posix()}"))
    return files, tmpdb


def make_backup(dest_dir, keep=None, progress=None, password=None, mirror_dir=None):
    """ZIP complet : base de donnees (copie coherente), reglages, documents classes et originaux. Retourne (chemin, manifeste)."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    files, tmpdb = _backup_files()
    ndocs = 0
    try:
        c = sqlite3.connect(DIRS["base"] / "archiveo.db")
        ndocs = c.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        c.close()
    except Exception:
        pass
    name = f"Archiveo_Sauvegarde_{datetime.now():%Y%m%d_%H%M%S}.zip"
    part = dest_dir / (name + ".part")
    manifest = {"application": "Archiveo", "version": APP_VERSION, "date": datetime.now().isoformat(timespec="seconds"),
                "documents": ndocs, "fichiers": len(files)}
    try:
        with zipfile.ZipFile(part, "w") as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1), compress_type=zipfile.ZIP_DEFLATED)
            for i, (p, arc) in enumerate(files):
                comp = zipfile.ZIP_STORED if p.suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg") else zipfile.ZIP_DEFLATED
                z.write(p, arc, compress_type=comp)
                if progress and i % 5 == 0:
                    progress(int(i * 100 / max(1, len(files))), f"{i + 1}/{len(files)} fichiers")
        final = dest_dir / name
        part.replace(final)
    finally:
        if tmpdb:
            tmpdb.unlink(missing_ok=True)
        if part.exists():
            part.unlink(missing_ok=True)
    if password:
        if progress:
            progress(96, "Chiffrement...")
        enc = final.with_name(final.name + ".enc")
        encrypt_file(final, enc, password)
        final.unlink()
        final = enc
        manifest["chiffree"] = True
    keep = BACKUP_KEEP if keep is None else int(keep)
    _prune_backups(dest_dir, keep)
    if mirror_dir:
        try:
            md = Path(mirror_dir)
            md.mkdir(parents=True, exist_ok=True)
            shutil.copy2(final, md / final.name)
            _prune_backups(md, keep)
            manifest["miroir"] = str(md / final.name)
        except Exception as e:
            log_exception("Copie de la sauvegarde vers le dossier miroir")
            manifest["miroir_erreur"] = str(e)
    if progress:
        progress(100, "Terminé")
    log(f"Sauvegarde creee : {final} ({final.stat().st_size / 1048576:.1f} Mo, {ndocs} document(s), {len(files)} fichier(s))")
    return final, manifest


def _backup_candidates(d):
    return sorted(p for p in Path(d).glob("Archiveo_Sauvegarde_*") if p.suffix.lower() in (".zip", ".enc")) if Path(d).exists() else []


def _prune_backups(d, keep):
    olds = _backup_candidates(d)
    for o in (olds[:-keep] if keep > 0 else []):
        try:
            o.unlink()
        except Exception:
            pass


def list_backups(dest_dir):
    d = Path(dest_dir)
    out = []
    for p in reversed(_backup_candidates(d)):
        out.append({"path": str(p), "name": p.name, "size": p.stat().st_size, "mtime": datetime.fromtimestamp(p.stat().st_mtime)})
    return out


def read_backup_manifest(zip_path, password=None):
    if str(zip_path).lower().endswith(".enc"):
        raise ValueError("Sauvegarde chiffrée : déchiffrez-la d'abord (decrypt_backup).")
    with zipfile.ZipFile(zip_path) as z:
        if "manifest.json" not in z.namelist() or "Data/Base/archiveo.db" not in z.namelist():
            raise ValueError("Ce fichier n'est pas une sauvegarde Archiveo valide.")
        return json.loads(z.read("manifest.json").decode("utf-8"))


def restore_backup(zip_path, progress=None):
    """Remet la base, les reglages, les documents et les originaux de la sauvegarde dans Data/. A appeler base fermee.
    Une sauvegarde de securite (base + reglages actuels) est creee avant."""
    manifest = read_backup_manifest(zip_path)
    DIRS["backup"].mkdir(parents=True, exist_ok=True)
    safe = DIRS["backup"] / f"avant_restauration_{datetime.now():%Y%m%d_%H%M%S}.zip"
    with zipfile.ZipFile(safe, "w", zipfile.ZIP_DEFLATED) as z:
        for part in ("Base", "Config"):
            for p in (DATA / part).rglob("*") if (DATA / part).exists() else []:
                if p.is_file():
                    z.write(p, f"Data/{part}/{p.relative_to(DATA / part).as_posix()}")
    root = DATA.resolve()
    with zipfile.ZipFile(zip_path) as z:
        members = [m for m in z.infolist() if m.filename.startswith("Data/") and not m.is_dir()]
        for i, m in enumerate(members):
            target = (DATA / m.filename[len("Data/"):]).resolve()
            if root not in target.parents:
                raise ValueError(f"Chemin refuse dans la sauvegarde : {m.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(m) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            if progress and i % 5 == 0:
                progress(int(i * 100 / max(1, len(members))), f"{i + 1}/{len(members)} fichiers")
    if progress:
        progress(100, "Terminé")
    log(f"Restauration terminee depuis {zip_path} ({manifest.get('documents', '?')} document(s)) ; securite : {safe}")
    return manifest


# ================================================================== 9.4 : DIAGNOSTIC, EXPORTS, DOSSIER SURVEILLE
def run_diagnostic(db=None):
    """Controles de sante. Retourne une liste (controle, etat 'ok'|'warn'|'err', detail)."""
    import importlib.util as u
    rows = []
    def add(name, state, detail):
        rows.append((name, state, str(detail)))
    add("Version", "ok", f"Archiveo {APP_VERSION} · Python {platform.python_version()} · {platform.platform()}")
    add("PyMuPDF (lecture des PDF)", "ok" if fitz is not None else "err",
        (getattr(fitz, "VersionBind", "") or "chargé") if fitz is not None else "non chargé : l'import PDF est impossible (voir le journal)")
    for mod, nom, need in (("PIL", "Pillow (images)", True), ("numpy", "NumPy (traitement d'image)", True), ("zeroconf", "Zeroconf (détection réseau des scanners)", False), ("win32com", "pywin32 (scanner WIA)", False)):
        try: ok = u.find_spec(mod) is not None
        except (ValueError, ImportError): ok = mod in sys.modules
        add(nom, "ok" if ok else ("err" if need else "warn"), "présent" if ok else ("absent" if need else "absent : fonction réseau/WIA limitée"))
    ai = ai_installed()
    add("OCR par IA (RapidOCR)", "ok" if ai else "warn", "installé" if ai else "non installé (téléchargé au premier usage ou OCR Tesseract utilisé)")
    add("OCR Tesseract (français)", "ok" if OCR_READY else "warn", f"données : {OCR_TESSDATA}" if OCR_READY else "fra.traineddata absent : à télécharger depuis Réglages")
    add("Moteur OCR utilisé", "ok" if ocr_possible() else "warn", ocr_engine_label() + ("" if ocr_possible() else " (les PDF contenant déjà du texte restent lisibles)"))
    for key in ("base", "config"):
        try:
            ok = _writable(DIRS[key])
        except Exception:
            ok = False
        add(f"Dossier {key} en écriture", "ok" if ok else "err", str(DIRS[key]))
    try:
        free = shutil.disk_usage(str(DIRS["base"])).free / 1e9
        add("Espace disque libre", "ok" if free > 2 else "warn", f"{free:.1f} Go")
    except Exception as e:
        add("Espace disque libre", "warn", e)
    if db is not None:
        try:
            integ = db.conn.execute("PRAGMA integrity_check").fetchone()[0]
            add("Intégrité de la base", "ok" if integ == "ok" else "err", integ)
            docs = db.conn.execute("SELECT id, title, stored_path, original_path FROM documents").fetchall()
            miss = [d for d in docs if d["stored_path"] and not Path(d["stored_path"]).exists()]
            add("Documents présents sur le disque", "ok" if not miss else "err",
                f"{len(docs)} document(s)" if not miss else f"{len(miss)} fichier(s) introuvable(s), par ex. : " + " ; ".join(str(d["title"] or d["stored_path"]) for d in miss[:3]))
            miss_o = [d for d in docs if d["original_path"] and not Path(d["original_path"]).exists()]
            add("Originaux des scans", "ok" if not miss_o else "warn", "tous présents" if not miss_o else f"{len(miss_o)} original(aux) introuvable(s)")
        except Exception as e:
            add("Base de données", "err", e)
    return rows


def diagnostic_text(rows):
    sym = {"ok": "[OK]  ", "warn": "[ATTENTION]  ", "err": "[ERREUR]  "}
    return "\n".join(f"{sym.get(s, '')}{n} : {d}" for n, s, d in rows)


def _amount_float(txt):
    a = parse_amount(txt or "")
    if not a:
        return None
    try:
        return float(a.replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except ValueError:
        return None


EXPORT_COLUMNS = (("title", "Titre"), ("category", "Rangement"), ("doc_type", "Type"), ("issuer", "Émetteur"), ("number", "N°"), ("amount", "Valeur"),
                  ("doc_date", "Date"), ("keep_until", "Conserver jusqu'au"), ("pages", "Pages"), ("status", "Statut"), ("stored_path", "Fichier"))


def export_csv(rows, dest):
    """CSV lisible par Excel (UTF-8 avec BOM, separateur point-virgule)."""
    import csv
    with open(dest, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([n for _, n in EXPORT_COLUMNS])
        for r in rows:
            w.writerow([("" if r[k] is None else r[k]) for k, _ in EXPORT_COLUMNS])
    return len(rows)


def export_totals_csv(rows, dest):
    """Totaux par emetteur et par annee (nombre de documents et somme des valeurs lues)."""
    import csv
    agg = {}
    for r in rows:
        key = (r["issuer"] or "(sans émetteur)", r["year"] or (str(r["doc_date"] or "")[-4:] if r["doc_date"] else "") or "(sans année)")
        n, tot, nv = agg.get(key, (0, 0.0, 0))
        v = _amount_float(r["amount"])
        agg[key] = (n + 1, tot + (v or 0.0), nv + (1 if v is not None else 0))
    with open(dest, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Émetteur", "Année", "Documents", "Documents avec valeur", "Total des valeurs"])
        for (iss, yr), (n, tot, nv) in sorted(agg.items()):
            w.writerow([iss, yr, n, nv, f"{tot:.2f}".replace(".", ",")])
    return len(agg)


def export_dossier(rows, dest, merge=True):
    """Dossier justificatif : un PDF unique avec signets (merge=True) ou un ZIP des fichiers + index.csv. Retourne (exportes, ignores)."""
    dest = Path(dest)
    done, skipped = [], []
    if merge:
        if fitz is None:
            raise RuntimeError("PyMuPDF indisponible")
        out, toc = fitz.open(), []
        for r in rows:
            p = Path(r["stored_path"] or "")
            if not p.exists():
                skipped.append(r["title"] or str(p)); continue
            try:
                src = fitz.open(str(p)); start = len(out); out.insert_pdf(src); n = len(src); src.close()
                toc.append([1, str(r["title"] or p.stem)[:120], start + 1]); done.append(r["title"] or p.stem)
            except Exception:
                log_exception(f"Export dossier : {p}"); skipped.append(r["title"] or str(p))
        if not done:
            out.close(); return done, skipped
        try:
            out.set_toc(toc)
        except Exception:
            log_exception("Export dossier : signets")
        out.save(str(dest), garbage=3, deflate=True); out.close()
    else:
        used = set()
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            for r in rows:
                p = Path(r["stored_path"] or "")
                if not p.exists():
                    skipped.append(r["title"] or str(p)); continue
                name, i = safe_name(p.name), 1
                while name.lower() in used:
                    name = f"{safe_name(p.stem)} ({i}){p.suffix}"; i += 1
                used.add(name.lower()); z.write(p, name); done.append(r["title"] or p.stem)
            tmp = DIRS["base"] / "_index_export.csv"
            export_csv(rows, tmp); z.write(tmp, "index.csv"); tmp.unlink()
    return done, skipped


def watch_candidates(folder, seen, min_age=6):
    """PDF nouveaux du dossier surveille (non vus, non modifies depuis min_age secondes). Retourne [(chemin, cle)]."""
    out = []
    try:
        for p in Path(folder).glob("*.pdf"):
            try:
                st = p.stat()
            except OSError:
                continue
            key = f"{p.name.lower()}|{st.st_size}|{int(st.st_mtime)}"
            if key in seen or st.st_size == 0 or time.time() - st.st_mtime < min_age:
                continue
            out.append((str(p), key))
    except OSError:
        pass
    return sorted(out)


# ================================================================== 9.5 : ETIQUETTES, CHAMPS, VUES, REGLES, SUJETS, VERSIONS, HISTORIQUE, COURRIEL
def ensure_extras(conn):
    c = conn
    c.execute("CREATE TABLE IF NOT EXISTS client_aliases (alias_key TEXT PRIMARY KEY, canonical TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS tags (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, color TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS doc_tags (doc_id INTEGER, tag_id INTEGER, PRIMARY KEY(doc_id, tag_id))")
    c.execute("CREATE TABLE IF NOT EXISTS field_defs (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, ftype TEXT DEFAULT 'texte')")
    c.execute("CREATE TABLE IF NOT EXISTS doc_fields (doc_id INTEGER, field_id INTEGER, value TEXT, PRIMARY KEY(doc_id, field_id))")
    c.execute("CREATE TABLE IF NOT EXISTS saved_views (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, filters TEXT, pinned INTEGER DEFAULT 1)")
    c.execute("CREATE TABLE IF NOT EXISTS import_rules (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, field TEXT, op TEXT, value TEXT, actions TEXT, active INTEGER DEFAULT 1)")
    c.execute("CREATE TABLE IF NOT EXISTS subjects (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, kind TEXT, note TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS subject_events (id INTEGER PRIMARY KEY AUTOINCREMENT, subject_id INTEGER, label TEXT, due_date TEXT, note TEXT, done INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS doc_versions (id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id INTEGER, path TEXT, note TEXT, created_at TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS retention_log (id INTEGER PRIMARY KEY AUTOINCREMENT, batch TEXT, doc_id INTEGER, rule_id TEXT, keep_until TEXT, keep_mode TEXT, keep_note TEXT, ts TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS field_hints (scope TEXT, key TEXT, field TEXT, hint TEXT, n INTEGER DEFAULT 1, PRIMARY KEY(scope, key, field, hint))")
    c.execute("CREATE TABLE IF NOT EXISTS field_antihints (scope TEXT, key TEXT, field TEXT, hint TEXT, n INTEGER DEFAULT 1, PRIMARY KEY(scope, key, field, hint))")
    c.execute("CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id INTEGER, label TEXT, due_date TEXT, source TEXT, done INTEGER DEFAULT 0, snooze_until TEXT, created_at TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(due_date)")
    c.execute("CREATE TABLE IF NOT EXISTS issuer_alias (alias TEXT PRIMARY KEY, canonical TEXT, n INTEGER DEFAULT 1)")
    c.execute("CREATE TABLE IF NOT EXISTS field_feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, doc_id INTEGER, field TEXT, template_id INTEGER, issuer TEXT, proposed TEXT, final TEXT, proposed_label TEXT, final_label TEXT, source TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS date_feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, doc_id INTEGER, template_id INTEGER, issuer TEXT, proposed TEXT, final TEXT, proposed_label TEXT, final_label TEXT, source TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS action_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, action TEXT, doc_id INTEGER, detail TEXT)")
    try:
        c.execute("ALTER TABLE documents ADD COLUMN subject_id INTEGER")
    except sqlite3.OperationalError:
        pass
    c.commit()


def _ext(f):
    setattr(Database, f.__name__, f)
    return f


SUBJECT_KINDS = ("Véhicule", "Logement", "Contrat", "Personne", "Santé", "Travaux", "Autre")
RULE_FIELDS = {"issuer": "Émetteur", "doc_type": "Type", "category": "Rangement", "title": "Titre", "amount": "Valeur", "text": "Texte du document"}
RULE_OPS = ("contient", "est", "commence par")
FIELD_TYPES = ("texte", "nombre", "date")


@_ext
def log_action(self, action, doc_id=None, detail=""):
    self.conn.execute("INSERT INTO action_log(ts, action, doc_id, detail) VALUES (?,?,?,?)", (datetime.now().isoformat(timespec="seconds"), action, doc_id, str(detail)[:500]))
    self.conn.commit()


@_ext
def action_rows(self, doc_id=None, limit=500):
    if doc_id:
        return self.conn.execute("SELECT a.*, d.title FROM action_log a LEFT JOIN documents d ON d.id=a.doc_id WHERE a.doc_id=? ORDER BY a.id DESC LIMIT ?", (doc_id, limit)).fetchall()
    return self.conn.execute("SELECT a.*, d.title FROM action_log a LEFT JOIN documents d ON d.id=a.doc_id ORDER BY a.id DESC LIMIT ?", (limit,)).fetchall()


@_ext
def tag_all(self):
    return self.conn.execute("SELECT t.id, t.name, t.color, (SELECT COUNT(*) FROM doc_tags d WHERE d.tag_id=t.id) AS n FROM tags t ORDER BY t.name COLLATE NOCASE").fetchall()


@_ext
def tag_id(self, name, create=True):
    name = clean(name)
    if not name:
        return None
    r = self.conn.execute("SELECT id FROM tags WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    if r:
        return r[0]
    if not create:
        return None
    cur = self.conn.execute("INSERT INTO tags(name) VALUES (?)", (name,)); self.conn.commit()
    return cur.lastrowid


@_ext
def tag_delete(self, tid):
    self.conn.execute("DELETE FROM doc_tags WHERE tag_id=?", (tid,)); self.conn.execute("DELETE FROM tags WHERE id=?", (tid,)); self.conn.commit()


@_ext
def tag_rename(self, tid, name):
    name = clean(name)
    if not name:
        return False
    try:
        self.conn.execute("UPDATE tags SET name=? WHERE id=?", (name, tid)); self.conn.commit(); return True
    except sqlite3.IntegrityError:
        return False


@_ext
def doc_tag_names(self, doc_id):
    return [r[0] for r in self.conn.execute("SELECT t.name FROM doc_tags d JOIN tags t ON t.id=d.tag_id WHERE d.doc_id=? ORDER BY t.name COLLATE NOCASE", (doc_id,))]


@_ext
def tags_map(self):
    out = {}
    for r in self.conn.execute("SELECT d.doc_id, t.name FROM doc_tags d JOIN tags t ON t.id=d.tag_id ORDER BY t.name COLLATE NOCASE"):
        out.setdefault(r[0], []).append(r[1])
    return out


@_ext
def tag_apply(self, doc_ids, add=(), remove=()):
    for name in add:
        tid = self.tag_id(name)
        for d in doc_ids:
            if tid:
                self.conn.execute("INSERT OR IGNORE INTO doc_tags(doc_id, tag_id) VALUES (?,?)", (d, tid))
    for name in remove:
        tid = self.tag_id(name, create=False)
        for d in doc_ids:
            if tid:
                self.conn.execute("DELETE FROM doc_tags WHERE doc_id=? AND tag_id=?", (d, tid))
    self.conn.commit()


def split_tags(text):
    return [t for t in (clean(x) for x in re.split(r"[;,\n]", text or "")) if t]


@_ext
def field_all(self):
    return self.conn.execute("SELECT * FROM field_defs ORDER BY name COLLATE NOCASE").fetchall()


@_ext
def field_add(self, name, ftype="texte"):
    name = clean(name)
    if not name:
        return None
    r = self.conn.execute("SELECT id FROM field_defs WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    if r:
        return r[0]
    cur = self.conn.execute("INSERT INTO field_defs(name, ftype) VALUES (?,?)", (name, ftype if ftype in FIELD_TYPES else "texte")); self.conn.commit()
    return cur.lastrowid


@_ext
def field_delete(self, fid):
    self.conn.execute("DELETE FROM doc_fields WHERE field_id=?", (fid,)); self.conn.execute("DELETE FROM field_defs WHERE id=?", (fid,)); self.conn.commit()


@_ext
def field_values(self, doc_id):
    return self.conn.execute("SELECT f.id, f.name, f.ftype, COALESCE(v.value,'') AS value FROM field_defs f LEFT JOIN doc_fields v ON v.field_id=f.id AND v.doc_id=? ORDER BY f.name COLLATE NOCASE", (doc_id,)).fetchall()


@_ext
def field_set(self, doc_id, field_id, value):
    value = (value or "").strip()
    if value:
        self.conn.execute("INSERT OR REPLACE INTO doc_fields(doc_id, field_id, value) VALUES (?,?,?)", (doc_id, field_id, value))
    else:
        self.conn.execute("DELETE FROM doc_fields WHERE doc_id=? AND field_id=?", (doc_id, field_id))
    self.conn.commit()


VIEW_KEYS = ("q", "category", "doc_type", "year", "month", "status", "tag", "subject_id", "field", "keep", "amount_min", "amount_max")


@_ext
def view_all(self):
    return self.conn.execute("SELECT * FROM saved_views ORDER BY name COLLATE NOCASE").fetchall()


@_ext
def view_save(self, name, filters, pinned=True):
    name = clean(name)
    if not name:
        return None
    f = json.dumps({k: v for k, v in filters.items() if k in VIEW_KEYS and v not in (None, "", [])}, ensure_ascii=False)
    r = self.conn.execute("SELECT id FROM saved_views WHERE name=?", (name,)).fetchone()
    if r:
        self.conn.execute("UPDATE saved_views SET filters=?, pinned=? WHERE id=?", (f, int(pinned), r[0])); vid = r[0]
    else:
        vid = self.conn.execute("INSERT INTO saved_views(name, filters, pinned) VALUES (?,?,?)", (name, f, int(pinned))).lastrowid
    self.conn.commit()
    return vid


@_ext
def view_delete(self, vid):
    self.conn.execute("DELETE FROM saved_views WHERE id=?", (vid,)); self.conn.commit()


@_ext
def view_rows(self, filters):
    f = filters or {}
    rows = self.search(f.get("q", ""), f.get("category"), f.get("doc_type"), f.get("year"), f.get("month"), f.get("status"), f.get("tag"), f.get("subject_id"), tuple(f["field"]) if f.get("field") else None, light=True)
    if f.get("keep"):
        rows = [r for r in rows if retention_status(r["keep_mode"], r["keep_until"]) == f["keep"]]
    lo, hi = f.get("amount_min"), f.get("amount_max")
    if lo is not None or hi is not None:
        keep = []
        for r in rows:
            v = _amount_float(r["amount"])
            if v is not None and (lo is None or v >= lo) and (hi is None or v <= hi):
                keep.append(r)
        rows = keep
    return rows


@_ext
def subject_all(self):
    return self.conn.execute("SELECT s.*, (SELECT COUNT(*) FROM documents d WHERE d.subject_id=s.id) AS n, (SELECT COUNT(*) FROM subject_events e WHERE e.subject_id=s.id AND e.done=0) AS pending FROM subjects s ORDER BY s.name COLLATE NOCASE").fetchall()


@_ext
def subject_id_by_name(self, name, kind="Autre", create=True):
    name = clean(name)
    if not name:
        return None
    r = self.conn.execute("SELECT id FROM subjects WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    if r:
        return r[0]
    if not create:
        return None
    cur = self.conn.execute("INSERT INTO subjects(name, kind, note) VALUES (?,?,?)", (name, kind, "")); self.conn.commit()
    return cur.lastrowid


@_ext
def subject_delete(self, sid):
    self.conn.execute("UPDATE documents SET subject_id=NULL WHERE subject_id=?", (sid,)); self.conn.execute("DELETE FROM subject_events WHERE subject_id=?", (sid,))
    self.conn.execute("DELETE FROM subjects WHERE id=?", (sid,)); self.conn.commit()


@_ext
def subject_set(self, doc_ids, sid):
    for d in doc_ids:
        self.conn.execute("UPDATE documents SET subject_id=? WHERE id=?", (sid, d))
    self.conn.commit()


@_ext
def event_add(self, sid, label, due, note=""):
    self.conn.execute("INSERT INTO subject_events(subject_id, label, due_date, note) VALUES (?,?,?,?)", (sid, clean(label), due, note)); self.conn.commit()


@_ext
def event_all(self, sid):
    return self.conn.execute("SELECT * FROM subject_events WHERE subject_id=? ORDER BY done, due_date", (sid,)).fetchall()


@_ext
def event_set_done(self, eid, done=True):
    self.conn.execute("UPDATE subject_events SET done=? WHERE id=?", (int(done), eid)); self.conn.commit()


@_ext
def event_delete(self, eid):
    self.conn.execute("DELETE FROM subject_events WHERE id=?", (eid,)); self.conn.commit()


@_ext
def events_due(self, days=30):
    lim = (date.today() + timedelta(days=days)).isoformat()
    return self.conn.execute("SELECT e.*, s.name AS subject FROM subject_events e JOIN subjects s ON s.id=e.subject_id WHERE e.done=0 AND e.due_date<>'' AND e.due_date<=? ORDER BY e.due_date", (lim,)).fetchall()


@_ext
def rule_all(self):
    return self.conn.execute("SELECT * FROM import_rules ORDER BY id").fetchall()


@_ext
def rule_save(self, rid, name, field, op, value, actions, active=True):
    a = json.dumps(actions, ensure_ascii=False)
    if rid:
        self.conn.execute("UPDATE import_rules SET name=?, field=?, op=?, value=?, actions=?, active=? WHERE id=?", (name, field, op, value, a, int(active), rid))
    else:
        rid = self.conn.execute("INSERT INTO import_rules(name, field, op, value, actions, active) VALUES (?,?,?,?,?,?)", (name, field, op, value, a, int(active))).lastrowid
    self.conn.commit()
    return rid


@_ext
def rule_delete(self, rid):
    self.conn.execute("DELETE FROM import_rules WHERE id=?", (rid,)); self.conn.commit()


def rule_matches(rule, ctx):
    hay, needle = fold(str(ctx.get(rule["field"]) or "")), fold(rule["value"] or "")
    if not needle:
        return False
    op = rule["op"]
    return hay == needle if op == "est" else (hay.startswith(needle) if op == "commence par" else needle in hay)


LEARN_TAGS = True


@_ext
def suggest_tags(self, issuer):
    """Etiquettes que vous avez deja mises sur la plupart des documents du meme emetteur (au moins 2 documents et 60 %)."""
    issuer = clean(issuer or "")
    if not issuer:
        return []
    docs = [r[0] for r in self.conn.execute("SELECT id FROM documents WHERE issuer=? COLLATE NOCASE", (issuer,))]
    if len(docs) < 2:
        return []
    q = ",".join("?" * len(docs))
    out = []
    for name, n in self.conn.execute(f"SELECT t.name, COUNT(*) FROM doc_tags d JOIN tags t ON t.id=d.tag_id WHERE d.doc_id IN ({q}) GROUP BY t.id", docs):
        if n >= 2 and n >= 0.6 * len(docs):
            out.append(name)
    return out


@_ext
def rules_values(self, v, a):
    """Applique les regles a des valeurs avant insertion (categorie/type renseignes s'ils sont vides). Retourne les actions a appliquer apres insertion."""
    ctx = {"issuer": v.get("issuer"), "doc_type": v.get("doc_type"), "category": v.get("category"), "title": v.get("title"), "amount": v.get("amount"), "text": (a or {}).get("text", "")}
    post = []
    for r in self.rule_all():
        if not r["active"] or not rule_matches(r, ctx):
            continue
        try:
            act = json.loads(r["actions"] or "{}")
        except ValueError:
            continue
        if act.get("category") and not v.get("category"):
            v["category"] = act["category"]
        if act.get("doc_type") and not v.get("doc_type"):
            v["doc_type"] = act["doc_type"]
        post.append((r["name"], act))
    if LEARN_TAGS:
        learned = self.suggest_tags(v.get("issuer"))
        if learned:
            post.append(("Étiquettes apprises", {"add_tags": learned}))
    return post


@_ext
def rules_post(self, doc_id, post):
    n = 0
    for name, act in post:
        tags = [t for t in act.get("add_tags", []) if t]
        if tags:
            self.tag_apply([doc_id], add=tags); n += 1
        if act.get("subject"):
            cur = self.conn.execute("SELECT subject_id FROM documents WHERE id=?", (doc_id,)).fetchone()
            if cur and not cur[0]:
                self.subject_set([doc_id], self.subject_id_by_name(act["subject"], act.get("subject_kind", "Autre"))); n += 1
        for fname, fval in (act.get("fields") or {}).items():
            fid = self.field_add(fname)
            if fid and not any(x["value"] for x in self.field_values(doc_id) if x["id"] == fid):
                self.field_set(doc_id, fid, fval); n += 1
        self.log_action("règle", doc_id, f"Règle « {name} » appliquée")
    self.auto_events(doc_id)
    return n


@_ext
def rules_apply_existing(self):
    self.snapshot("regles_existants")
    docs = self.conn.execute("SELECT * FROM documents").fetchall(); touched = 0
    for d in docs:
        post = self.rules_values({"issuer": d["issuer"], "doc_type": d["doc_type"], "category": d["category"], "title": d["title"], "amount": d["amount"]}, {"text": d["text"] or ""})
        if post and self.rules_post(d["id"], post):
            touched += 1
    return touched


@_ext
def version_add(self, doc_id, path, note=""):
    p = Path(path or "")
    if not p.exists():
        return None
    folder = DIRS["orig"] / "_Versions" / str(doc_id); folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{datetime.now():%Y%m%d_%H%M%S_%f}.pdf"
    shutil.copy2(p, dest)
    vid = self.conn.execute("INSERT INTO doc_versions(doc_id, path, note, created_at) VALUES (?,?,?,?)", (doc_id, str(dest), note, datetime.now().isoformat(timespec="seconds"))).lastrowid
    self.conn.commit()
    return vid


@_ext
def version_all(self, doc_id):
    return self.conn.execute("SELECT * FROM doc_versions WHERE doc_id=? ORDER BY id DESC", (doc_id,)).fetchall()


@_ext
def version_restore(self, vid):
    v = self.conn.execute("SELECT * FROM doc_versions WHERE id=?", (vid,)).fetchone()
    if not v or not Path(v["path"]).exists():
        raise FileNotFoundError("Fichier de version introuvable")
    d = self.conn.execute("SELECT * FROM documents WHERE id=?", (v["doc_id"],)).fetchone()
    self.version_add(d["id"], d["stored_path"], "Avant restauration")
    shutil.copy2(v["path"], d["stored_path"])
    text = ""
    if fitz is not None:
        try:
            doc = fitz.open(d["stored_path"]); text = "\n".join(pg.get_text() for pg in doc); doc.close()
        except Exception:
            log_exception("Restauration de version : lecture")
    if text.strip():
        self.conn.execute("UPDATE documents SET text=? WHERE id=?", (text, d["id"]))
    self.conn.commit()
    self.log_action("version", d["id"], f"Version du {v['created_at']} restaurée")


def fetch_mail_pdfs(server, port, user, password, folder, dest_dir, seen, use_ssl=True, since_days=30, max_msgs=60):
    """Telecharge les PDF en piece jointe (lecture seule : messages ni marques lus ni supprimes). Retourne (fichiers, nouvelles_cles, messages_examines)."""
    import imaplib, email
    from email.header import decode_header, make_header
    dest = Path(dest_dir); dest.mkdir(parents=True, exist_ok=True)
    cls = imaplib.IMAP4_SSL if use_ssl else imaplib.IMAP4
    box = cls(server, int(port), timeout=40)
    files, keys, n = [], [], 0
    try:
        box.login(user, password)
        typ, _ = box.select(f'"{folder or "INBOX"}"', readonly=True)
        if typ != "OK":
            raise RuntimeError(f"Dossier de messagerie introuvable : {folder}")
        months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        since = date.today() - timedelta(days=max(1, int(since_days)))
        typ, data = box.search(None, "SINCE", f"{since.day:02d}-{months[since.month - 1]}-{since.year}")
        ids = (data[0].split() if typ == "OK" and data and data[0] else [])[-max_msgs:]
        for num in ids:
            typ, parts = box.fetch(num, "(BODY.PEEK[])")
            if typ != "OK" or not parts or not isinstance(parts[0], tuple):
                continue
            msg = email.message_from_bytes(parts[0][1]); n += 1
            mid = str(msg.get("Message-ID") or f"{num.decode()}")
            try:
                subj = str(make_header(decode_header(msg.get("Subject", ""))))
            except Exception:
                subj = ""
            for part in msg.walk():
                fn = part.get_filename()
                if fn:
                    try:
                        fn = str(make_header(decode_header(fn)))
                    except Exception:
                        pass
                if not (fn and fn.lower().endswith(".pdf")) and part.get_content_type() != "application/pdf":
                    continue
                key = f"{mid}|{fn}"
                if key in seen:
                    continue
                payload = part.get_payload(decode=True)
                if not payload:
                    continue
                target = dest / safe_name(f"{datetime.now():%Y%m%d_%H%M%S} {subj[:40]} {fn or 'piece-jointe.pdf'}", 140)
                if target.suffix.lower() != ".pdf":
                    target = target.with_suffix(".pdf")
                i = 1
                while target.exists():
                    target = target.with_name(f"{target.stem} ({i}).pdf"); i += 1
                target.write_bytes(payload); files.append(str(target)); keys.append(key)
    finally:
        try:
            box.logout()
        except Exception:
            pass
    return files, keys, n


@_ext
def delete_documents(self, doc_ids, remove_files=True):
    """Supprime des documents de la base (et, si demande, leurs fichiers : PDF, original, version OCR, versions). Retourne (documents, fichiers_effaces)."""
    ids = [int(i) for i in doc_ids]
    self.snapshot("suppression")
    root_lib, root_orig = DIRS["lib"].resolve(), DIRS["orig"].resolve()
    removed = 0
    for i in ids:
        d = self.conn.execute("SELECT * FROM documents WHERE id=?", (i,)).fetchone()
        if not d:
            continue
        if remove_files:
            paths = [d["stored_path"], d["original_path"], d["ocr_path"]] + [v["path"] for v in self.version_all(i)]
            for p in paths:
                if not p:
                    continue
                try:
                    pp = Path(p).resolve()
                    if pp.is_file() and (root_lib in pp.parents or root_orig in pp.parents):
                        safe_unlink(pp); removed += 1
                        parent = pp.parent
                        while parent not in (root_lib, root_orig) and parent.exists() and not any(parent.iterdir()):
                            parent.rmdir(); parent = parent.parent
                except OSError:
                    log_exception(f"Suppression du fichier {p}")
        for t in ("doc_tags", "doc_fields", "doc_versions"):
            self.conn.execute(f"DELETE FROM {t} WHERE doc_id=?", (i,))
        self.conn.execute("DELETE FROM documents WHERE id=?", (i,))
        self.conn.commit()
        self.log_action("suppression", None, f"Document supprimé : {d['title']} ({'fichiers effacés' if remove_files else 'fichiers conservés'})")
        log(f"Document supprime #{i} : {d['title']} | fichiers effaces={remove_files}")
    return len(ids), removed


# ================================================================== 9.8 : SOLIDITE, LOT, PROTECTION, EXPLOITATION
# ----- instantanes de la base (avant toute operation en masse)
def db_snapshot(label="", keep=10):
    dbp = DIRS["base"] / "archiveo.db"
    if not dbp.exists():
        return None
    d = DIRS["backup"] / "_Instantanes"
    d.mkdir(parents=True, exist_ok=True)
    dest = d / f"base_{datetime.now():%Y%m%d_%H%M%S}_{safe_name(label or 'auto', 30)}.db"
    src, dst = sqlite3.connect(dbp), sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close(); src.close()
    for o in sorted(d.glob("base_*.db"))[:-keep]:
        try:
            o.unlink()
        except Exception:
            pass
    log(f"Instantane de la base : {dest.name}")
    return dest


@_ext
def snapshot(self, label=""):
    try:
        self.conn.commit()
        return db_snapshot(label)
    except Exception:
        log_exception("Instantane de la base")
        return None


# ----- chiffrement des sauvegardes (AES-256-GCM par blocs de 1 Mo, cle derivee par scrypt)
ENC_MAGIC = b"ARCHENC1"
_ENC_CHUNK = 1 << 20


def _enc_key(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 15, r=8, p=1, maxmem=96 * 1024 * 1024, dklen=32)


def encrypt_file(src, dst, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, prefix = os.urandom(16), os.urandom(8)
    aes = AESGCM(_enc_key(password, salt))
    with open(src, "rb") as f, open(dst, "wb") as o:
        o.write(ENC_MAGIC + salt + prefix)
        counter, data = 0, f.read(_ENC_CHUNK)
        while True:
            nxt = f.read(_ENC_CHUNK)
            final = not nxt
            ct = aes.encrypt(prefix + counter.to_bytes(4, "big"), data, counter.to_bytes(4, "big") + (b"\x01" if final else b"\x00"))
            o.write(len(ct).to_bytes(4, "big") + ct)
            counter += 1
            if final:
                break
            data = nxt


def decrypt_file(src, dst, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    size = os.path.getsize(src)
    with open(src, "rb") as f:
        head = f.read(len(ENC_MAGIC) + 24)
        if head[:len(ENC_MAGIC)] != ENC_MAGIC:
            raise ValueError("Ce fichier n'est pas une sauvegarde chiffrée Archiveo.")
        salt, prefix = head[len(ENC_MAGIC):len(ENC_MAGIC) + 16], head[len(ENC_MAGIC) + 16:]
        aes = AESGCM(_enc_key(password, salt))
        counter = 0
        try:
            with open(dst, "wb") as o:
                while f.tell() < size:
                    ln = int.from_bytes(f.read(4), "big")
                    ct = f.read(ln)
                    if len(ct) != ln:
                        raise ValueError("Fichier chiffré tronqué.")
                    final = f.tell() >= size
                    o.write(aes.decrypt(prefix + counter.to_bytes(4, "big"), ct, counter.to_bytes(4, "big") + (b"\x01" if final else b"\x00")))
                    counter += 1
                if counter == 0:
                    raise ValueError("Fichier chiffré vide.")
        except InvalidTag:
            Path(dst).unlink(missing_ok=True)
            raise ValueError("Mot de passe incorrect, ou sauvegarde altérée.")
        except Exception:
            Path(dst).unlink(missing_ok=True)
            raise


def decrypt_backup(path, password):
    """Dechiffre une sauvegarde .enc vers un ZIP temporaire (a supprimer ensuite). Retourne le chemin."""
    out = DIRS["tmp"] / f"restauration_{datetime.now():%Y%m%d_%H%M%S}.zip"
    decrypt_file(path, out, password)
    return out


# ----- code de verrouillage
def lock_hash(pin, salt=None):
    salt = salt or os.urandom(16)
    return salt.hex(), hashlib.scrypt(pin.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32).hex()


def lock_check(pin, salt_hex, hash_hex):
    try:
        return lock_hash(pin, bytes.fromhex(salt_hex))[1] == hash_hex
    except Exception:
        return False


# ----- rapport d'erreur et test complet
def error_report(db=None, lines=150):
    try:
        tail = "\n".join(LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except Exception:
        tail = "(journal indisponible)"
    return f"Archiveo {APP_VERSION}\n\n=== Diagnostic ===\n{diagnostic_text(run_diagnostic(db))}\n\n=== Journal (dernières lignes) ===\n{tail}"


def selftest(db=None):
    """Test de bout en bout avec un PDF d'exemple genere sur place. Retourne [(etape, etat, detail)]."""
    out = []
    def add(n, ok, d="", warn=False):
        out.append((n, "ok" if ok else ("warn" if warn else "err"), str(d)))
    if fitz is None:
        add("PyMuPDF", False, "non chargé"); return out
    tmpd = DIRS["tmp"] / f"selftest_{uuid.uuid4().hex[:8]}"
    tmpd.mkdir(parents=True, exist_ok=True)
    p = tmpd / "exemple.pdf"
    try:
        d = fitz.open(); pg = d.new_page()
        pg.insert_text((72, 100), "FACTURE n° 12345", fontsize=16)
        pg.insert_text((72, 130), "Date : 15/03/2025   Société ARCHIVEO TEST", fontsize=11)
        pg.insert_text((72, 160), "Total TTC : 123,45 EUR", fontsize=11)
        d.save(str(p)); d.close()
        add("Création d'un PDF d'exemple", p.exists() and p.stat().st_size > 0, f"{p.stat().st_size} octets")
    except Exception as e:
        add("Création d'un PDF d'exemple", False, e); shutil.rmtree(tmpd, ignore_errors=True); return out
    try:
        src = fitz.open(str(p)); rd = read_document(src); src.close()
        add("Lecture du texte", "12345" in rd["text"], f"{len(rd['text'])} caractères, OCR={'oui' if rd['ocr'] else 'non'}")
    except Exception as e:
        add("Lecture du texte", False, e)
    try:
        a = analyze_pdf(str(p), [], known_issuers=[])
        add("Analyse et classement", a.get("doc_type") == "Facture" and bool(a.get("amount")), f"type={a.get('doc_type')}, valeur={a.get('amount')}, date={a.get('date')}, règle={a.get('rule_id')}")
    except Exception as e:
        add("Analyse et classement", False, e)
    add("Moteur OCR", ocr_possible(), ocr_engine_label(), warn=True)
    try:
        s = db_snapshot("test_diagnostic", keep=10)
        if s:
            s.unlink(missing_ok=True)
        add("Instantané de la base", s is not None or not (DIRS["base"] / "archiveo.db").exists(), "")
    except Exception as e:
        add("Instantané de la base", False, e)
    try:
        enc, dec = tmpd / "t.enc", tmpd / "t.dec"
        encrypt_file(p, enc, "test"); decrypt_file(enc, dec, "test")
        add("Chiffrement des sauvegardes", dec.read_bytes() == p.read_bytes(), "AES-256-GCM")
    except Exception as e:
        add("Chiffrement des sauvegardes", False, f"{e} (installez le paquet « cryptography »)", warn=True)
    shutil.rmtree(tmpd, ignore_errors=True)
    return out


# ----- reconnaissance sur toutes les pages
def pages_signature(doc, max_pages=8):
    try:
        return json.dumps([page_hash(doc[i]) for i in range(1, min(len(doc), max_pages))])
    except Exception:
        return ""


def pages_score(doc, tpl):
    """Ressemblance des pages 2.. du document avec celles memorisees avec le style (None si non comparable)."""
    try:
        sig = json.loads(tpl.get("pages_sig") or "[]")
    except Exception:
        sig = []
    if not sig or len(doc) < 2:
        return None
    vals = []
    for i in range(1, min(len(doc), 8)):
        ph = page_hash(doc[i])
        best = max(hash_similarity(ph, h) for h in sig)
        vals.append(max(0.0, min(1.0, (best - 0.70) / 0.30)))
    return sum(vals) / len(vals) if vals else None


# ----- decoupage d'un lot de pages
def propose_splits(doc, templates=()):
    """Propose le decoupage d'une pile de pages : [{'page', 'blank', 'start', 'reason'}]. Une page blanche est un separateur ;
    une page qui ressemble a la 1re page d'un style connu ouvre un nouveau document."""
    known = []
    for t in templates:
        try:
            known += json.loads(t.get("page_hashes") or "[]")
        except Exception:
            pass
        if t.get("page_hash"):
            known.append(t["page_hash"])
    rows, prev_blank = [], True
    for i in range(len(doc)):
        sep = False
        try:
            g_ = render_gray(doc[i], 60)
            blank = is_blank(g_)
            sep = (not blank) and is_separator(g_)
            blank = blank or sep
        except Exception:
            blank = False
        sim = 0.0
        if not blank and known:
            ph = page_hash(doc[i])
            sim = max(hash_similarity(ph, h) for h in known)
        start = (not blank) and (i == 0 or prev_blank or sim >= 0.88)
        reason = "intercalaire Archiveo (séparateur)" if sep else "page blanche (séparateur)" if blank else ("début de lot" if i == 0 else ("après une page blanche" if prev_blank else (f"ressemble à une première page connue ({sim:.0%})" if sim >= 0.88 else "")))
        rows.append({"page": i, "blank": blank, "start": start, "reason": reason})
        prev_blank = blank
    return rows


def plan_groups(starts, skips):
    """starts/skips : listes de booleens par page. Retourne des groupes de numeros de pages (0-based)."""
    groups, cur = [], None
    for i, (s, k) in enumerate(zip(starts, skips)):
        if k:
            continue
        if s or cur is None:
            cur = [i]; groups.append(cur)
        else:
            cur.append(i)
    return groups


def split_pdf(path, starts, skips, out_dir):
    if fitz is None:
        raise RuntimeError("PyMuPDF indisponible")
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    src = fitz.open(str(path)); files = []
    try:
        for n, pages in enumerate(plan_groups(starts, skips), 1):
            d = fitz.open()
            for pno in pages:
                d.insert_pdf(src, from_page=pno, to_page=pno)
            dest = out_dir / f"{safe_name(Path(path).stem, 60)}_doc{n:02d}.pdf"
            d.save(str(dest), garbage=3, deflate=True); d.close(); files.append(str(dest))
    finally:
        src.close()
    return files


# ----- montants, doublons, dossier d'un sujet
@_ext
def amount_stats(self, year=None):
    agg = {}
    for r in self.conn.execute("SELECT issuer, year, amount, doc_date FROM documents WHERE status='classé'"):
        yr = r["year"] or (str(r["doc_date"] or "")[:4] if r["doc_date"] else "")
        if year and yr != year:
            continue
        key = (r["issuer"] or "(sans émetteur)", yr or "(sans année)")
        n, tot = agg.get(key, (0, 0.0))
        v = _amount_float(r["amount"])
        agg[key] = (n + 1, tot + (v or 0.0))
    return sorted(({"issuer": k[0], "year": k[1], "n": v[0], "total": round(v[1], 2)} for k, v in agg.items()), key=lambda x: (-x["total"], x["issuer"]))


@_ext
def find_duplicates(self):
    """Groupes de documents probablement identiques : meme emetteur et meme valeur et meme date, ou meme emetteur et meme numero."""
    rows = self.conn.execute("SELECT * FROM documents ORDER BY imported_at").fetchall()
    keys = {}
    for r in rows:
        iss = fold(r["issuer"] or "")
        if not iss:
            continue
        if r["amount"] and r["doc_date"]:
            keys.setdefault(("a", iss, fold(r["amount"]), r["doc_date"]), []).append(r)
        if r["number"]:
            keys.setdefault(("n", iss, fold(r["number"])), []).append(r)
    groups, seen = [], set()
    for k, g in keys.items():
        ids = frozenset(x["id"] for x in g)
        if len(g) > 1 and ids not in seen:
            seen.add(ids); groups.append(g)
    return groups


def export_subject_dossier(db, sid, dest):
    """ZIP : PDF du sujet + index.csv + echeances.csv. Retourne (nb_documents, nb_ignores)."""
    import csv
    s = db.conn.execute("SELECT * FROM subjects WHERE id=?", (sid,)).fetchone()
    rows = db.conn.execute("SELECT * FROM documents WHERE subject_id=? ORDER BY doc_date, title", (sid,)).fetchall()
    done, skipped = export_dossier(rows, dest, merge=False)
    with zipfile.ZipFile(dest, "a", zipfile.ZIP_DEFLATED) as z:
        tmp = DIRS["tmp"] / "_echeances.csv"
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";"); w.writerow(["Sujet", "Nature", "Échéance", "Date", "Fait"])
            for e in db.event_all(sid):
                w.writerow([s["name"], s["kind"], e["label"], e["due_date"], "oui" if e["done"] else "non"])
        z.write(tmp, "echeances.csv"); tmp.unlink()
    return len(done), len(skipped)


# ================================================================== 10.0 : RECHERCHE PAR PHRASE, ECHEANCES AUTOMATIQUES, PAGES, ZONES, CORPUS DE TESTS
PAGES_WEIGHT = 0.25   # part des pages suivantes dans le score de reconnaissance d'un style (nouveaux styles)


def parse_query(text, vocab=None):
    """Comprend une phrase de recherche : « factures EDF 2024 supérieures à 100 € », « fiches de paie mars 2025 »...
    Retourne {'filters': {...}, 'rest': texte restant (a chercher dans le contenu), 'notes': [explications]}."""
    vocab = vocab or {}
    toks = (text or "").split()
    if not toks:
        return {"filters": {}, "rest": "", "notes": []}
    ftoks = [fold(t) for t in toks]
    work, spans, pos = "", [], 0
    for i, t in enumerate(ftoks):
        if i:
            work += " "; pos += 1
        spans.append((pos, pos + len(t))); work += t; pos += len(t)
    used = [False] * len(toks)
    filters, notes = {}, []

    def find(pattern):
        nonlocal work
        mm = re.search(pattern, work)
        if mm:
            a, b = mm.start(), mm.end()
            for i, (s_, e_) in enumerate(spans):
                if s_ < b and e_ > a:
                    used[i] = True
            work = work[:a] + " " * (b - a) + work[b:]
        return mm

    def to_f(s):
        try:
            return float(s.replace(" ", "").replace("\u00a0", "").replace(",", "."))
        except ValueError:
            return None

    def vocab_match(items, make_pattern):
        for it in sorted(items, key=lambda s: -len(s)):
            ft = fold(it)
            if len(ft) >= 3 and find(make_pattern(ft)):
                return it
        return None

    def plural(ft):
        w = ft.split()
        return r"\b" + re.escape(w[0]) + r"(?:s|x)?" + "".join(r"\s+" + re.escape(x) for x in w[1:]) + r"\b"

    exact = lambda ft: r"\b" + re.escape(ft) + r"\b"
    # 1. etiquettes et sujets (leurs noms peuvent contenir une annee)
    tg = vocab_match(vocab.get("tags", []), exact)
    if tg:
        filters["tag"] = tg; notes.append(f"étiquette {tg}")
    subs = vocab.get("subjects", {})
    sj = vocab_match(list(subs), exact)
    if sj:
        filters["subject_id"] = subs[sj]; notes.append(f"sujet {sj}")
    # 2. valeurs
    num = r"(\d[\d \u00a0]*(?:[.,]\d{1,2})?)"
    cur = r"(?:\s*(?:euros?|eur|€))?"
    mm = find(rf"\bentre\s+{num}{cur}\s+et\s+{num}{cur}")
    if mm and to_f(mm[1]) is not None and to_f(mm[2]) is not None:
        lo, hi = sorted((to_f(mm[1]), to_f(mm[2])))
        filters["amount_min"], filters["amount_max"] = lo, hi; notes.append(f"valeur entre {lo:g} et {hi:g} €")
    else:
        mm = find(rf"\b(?:superieur(?:e|es|s)?\s+a|plus\s+de|au\s+dessus\s+de|depassant|>=?)\s*{num}{cur}")
        if mm and to_f(mm[1]) is not None:
            filters["amount_min"] = to_f(mm[1]); notes.append(f"valeur supérieure à {to_f(mm[1]):g} €")
        mm = find(rf"\b(?:inferieur(?:e|es|s)?\s+a|moins\s+de|en\s+dessous\s+de|<=?)\s*{num}{cur}")
        if mm and to_f(mm[1]) is not None:
            filters["amount_max"] = to_f(mm[1]); notes.append(f"valeur inférieure à {to_f(mm[1]):g} €")
    # 3. dates
    today = date.today()
    if find(r"\bmois\s+dernier\b"):
        y, mo = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
        filters["year"], filters["month"] = str(y), f"{mo:02d}"; notes.append(f"mois dernier ({mo:02d}/{y})")
    elif find(r"\b(?:ce\s+mois(?:\s+ci)?)\b"):
        filters["year"], filters["month"] = str(today.year), f"{today.month:02d}"; notes.append("ce mois")
    elif find(r"\b(?:annee\s+(?:derniere|passee)|l\s*an\s+dernier)\b"):
        filters["year"] = str(today.year - 1); notes.append(f"année {today.year - 1}")
    elif find(r"\bcette\s+annee\b"):
        filters["year"] = str(today.year); notes.append(f"année {today.year}")
    if "year" not in filters:
        mm = find(r"\b(19\d{2}|20\d{2})\b")
        if mm:
            filters["year"] = mm[1]; notes.append(f"année {mm[1]}")
    if "month" not in filters:
        names = {fold(n): i + 1 for i, n in enumerate(MONTHS_FR)}
        for k, v in MONTH_ALIASES.items():
            names.setdefault(fold(k), v)
        mm = find(r"\b(" + "|".join(sorted((re.escape(n) for n in names), key=len, reverse=True)) + r")\b")
        if mm and names.get(mm[1]):
            filters["month"] = f"{names[mm[1]]:02d}"; notes.append(f"mois {filters['month']}")
    # 4. type et rangement
    dt = vocab_match(vocab.get("doc_types", []), plural)
    if dt:
        filters["doc_type"] = dt; notes.append(f"type {dt}")
    ct = vocab_match(vocab.get("categories", []), plural)
    if ct:
        filters["category"] = ct; notes.append(f"rangement {ct}")
    # 5. etat
    if find(r"\ba\s+verifier\b"):
        filters["status"] = "à vérifier"; notes.append("scans à vérifier")
    elif find(r"\ben\s+attente\b"):
        filters["status"] = "en attente"; notes.append("en attente de classement")
    if find(r"\bexpir(?:e|ent|es)\s+bientot\b"):
        filters["keep"] = "Expire bientôt"; notes.append("conservation : expire bientôt")
    elif find(r"\bdelai\s+ecoule(?:s)?\b"):
        filters["keep"] = "Délai écoulé"; notes.append("conservation : délai écoulé")
    if filters:
        stop = {"documents", "document", "scans", "scan", "qui", "que", "les", "des", "de", "du", "la", "le", "mes", "mon", "ma", "toutes", "tous", "tout", "fichiers", "fichier", "pdf", "avec", "dont", "sur", "en", "a", "au", "aux", "d", "l", "et", "ou"}
        for i, t in enumerate(ftoks):
            if not used[i] and t in stop:
                used[i] = True
    rest = " ".join(t for t, u in zip(toks, used) if not u).strip()
    return {"filters": filters, "rest": rest, "notes": notes}


@_ext
def vocab(self):
    return {"doc_types": [r[0] for r in self.conn.execute("SELECT DISTINCT doc_type FROM documents WHERE doc_type<>''")],
            "categories": self.categories(), "tags": [r["name"] for r in self.tag_all()], "subjects": {r["name"]: r["id"] for r in self.subject_all()}}


# ----- echeances automatiques a partir des champs dates
EVENT_WORDS = ("echeance", "fin de", "expiration", "expire", "renouvellement", "validite", "garantie", "terme", "resiliation", "prochain")


@_ext
def auto_events(self, doc_id):
    """Cree une echeance sur le sujet du document pour chaque champ date / champ « echeance, fin de, validite... » renseigne."""
    d = self.conn.execute("SELECT title, subject_id FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not d or not d["subject_id"]:
        return 0
    n = 0
    for r in self.field_values(doc_id):
        if not r["value"]:
            continue
        nm = fold(r["name"])
        if r["ftype"] != "date" and not any(w in nm for w in EVENT_WORDS):
            continue
        iso = parse_date(r["value"])[0]
        if not iso or iso < date.today().isoformat():
            continue
        label = f"{r['name']} - {d['title']}"[:120]
        if not self.conn.execute("SELECT 1 FROM subject_events WHERE subject_id=? AND due_date=? AND label=?", (d["subject_id"], iso, label)).fetchone():
            self.event_add(d["subject_id"], label, iso, "Créée automatiquement depuis un champ du document"); n += 1
    if n:
        self.log_action("échéance", doc_id, f"{n} échéance(s) créée(s) automatiquement")
    return n


# ----- pages suivantes : renforcement
@_ext
def reinforce_pages(self, tid, pages_sig_json):
    try:
        new = json.loads(pages_sig_json or "[]")
    except Exception:
        return
    if not new:
        return
    r = self.conn.execute("SELECT pages_sig FROM templates WHERE id=?", (tid,)).fetchone()
    try:
        cur = json.loads((r["pages_sig"] if r else "") or "[]")
    except Exception:
        cur = []
    for h in new:
        if all(hash_similarity(h, x) < 0.97 for x in cur):
            cur.append(h)
    self.conn.execute("UPDATE templates SET pages_sig=? WHERE id=?", (json.dumps(cur[-24:]), tid)); self.conn.commit()


# ----- correction d'une zone
def find_value_zone(doc, text):
    """Cherche le texte exact dans le document. Retourne (page, rectangle normalise) s'il n'apparait qu'une fois, sinon None. page = -1 pour la derniere."""
    text = (text or "").strip()
    if len(text) < 3 or fitz is None:
        return None
    hits = []
    for i in range(len(doc)):
        try:
            for r in doc[i].search_for(text):
                hits.append((i, r))
        except Exception:
            continue
    if len(hits) != 1:
        return None
    i, r = hits[0]
    pr = doc[i].rect
    pad = 2.0
    n = (max(0.0, (r.x0 - pad - pr.x0) / pr.width), max(0.0, (r.y0 - pad - pr.y0) / pr.height), min(1.0, (r.x1 + pad - pr.x0) / pr.width), min(1.0, (r.y1 + pad - pr.y0) / pr.height))
    return (-1 if (len(doc) > 1 and i == len(doc) - 1) else i), n


@_ext
def update_zone(self, tid, field, page, n):
    cur = self.conn.execute("UPDATE zones SET x0=?, y0=?, x1=?, y1=?, page=? WHERE template_id=? AND field=?", (n[0], n[1], n[2], n[3], int(page), tid, field)).rowcount
    self.conn.commit()
    if cur:
        log(f"Zone corrigee : style #{tid}, champ {field}, page {page}")
    return cur


# ----- corpus de non-regression
CORPUS_FIELDS = ("doc_type", "issuer", "number", "amount", "date", "category", "rule_id", "status")


def run_corpus(folder, templates, update=False):
    """Analyse tous les PDF du dossier et compare a attendu.json (cree/mis a jour si update=True).
    Retourne (lignes de rapport, ok, ko, nouveaux)."""
    folder = Path(folder)
    exp_path = folder / "attendu.json"
    try:
        expected = json.loads(exp_path.read_text(encoding="utf-8")) if exp_path.exists() else {}
    except ValueError:
        expected = {}
    lines, ok, ko, new = [], 0, 0, 0
    for p in sorted(folder.glob("*.pdf")):
        try:
            a = analyze_pdf(str(p), templates, known_issuers=[])
        except Exception as e:
            lines.append(f"[ERREUR] {p.name} : {e}"); ko += 1; continue
        got = {k: str(a.get(k) or "") for k in CORPUS_FIELDS}
        if p.name not in expected or update:
            expected[p.name] = got; new += 1
            lines.append(f"[{'MIS A JOUR' if update else 'NOUVEAU'}] {p.name} : " + ", ".join(f"{k}={v}" for k, v in got.items() if v))
            continue
        diff = [f"{k} : attendu « {expected[p.name].get(k, '')} », obtenu « {got[k]} »" for k in CORPUS_FIELDS if str(expected[p.name].get(k, "")) != got[k]]
        if diff:
            ko += 1; lines.append(f"[KO] {p.name}\n      " + "\n      ".join(diff))
        else:
            ok += 1; lines.append(f"[OK] {p.name}")
    if new or update:
        exp_path.write_text(json.dumps(expected, ensure_ascii=False, indent=1), encoding="utf-8")
    return lines, ok, ko, new


@_ext
def undo_last_recompute(self):
    """Annule le dernier recalcul des durees (restaure regle, date, mode et note de chaque document modifie). Retourne le nombre de documents."""
    last = self.conn.execute("SELECT batch FROM retention_log ORDER BY id DESC LIMIT 1").fetchone()
    if not last:
        return 0
    rows = self.conn.execute("SELECT * FROM retention_log WHERE batch=?", (last["batch"],)).fetchall()
    for r in rows:
        self.conn.execute("UPDATE documents SET rule_id=?, keep_until=?, keep_mode=?, keep_note=? WHERE id=?", (r["rule_id"], r["keep_until"], r["keep_mode"], r["keep_note"], r["doc_id"]))
    self.conn.execute("DELETE FROM retention_log WHERE batch=?", (last["batch"],)); self.conn.commit()
    self.log_action("conservation", None, f"Dernier recalcul des durées annulé ({len(rows)} document(s) restauré(s))")
    return len(rows)


@_ext
def rule_usage(self):
    return {r[0]: r[1] for r in self.conn.execute("SELECT rule_id, COUNT(*) FROM documents WHERE rule_id<>'' GROUP BY rule_id")}


@_ext
def mark_rule_manual(self, doc_id):
    self.conn.execute("UPDATE documents SET rule_manual=1 WHERE id=?", (doc_id,)); self.conn.commit()


# ================================================================== 10.2 : ENREGISTRER UN E-MAIL SANS CONNECTER LA BOITE
EMAIL_MARKER = "Message électronique archivé par Archiveo"
_FONT_FILES = (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/Arial.ttf")


def _html_to_text(html):
    from html.parser import HTMLParser
    class P(HTMLParser):
        def __init__(s):
            super().__init__(); s.out, s.skip = [], 0
        def handle_starttag(s, tag, attrs):
            if tag in ("script", "style", "head"):
                s.skip += 1
            elif tag in ("br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4", "table"):
                s.out.append("\n")
        def handle_endtag(s, tag):
            if tag in ("script", "style", "head"):
                s.skip = max(0, s.skip - 1)
            elif tag in ("p", "div", "tr", "li", "table"):
                s.out.append("\n")
            elif tag in ("td", "th"):
                s.out.append("  ")
        def handle_data(s, d):
            if not s.skip:
                s.out.append(d)
    p = P()
    try:
        p.feed(html)
    except Exception:
        pass
    txt = re.sub(r"[ \t\u00a0]+", " ", "".join(p.out))
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", txt).strip()


def _fmt_mail_date(d):
    if not d:
        return ""
    try:
        return d.astimezone().strftime("%d/%m/%Y %H:%M") if getattr(d, "tzinfo", None) else d.strftime("%d/%m/%Y %H:%M")
    except Exception:
        return str(d)


def parse_email(path):
    """Lit un fichier .eml (ou .msg si le paquet extract-msg est installe). Retourne
    {'from','to','cc','date','subject','body','attachments':[(nom, octets, type)], 'raw': octets, 'raw_name'}."""
    p = Path(path)
    raw = p.read_bytes()
    if p.suffix.lower() == ".msg":
        try:
            import extract_msg
        except ImportError:
            raise RuntimeError("Les fichiers .msg (Outlook) demandent le paquet « extract-msg » (pip install extract-msg). Autres solutions : enregistrez le message au format .eml, ou imprimez-le en PDF.")
        mm = extract_msg.Message(str(p))
        try:
            atts = [((a.longFilename or a.shortFilename or "piece-jointe"), a.data, "") for a in mm.attachments if getattr(a, "data", None)]
            body = mm.body or _html_to_text(mm.htmlBody.decode("utf-8", "replace") if isinstance(mm.htmlBody, bytes) else (mm.htmlBody or ""))
            return {"from": mm.sender or "", "to": mm.to or "", "cc": mm.cc or "", "date": str(mm.date or ""), "subject": mm.subject or "(sans objet)", "body": body or "", "attachments": atts, "raw": raw, "raw_name": p.name}
        finally:
            try:
                mm.close()
            except Exception:
                pass
    import email, email.policy
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    body = ""
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is not None:
        try:
            body = part.get_content()
        except Exception:
            body = ""
        if part.get_content_type() == "text/html":
            body = _html_to_text(body)
    atts = []
    for a in msg.iter_attachments():
        name = a.get_filename()
        ctype = a.get_content_type()
        disp = (a.get_content_disposition() or "")
        if not name and ctype.startswith("message/"):
            name = "message-joint.eml"
        if not name or (disp == "inline" and ctype.startswith("image/") and a.get("Content-ID")):
            continue
        try:
            data = a.get_payload(decode=True) if not ctype.startswith("message/") else a.as_bytes()
        except Exception:
            data = None
        if data:
            atts.append((name, data, ctype))
    return {"from": str(msg.get("From", "")), "to": str(msg.get("To", "")), "cc": str(msg.get("Cc", "")), "date": _fmt_mail_date(msg["Date"].datetime if msg["Date"] is not None and hasattr(msg["Date"], "datetime") else None) or str(msg.get("Date", "")),
            "subject": str(msg.get("Subject", "") or "(sans objet)"), "body": (body or "").strip(), "attachments": atts, "raw": raw, "raw_name": p.name}


def _wrap(font, text, size, maxw):
    lines = []
    for para in (text or "").replace("\r", "").split("\n"):
        if not para.strip():
            lines.append(""); continue
        cur = ""
        for w in para.split(" "):
            cand = (cur + " " + w).strip() if cur else w
            if font.text_length(cand, size) <= maxw or not cur:
                cur = cand
                while font.text_length(cur, size) > maxw and len(cur) > 1:   # mot plus long que la ligne
                    k = len(cur)
                    while k > 1 and font.text_length(cur[:k], size) > maxw:
                        k -= 1
                    lines.append(cur[:k]); cur = cur[k:]
            else:
                lines.append(cur); cur = w
        lines.append(cur)
    return lines


def render_email_pdf(info, dest):
    """PDF lisible du message (en-tetes, pieces jointes, corps). Le fichier d'origine (.eml / .msg) est incorpore au PDF."""
    if fitz is None:
        raise RuntimeError("PyMuPDF indisponible")
    ff = next((f for f in _FONT_FILES if os.path.exists(f)), None)
    font = fitz.Font(fontfile=ff) if ff else fitz.Font("helv")
    fname = "F0" if ff else "helv"
    W, H, M, size, lead = 595.0, 842.0, 56.0, 10.0, 13.5
    maxw = W - 2 * M
    doc = fitz.open()
    state = {"page": None, "y": H}

    def put(text, sz=size, bold=False):
        if state["y"] > H - M:
            state["page"] = doc.new_page(width=W, height=H); state["y"] = M
        if text:
            kw = dict(fontsize=sz, fontname=fname)
            if ff:
                kw["fontfile"] = ff
            state["page"].insert_text((M, state["y"]), text, **kw)
        state["y"] += sz * 1.35 if sz != size else lead

    put(EMAIL_MARKER, 8.5)
    put("")
    for lab, val in (("De", info.get("from")), ("À", info.get("to")), ("Cc", info.get("cc")), ("Date", info.get("date")), ("Objet", info.get("subject"))):
        if val:
            for i, ln in enumerate(_wrap(font, f"{lab} : {val}", 11 if lab == "Objet" else size, maxw)):
                put(ln, 11 if lab == "Objet" else size)
    names = [a[0] for a in info.get("attachments", [])]
    if names:
        for ln in _wrap(font, "Pièces jointes : " + " ; ".join(names), size, maxw):
            put(ln)
    put("")
    put("_" * 70, 8)
    put("")
    for ln in _wrap(font, info.get("body") or "(message vide)", size, maxw):
        put(ln)
    if info.get("raw"):
        try:
            doc.embfile_add(info.get("raw_name") or "message.eml", info["raw"])
        except Exception:
            log_exception("E-mail : incorporation du fichier d'origine")
    doc.save(str(dest), garbage=3, deflate=True)
    doc.close()
    return str(dest)


def email_pdf_name(info):
    mm = re.search(r"(\d{2})/(\d{2})/(\d{4})", info.get("date") or "")
    d = f"{mm[3]}-{mm[2]}-{mm[1]}" if mm else date.today().isoformat()
    return safe_name(f"{d} E-mail - {info.get('subject') or 'sans objet'}", 110) + ".pdf"


def _unique(p):
    p, i = Path(p), 1
    base = p
    while p.exists():
        p = base.with_name(f"{base.stem} ({i}){base.suffix}"); i += 1
    return p


def email_to_files(source, out_dir, with_attachments=True):
    """source : chemin .eml/.msg ou dict deja construit (texte colle). Retourne la liste des PDF a importer (message, puis pieces jointes PDF / images)."""
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    info = source if isinstance(source, dict) else parse_email(source)
    files = [render_email_pdf(info, _unique(out_dir / email_pdf_name(info)))]
    if with_attachments:
        stem = safe_name(info.get("subject") or "message", 40)
        for name, data, ctype in info.get("attachments", []):
            low = name.lower()
            try:
                if low.endswith(".pdf") or ctype == "application/pdf":
                    dst = _unique(out_dir / safe_name(f"{stem} - {name}", 120)); dst = dst if dst.suffix.lower() == ".pdf" else dst.with_suffix(".pdf"); dst.write_bytes(data); files.append(str(dst))
                elif low.endswith((".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff")) or ctype.startswith("image/"):
                    im = Image.open(io.BytesIO(data)).convert("RGB")
                    buf = io.BytesIO(); im.save(buf, "JPEG", quality=88)
                    d = fitz.open(); pg = d.new_page(width=im.width * 72.0 / 150, height=im.height * 72.0 / 150); pg.insert_image(pg.rect, stream=buf.getvalue())
                    dst = _unique(out_dir / (safe_name(f"{stem} - {Path(name).stem}", 120) + ".pdf")); d.save(str(dst), deflate=True); d.close(); files.append(str(dst))
            except Exception:
                log_exception(f"E-mail : piece jointe {name}")
    log(f"E-mail converti : {info.get('subject')} -> {len(files)} PDF")
    return files


@_ext
def ensure_email_rule(self):
    """Regle d'import qui etiquette « E-mail » tout document issu d'un message archive."""
    if not any(r["value"] == EMAIL_MARKER for r in self.rule_all()):
        self.rule_save(None, "E-mails archivés", "text", "contient", EMAIL_MARKER, {"add_tags": ["E-mail"]})


# ================================================================== 10.7 : FICHIERS VERROUILLES PAR WINDOWS (WinError 32)
def safe_unlink(path, tries=6, delay=0.35):
    """Supprime un fichier meme si Windows le garde brievement ouvert (apercu, antivirus, indexation). Retourne True si supprime."""
    import gc
    p = Path(path)
    for _ in range(tries):
        try:
            p.unlink(missing_ok=True)
            return True
        except PermissionError:
            gc.collect(); time.sleep(delay)
        except OSError:
            break
    _remember_undeletable(p)
    return False


def _undeletable_file():
    return DIRS["config"] / "a_supprimer.txt"


def _remember_undeletable(p):
    try:
        with open(_undeletable_file(), "a", encoding="utf-8") as f:
            f.write(str(p) + "\n")
        log(f"Fichier verrouille, suppression reportee au prochain demarrage : {p}")
    except Exception:
        pass


def purge_undeletable():
    """Au demarrage : efface les fichiers dont la suppression avait ete reportee."""
    f = _undeletable_file()
    if not f.exists():
        return 0
    n, left = 0, []
    for line in f.read_text(encoding="utf-8").splitlines():
        p = Path(line.strip())
        if not line.strip():
            continue
        try:
            p.unlink(missing_ok=True); n += 1
        except OSError:
            left.append(line)
    try:
        if left:
            f.write_text("\n".join(left) + "\n", encoding="utf-8")
        else:
            f.unlink()
    except OSError:
        pass
    return n


def safe_move(src, dst, tries=8, delay=0.35):
    """Deplace un fichier en reessayant si Windows le verrouille. En dernier recours : copie, puis suppression de la source reportee.
    Retourne le chemin final (un suffixe (1), (2)... est ajoute si le nom existe deja)."""
    import gc
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and (not src.exists() or dst.resolve() != src.resolve()):
        dst = _unique(dst)
    last = None
    for _ in range(tries):
        try:
            shutil.move(str(src), str(dst))
            return dst
        except PermissionError as e:
            last = e; gc.collect(); time.sleep(delay)
    try:
        shutil.copy2(src, dst)
    except OSError:
        raise PermissionError(f"Le fichier est ouvert dans un autre programme (lecteur PDF, antivirus...). Fermez-le puis recommencez.\n{src}") from last
    safe_unlink(src, tries=2, delay=0.2)
    return dst


# ================================================================== 10.8 : CHANGER L'EMPLACEMENT DES DONNEES
DATA_SUBDIRS = ("Bibliotheque", "Originaux", "Config", "tessdata", "Mises_a_jour")
DATA_OPTIONAL = ("Sauvegardes", "Journaux")


def default_data_dir():
    return APP / "Data" if _writable(APP / "Data") else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Archiveo" / "Data"


def _norm(p):
    return os.path.normcase(os.path.abspath(str(p)))


def _inside(child, parent):
    c_, p_ = _norm(child), _norm(parent)
    return c_ == p_ or c_.startswith(p_.rstrip("\\/") + os.sep)


def rebase_path(path, old_root, new_root):
    """Remplace le prefixe old_root par new_root (insensible a la casse sous Windows). Retourne None si le chemin n'est pas sous old_root."""
    if not path or not _inside(path, old_root):
        return None
    rel = os.path.relpath(os.path.abspath(str(path)), os.path.abspath(str(old_root)))
    return str(Path(new_root) / rel)


def data_folders_size(root, include_backups=True, include_logs=False):
    names = list(DATA_SUBDIRS) + (["Sauvegardes"] if include_backups else []) + (["Journaux"] if include_logs else []) + ["Base"]
    total, files = 0, 0
    for n in names:
        for r_, _, fs in os.walk(Path(root) / n):
            for f in fs:
                try:
                    total += (Path(r_) / f).stat().st_size; files += 1
                except OSError:
                    pass
    return total, files


def check_new_data_root(new_root, include_backups=True):
    """Retourne (ok, message, avertissements)."""
    new_root = Path(new_root)
    warns = []
    if _inside(new_root, DATA) or _inside(DATA, new_root):
        return False, "Le nouveau dossier ne peut pas être dans l'ancien (ni contenir l'ancien).", warns
    if (new_root / "Base" / "archiveo.db").exists():
        return False, "Ce dossier contient déjà une base Archiveo. Utilisez « Utiliser un dossier existant » pour la reprendre.", warns
    if new_root.exists() and any(new_root.iterdir()):
        warns.append("Le dossier n'est pas vide : les données d'Archiveo y seront ajoutées dans des sous-dossiers (Base, Bibliotheque...).")
    if not _writable(new_root):
        return False, "Impossible d'écrire dans ce dossier (droits insuffisants ou disque indisponible).", warns
    size, _ = data_folders_size(DATA, include_backups)
    try:
        free = shutil.disk_usage(new_root).free
        if free < size * 1.1 + 200 * 1024 * 1024:
            return False, f"Espace insuffisant : {size / 1e9:.2f} Go à copier, {free / 1e9:.2f} Go libres.", warns
    except OSError:
        pass
    s = str(new_root)
    if s.startswith("\\\\"):
        warns.append("Dossier réseau : SQLite (la base d'Archiveo) peut se corrompre sur un lecteur réseau. Préférez un disque local ou externe.")
    if "onedrive" in s.lower() or "dropbox" in s.lower() or "google drive" in s.lower():
        warns.append("Dossier synchronisé (OneDrive, Dropbox...) : la synchronisation peut verrouiller ou corrompre la base. Préférez un dossier non synchronisé.")
    return True, "", warns


def relocate_data(new_root, move=False, include_backups=True, progress=None):
    """Copie les donnees vers new_root, recale les chemins de la base, verifie, puis enregistre le nouvel emplacement (effectif au prochain demarrage).
    move=True : l'ancien dossier est supprime au demarrage suivant, apres verification. Retourne un dictionnaire de resultats."""
    new_root, old_root = Path(new_root), Path(DATA)
    ok, msg, _ = check_new_data_root(new_root, include_backups)
    if not ok:
        raise RuntimeError(msg)
    say = progress or (lambda pct, txt: None)
    names = list(DATA_SUBDIRS) + (["Sauvegardes"] if include_backups else [])
    todo = []
    for n in names:
        for r_, _, fs in os.walk(old_root / n):
            for f in fs:
                todo.append(Path(r_) / f)
    total = max(1, len(todo))
    copied = 0
    for i, src in enumerate(todo, 1):
        dst = new_root / src.relative_to(old_root)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst); copied += 1
        if i % 5 == 0 or i == total:
            say(int(i * 85 / total), f"Copie des fichiers ({i}/{total})")
    for n in names:
        (new_root / n).mkdir(parents=True, exist_ok=True)
    say(86, "Copie de la base de données")
    new_db = new_root / "Base" / "archiveo.db"
    new_db.parent.mkdir(parents=True, exist_ok=True)
    src_c, dst_c = sqlite3.connect(old_root / "Base" / "archiveo.db"), sqlite3.connect(new_db)
    try:
        src_c.backup(dst_c)
    finally:
        dst_c.close(); src_c.close()
    say(90, "Mise à jour des chemins")
    conn = sqlite3.connect(new_db); conn.row_factory = sqlite3.Row
    try:
        changed = 0
        for table, cols in (("documents", ("stored_path", "original_path", "ocr_path")), ("doc_versions", ("path",))):
            try:
                rows = conn.execute(f"SELECT rowid AS rid, {', '.join(cols)} FROM {table}").fetchall()
            except sqlite3.Error:
                continue
            for r in rows:
                for col in cols:
                    np_ = rebase_path(r[col], old_root, new_root)
                    if np_:
                        conn.execute(f"UPDATE {table} SET {col}=? WHERE rowid=?", (np_, r["rid"])); changed += 1
        conn.commit()
        say(94, "Vérification")
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        missing = 0
        for r in conn.execute("SELECT stored_path FROM documents WHERE stored_path<>''").fetchall():
            if not Path(r[0]).exists():
                missing += 1
        n_docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        conn.close()
    if integrity != "ok":
        raise RuntimeError(f"La copie de la base est invalide ({integrity}). Rien n'a été modifié.")
    if missing:
        raise RuntimeError(f"{missing} fichier(s) de documents manquent dans la copie. Rien n'a été modifié ; l'ancien dossier est intact.")
    say(98, "Enregistrement du nouvel emplacement")
    write_pointer(new_root, delete_old=old_root if move else None)
    log(f"Donnees copiees : {old_root} -> {new_root} ({copied} fichiers, {n_docs} documents, {changed} chemins recales, deplacement={move})")
    say(100, "Terminé")
    return {"files": copied, "documents": n_docs, "paths": changed, "old": str(old_root), "new": str(new_root), "move": move}


def write_pointer(new_root=None, delete_old=None):
    """new_root=None : retour a l'emplacement par defaut."""
    POINTER_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {"data": str(new_root) if new_root else ""}
    if delete_old:
        data["delete_old"] = str(delete_old); data["verified_new"] = str(new_root)
    POINTER_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def use_existing_data(root):
    """Reprend un dossier de donnees existant (apres reinstallation, ou dossier copie a la main)."""
    root = Path(root)
    if not (root / "Base" / "archiveo.db").exists():
        raise RuntimeError("Aucune base Archiveo (Base\\archiveo.db) dans ce dossier.")
    conn = sqlite3.connect(root / "Base" / "archiveo.db")
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("La base de ce dossier est endommagée.")
    finally:
        conn.close()
    write_pointer(root)


def finish_pending_cleanup():
    """Au demarrage : si un deplacement (et non une copie) a ete demande, supprime l'ancien dossier une fois le nouveau valide."""
    p = _read_pointer()
    old, new = p.get("delete_old"), p.get("verified_new")
    if not old or not new:
        return ""
    try:
        if _norm(new) != _norm(DATA) or not (DATA / "Base" / "archiveo.db").exists() or _inside(DATA, old) or _inside(old, DATA):
            return ""
        old = Path(old); removed = 0
        for n in ("Base",) + DATA_SUBDIRS + DATA_OPTIONAL:
            d = old / n
            if d.exists():
                shutil.rmtree(d, ignore_errors=True); removed += 1
        try:
            old.rmdir()
        except OSError:
            pass
        write_pointer(DATA)
        log(f"Ancien dossier de donnees supprime : {old}")
        return str(old)
    except Exception:
        log_exception("Nettoyage de l'ancien dossier")
        return ""


@_ext
def relink_paths(self):
    """Reperare les documents dont le fichier est introuvable alors qu'il existe sous le dossier de donnees actuel (dossier deplace a la main, base restauree...)."""
    rows = self.conn.execute("SELECT id, stored_path, original_path FROM documents").fetchall()
    sample = [r for r in rows[:25] if r["stored_path"] and not Path(r["stored_path"]).exists()]
    if not sample:
        return 0
    fixed = 0
    def fix(p, marker):
        if not p or Path(p).exists():
            return None
        low = p.replace("/", "\\")
        key = "\\" + marker + "\\"
        i = low.lower().rfind(key.lower())
        if i < 0:
            return None
        cand = DIRS["lib" if marker == "Bibliotheque" else "orig"] / low[i + len(key):].replace("\\", os.sep)
        return str(cand) if cand.exists() else None
    for r in rows:
        a, b = fix(r["stored_path"], "Bibliotheque"), fix(r["original_path"], "Originaux")
        if a or b:
            self.conn.execute("UPDATE documents SET stored_path=COALESCE(?, stored_path), original_path=COALESCE(?, original_path) WHERE id=?", (a, b, r["id"])); fixed += 1
    self.conn.commit()
    if fixed:
        log(f"Chemins recales : {fixed} document(s)")
    return fixed


@_ext
def text_profiles(self):
    """Pour chaque style : les mots qui reviennent dans la plupart de ses documents deja classes (libelles fixes), ponderes par leur rarete
    d'un style a l'autre. Recalcule seulement quand des documents ou des styles changent."""
    import math
    from collections import Counter
    key = tuple(self.conn.execute("SELECT COUNT(*), COALESCE(MAX(id),0) FROM documents WHERE template_id IS NOT NULL AND text<>''").fetchone()) + (self.conn.execute("SELECT COUNT(*) FROM templates").fetchone()[0],)
    cached = getattr(self, "_tp_cache", None)
    if cached and cached[0] == key:
        return cached[1]
    per = {}
    for r in self.conn.execute("SELECT template_id, text FROM documents WHERE template_id IS NOT NULL AND text<>'' ORDER BY id DESC"):
        lst = per.setdefault(r["template_id"], [])
        if len(lst) < 25:
            lst.append(text_tokens((r["text"] or "")[:3000]))
    sets = {}
    for tid, lst in per.items():
        n = len(lst)
        need = 1 if n == 1 else max(2, int(0.6 * n + 0.999))
        cnt = Counter()
        for s in lst:
            cnt.update(s)
        toks = {t for t, k in cnt.items() if k >= need}
        if len(toks) >= 6:
            sets[tid] = (toks, n)
    T = len(sets)
    df = Counter(t for toks, _ in sets.values() for t in toks)
    out = {}
    for tid, (toks, n) in sets.items():
        w = {t: math.log((T + 1) / df[t]) + 0.3 for t in toks}
        top = dict(sorted(w.items(), key=lambda kv: -kv[1])[:80])
        out[tid] = {"w": top, "n": n, "rel": 0.5 if n == 1 else (0.8 if n == 2 else 1.0)}
    self._tp_cache = (key, out)
    return out


# ================================================================== 10.10 : EXTRACTION DES DATES, EMETTEURS, NUMEROS, MONTANTS, TYPES
def _fold_keep(s):
    """Minuscules sans accents, MEME LONGUEUR que le texte d'origine (positions et sauts de ligne conserves)."""
    out = []
    for ch in s or "":
        b = "".join(x for x in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(x)).lower()
        out.append("'" if ch in "’‘`´" else (b if len(b) == 1 else ch.lower() if len(ch.lower()) == 1 else " "))
    return "".join(out)


_ABBR = {"janv": 1, "jan": 1, "fevr": 2, "fev": 2, "mars": 3, "avr": 4, "juil": 7, "sept": 9, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_MONTH_FOLD = {fold(n): i + 1 for i, n in enumerate(MONTHS_FR)}


def _month_variants(t):
    """Lectures possibles d'un nom de mois abime par l'OCR d'un vieux scan : rn -> m, 0 -> o / u, 1 -> l / i, 3 -> e, 5 -> s, 8 -> b..."""
    v = {t, t.replace("rn", "m"), t.replace("vv", "w"), t.replace("ii", "u"), t.replace("|", "l")}
    if re.search(r"[0-9|]", t):
        for tr in ("01358|", "oiesbl"), ("01358|", "uleslb"), ("01358|", "oleslb"), ("01358|", "uiesbi"):
            u = t.translate(str.maketrans(*tr))
            v |= {u, u.replace("rn", "m")}
    return v


def _month_from_token(tok):
    t0 = fold(tok).strip(".")
    vs = _month_variants(t0)
    for t in vs:
        if t in _MONTH_FOLD:
            return _MONTH_FOLD[t]
        if t in _ABBR:
            return _ABBR[t]
    for t in vs:
        if len(t) >= 5:
            mm = difflib.get_close_matches(t, list(_MONTH_FOLD), n=1, cutoff=0.8)
            if mm:
                return _MONTH_FOLD[mm[0]]
    return None


def plausible_year(y, today=None):
    try:
        y = int(y)
    except (TypeError, ValueError):
        return False
    return 1950 <= y <= (today or date.today()).year + 2


_DATE_PRINT = re.compile(r"imprime|impression|telecharge|genere|consulte|extrait le|extraction|exporte|mis a jour|copie conforme|envoye le|recu le|importe|scanne|numerise")
_DATE_NEG = re.compile(r"(?:rattachement|affiliation|adhesion|inscription|souscription|ouverture|mise en service|entree|arrivee|anciennete|echeance|avant le|limite|payable|a regler|reglement|prelevement|valable|validite|expire|expiration|jusqu|naissance|\bne le\b|\bnee le\b|dernier jour|renouvellement|prochain|au plus tard|a compter|date d.effet|debut|sous reserve)")
_DATE_POS = (
    (re.compile(r"date (?:de |d.|du )?(?:la )?(?:facture|facturation|emission|edition|document|releve|etablissement|operation|vente|achat|commande|bulletin)"), 4.5),
    (re.compile(r"(?:emis|etabli|fait|delivre|arrete)e?s? *(?:le|au|a)? *$"), 3.5),
    (re.compile(r"edite?e?s? *(?:le|au|a)? *$"), 2.0),
    (re.compile(r"(?:facture|releve|bulletin|avis|quittance|devis|attestation|situation|extrait|solde) *(?:de |du |au |en date du |daté du )?$"), 3.0),
    (re.compile(r"[a-z]{3,}, *le *$"), 3.0),
    (re.compile(r"\bdate *: *$|\bdate *$"), 2.5),
    (re.compile(r"(?:^| )(?:le|du) *$"), 1.2),
)


def find_dates(text, today=None, period_end_bonus=0.0, hints=None, anti=None):
    """Toutes les dates d'un texte, notees selon leur contexte (libelles « date de facture », « emis le »... positifs ; echeance, naissance, validite,
    impression, telechargement... negatifs), leur position, leur vraisemblance et les libelles appris (hints) ou refuses (anti) pour le style / l'emetteur.
    Retourne la liste triee [{'iso','year','month','score','kind','label','ctx','hint','anti','stamp'}]."""
    today = today or date.today()
    t = normalize_ocr_numbers(text or "")
    low = _fold_keep(t)
    n = max(1, len(low))
    found = []
    taken = []

    def free(a, b):
        return all(b <= x or a >= y for x, y in taken)

    def add(a, b, y, mo, d, kind):
        if not free(a, b):
            return
        taken.append((a, b)); found.append((a, b, y, mo, d, kind))

    for mm in re.finditer(r"(?<![\d/.\-])(\d{1,2}) ?[/.\-] ?(\d{1,2}) ?[/.\-] ?(\d{4}|\d{2})(?!\d|[/\-]\d)", low):
        d_, mo_, y_ = int(mm[1]), int(mm[2]), int(mm[3])
        y_ = y_ if len(mm[3]) == 4 else _yy(y_)
        if 1 <= mo_ <= 12 and 1 <= d_ <= 31:
            add(mm.start(), mm.end(), y_, mo_, d_, "num")
    for mm in re.finditer(r"(?<![\d/.\-])(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", low):
        if 1 <= int(mm[2]) <= 12 and 1 <= int(mm[3]) <= 31:
            add(mm.start(), mm.end(), int(mm[1]), int(mm[2]), int(mm[3]), "iso")
    for mm in re.finditer(r"(?<!\d)(\d{1,2})(?:er|e)? +([a-z]{3,10})\.?,? +(\d{4}|\d{2})(?!\d)", low):
        mo_ = _month_from_token(mm[2])
        d_ = int(mm[1])
        if mo_ and 1 <= d_ <= 31:
            y_ = int(mm[3]) if len(mm[3]) == 4 else _yy(int(mm[3]))
            add(mm.start(), mm.end(), y_, mo_, d_, "text")
    for mm in re.finditer(r"(?<![a-z0-9])([a-z]{4,10})\.? +(\d{4})(?!\d)", low):
        mo_ = _month_from_token(mm[1])
        if mo_ and (mm[1] in _MONTH_FOLD or len(mm[1]) >= 5):
            add(mm.start(), mm.end(), int(mm[2]), mo_, 0, "month")
    # ----- vieux scans : chiffres confondus avec des lettres, chiffres separes par des espaces, « / » lu comme « l », virgules, mois abimes
    cf = str.maketrans("oilsbzgq|", "011562991")
    dg = "[0-9oilsbzg|]"
    for mm in re.finditer(rf"(?<![\w/.\-,])({dg} ?{dg}?) ?([/.\-,]) ?({dg} ?{dg}?) ?\2 ?({dg}(?: ?{dg}){{1,3}}|'{dg}{dg})(?![\w])", low):
        if sum(ch.isdigit() for ch in mm[0]) < 3:
            continue
        try:
            d_, mo_ = int(mm[1].replace(" ", "").translate(cf)), int(mm[3].replace(" ", "").translate(cf))
            ys = mm[4].replace(" ", "").replace("'", "").translate(cf)
            y_ = int(ys) if len(ys) == 4 else _yy(int(ys)) if len(ys) == 2 else 0
        except ValueError:
            continue
        if 1 <= mo_ <= 12 and 1 <= d_ <= 31 and y_:
            add(mm.start(), mm.end(), y_, mo_, d_, "fuzzy")
    for mm in re.finditer(r"(?<!\d)(\d{2})[li|](\d{2})[li|](\d{4})(?!\d)", low):          # « 12l03l1998 » : barres obliques lues comme des l
        d_, mo_, y_ = int(mm[1]), int(mm[2]), int(mm[3])
        if 1 <= mo_ <= 12 and 1 <= d_ <= 31:
            add(mm.start(), mm.end(), y_, mo_, d_, "fuzzy")
    for mm in re.finditer(r"(?<![\d/.\-,])(\d{2}) (\d{2}) (\d{4})(?![\d/.\-,])", low):          # « 12 03 1998 » : separateurs perdus
        d_, mo_, y_ = int(mm[1]), int(mm[2]), int(mm[3])
        if 1 <= mo_ <= 12 and 1 <= d_ <= 31 and 1950 <= y_ <= today.year + 1:
            add(mm.start(), mm.end(), y_, mo_, d_, "loose")
    for mm in re.finditer(r"(?<![\w])([0-9oilsbzg]{1,2}) ?(?:er|e)? +([a-z0-9|]{3,10})\.?,? +([0-9oilsbzg']{2,4})(?![\w])", low):
        if not any(ch.isdigit() for ch in mm[1]) and not any(ch.isdigit() for ch in mm[3]):
            continue          # sans aucun vrai chiffre : deja traite plus haut, ou texte courant
        mo_ = _month_from_token(mm[2])
        try:
            d_ = int(mm[1].translate(cf)); ys = mm[3].replace("'", "").translate(cf)
            y_ = int(ys) if len(ys) == 4 else (_yy(int(ys)) if len(ys) == 2 else 0)
        except ValueError:
            continue
        if mo_ and 1 <= d_ <= 31 and y_ and sum(ch.isdigit() for ch in mm[3]) >= 2:
            add(mm.start(), mm.end(), y_, mo_, d_, "fuzzy")
    out = {}
    for a, b, y_, mo_, d_, kind in found:
        if not plausible_year(y_, today):
            continue
        try:
            iso = date(y_, mo_, d_).isoformat() if d_ else ""
        except ValueError:
            continue
        ls = low.rfind("\n", 0, a) + 1
        before = low[max(ls, a - 60):a]
        if not before.strip() and ls > 0:   # libelle sur la ligne du dessus (tableaux)
            prev = low[low.rfind("\n", 0, max(0, ls - 1)) + 1:ls - 1]
            before = prev[-60:] + " "
        nl_end = low.find("\n", b)
        line = low[ls:nl_end if nl_end >= 0 else n]
        score = 1.5 * (1 - a / n)
        label = ""
        lm = re.search(r"([a-z][a-z' ]{3,40}?)[ :;\-–.,]*$", before.replace("\n", " "))
        if lm:
            words = lm[1].split()[-4:]
            if len("".join(words)) >= 5 and not set(words) <= {"le", "du", "au", "la", "de", "a", "en", "et", "l", "d"}:
                label = " ".join(words)
        hinted = antied = False
        if hints or anti:
            ctxl = before + " " + line[:max(0, a - ls)]
            hinted = bool(hints) and any(h and h in ctxl for h in hints)
            if hinted:
                score += 12.0          # libelle appris pour ce style / cet emetteur
            elif anti and any(h and h in ctxl for h in anti):
                score -= 8.0; antied = True          # libelle refuse par l'utilisateur pour ce style / cet emetteur
        for rx, w in _DATE_POS:
            if rx.search(before):
                score += w; break
        if not hinted and (_DATE_NEG.search(before) or _DATE_NEG.search(line[:max(0, a - ls)])):
            score -= 6.0
        if _DATE_PRINT.search(before) or _DATE_PRINT.search(line[:max(0, a - ls)]):
            score -= 6.0          # date d'impression, de telechargement, de numerisation... : jamais la date du document
        if period_end_bonus and re.search(r"edit", before):
            score -= 4.0          # releves et bulletins : « date d'edition » = date de generation
        after = low[b:b + 14]
        if re.match(r" *(?:au|a|-|–) *\d", after) and kind in ("num", "text", "iso"):
            score -= 1.0          # debut de periode
        if re.search(r"(?:\bau|\ba) *$", before) and re.search(r"\bdu\b[^\n]{0,24}$", before):
            score += 2.5 + period_end_bonus          # fin de periode : date du document des releves et bulletins
        if kind == "month":
            score -= 2.0
        elif kind == "fuzzy":
            score -= 0.4          # lecture tolerante (vieux scan) : un peu moins sure qu'une date lue telle quelle
        elif kind == "loose":
            score -= 2.0          # separateurs perdus : seulement si un libelle de date la precede
        if iso and iso > (today + timedelta(days=400)).isoformat():
            score -= 6.0
        if y_ < 1960:
            score -= 5.0
        elif y_ < today.year - 40:
            score -= 2.0          # tres ancien : possible (vieux scan) mais moins probable qu'une date recente
        # en-tete / pied d'une page imprimee depuis un navigateur : « 20/12/2026, 10:09 » au tout debut, ou en pied avec adresse du site / pagination
        lno, ltot = low.count("\n", 0, a), low.count("\n") + 1
        tail = low[nl_end + 1:nl_end + 80] if nl_end >= 0 else ""
        stamp = bool(re.match(r"[ ,;\-–]*(?:a |à |at )?\d{1,2} ?[:h] ?\d{2}", low[b:b + 12]) and len(line.strip()) <= 40
                     and (lno == 0 or (lno >= ltot - 3 and re.search(r"https?://|www\.|\b\d+ ?/ ?\d+\b", low[ls:ls + 120] + tail))) and score < 3.0)
        key = iso or f"{y_:04d}-{mo_:02d}"
        ctx_raw = t[max(ls, a - 40):a]
        ctx_show = re.sub(r"\s+", " ", ctx_raw).strip(" :-")[-34:] if ctx_raw.strip() else re.sub(r"\s+", " ", before).strip(" :-")[-34:]
        o = out.setdefault(key, {"iso": iso, "year": f"{y_:04d}", "month": f"{mo_:02d}", "score": score, "kind": kind, "n": 0, "stamp": False, "label": label, "ctx": ctx_show, "hint": False, "anti": False})
        if score > o["score"] and o["n"]:
            o["label"], o["ctx"] = label, ctx_show
        o["n"] += 1; o["score"] = max(o["score"], score) + 0.6 * min(o["n"] - 1, 3) / max(1, o["n"])
        o["stamp"] = o["stamp"] or stamp; o["hint"] = o["hint"] or hinted; o["anti"] = o["anti"] or antied
    if len([v for v in out.values() if v["iso"]]) >= 2:
        # une date de la veille ou du jour de l'analyse parmi d'autres dates : tres probablement la date d'impression / d'import, pas celle du document
        for v in out.values():
            if v["iso"] and abs((date.fromisoformat(v["iso"]) - today).days) <= 2 and v["score"] < 6.0:
                v["score"] -= 3.0; v["recent"] = True
            if v.get("stamp"):
                v["score"] -= 6.0          # en-tete / pied de page de navigateur (date + heure + adresse)
    return sorted(out.values(), key=lambda x: (-x["score"], x["iso"]))


def best_date(text, today=None, doc_type="", hints=None, anti=None):
    """(iso, annee, mois) de la meilleure date du texte, ou ('', '', '')."""
    d = [x for x in find_dates(text, today, period_end_bonus=5.0 if doc_type in ("Relevé bancaire", "Fiche de paie") else 0.0, hints=hints, anti=anti) if x["score"] > -2.5 or len(text or "") < 60]
    full = [x for x in d if x["iso"]]
    pick = (full or d or [None])[0]
    if not pick:
        return "", "", ""
    if full and d[0] is not pick and d[0]["score"] > pick["score"] + 3:
        pick = d[0]
    return pick["iso"], pick["year"], pick["month"]


# ----- numeros
_NUM_TOKEN = r"([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,29})"
_NUM_PATTERNS = (
    (re.compile(r"(?:facture|avoir|devis|bulletin|releve|quittance|avis|commande)(?: de)? *(?:n *[°o]|num *ero|numero|ref|reference|no)\.? *[:#]? *" + _NUM_TOKEN), 10.0),
    (re.compile(r"(?:n *[°o]|num *ero|numero) *(?:de |d )?(?:la |du )?(?:facture|avoir|devis|bulletin|releve|quittance|avis|commande) *[:#]? *" + _NUM_TOKEN), 10.0),
    (re.compile(r"(?:n *[°o]|numero) *(?:de |d )?(?:contrat|police|dossier|sinistre|adherent|abonnement|compte|ligne) *[:#]? *" + _NUM_TOKEN), 8.0),
    (re.compile(r"(?:contrat|police|dossier|sinistre|abonnement)(?: n *[°o]| numero)? *[:#] *" + _NUM_TOKEN), 7.0),
    (re.compile(r"(?:reference|ref)\.? *(?:n *[°o])? *[:#] *" + _NUM_TOKEN), 7.0),
    (re.compile(r"(?:n *[°o]|numero) *(?:de |d )?(?:client|cotisant|allocataire|securite sociale|fiscal) *[:#]? *" + _NUM_TOKEN), 3.0),
    (re.compile(r"(?<![a-z])n *[°o] *[:#]? *" + _NUM_TOKEN), 5.0),
)
_NUM_LABEL_ONLY = re.compile(r"^(?:n *[°o]|numero|reference|ref\.?)(?: de (?:la )?(?:facture|contrat|dossier|commande|police))? *[:#]?$|^(?:facture|contrat|dossier|police) *(?:n *[°o])? *[:#]?$")


def _clean_number(tok):
    tok = (tok or "").strip(" .:;,-_/")
    if len(tok) < 3 or len(tok) > 30 or not re.search(r"\d", tok):
        return ""
    fixmap = str.maketrans("OoIl|", "00111")
    segs = re.split(r"([\-_/.])", tok)
    for k, sg in enumerate(segs):
        if len(sg) > 1 and re.search(r"\d", sg) and sum(ch.isdigit() or ch in "OoIl|" for ch in sg) >= 0.7 * len(sg):
            segs[k] = sg.translate(fixmap)
        elif len(sg) > 1 and not re.search(r"[A-Za-z]{2,}", sg.translate(str.maketrans("", "", "0123456789"))) and re.fullmatch(r"[0-9OoIl|]+", sg):
            pass
    tok = "".join(segs)
    if sum(ch.isdigit() for ch in tok) >= 0.7 * len(tok):
        tok = tok.translate(fixmap)
    only = re.sub(r"\D", "", tok)
    if re.fullmatch(r"(?:\+?33|0)\d{9}", only) and len(tok) <= 14:      # telephone
        return ""
    if len(only) == 14 and len(tok) <= 18:                              # SIRET
        return ""
    if re.match(r"(?i)^[A-Z]{2}\d{2}", tok) and len(tok) >= 20:         # IBAN
        return ""
    if parse_date(tok)[0] and re.fullmatch(r"[\d/.\-]+", tok):          # une date
        return ""
    return tok


def _num_label(low, start):
    """Libelle d'un numero : les (au plus 3) mots qui le precedent sur sa ligne."""
    ls = low.rfind("\n", 0, start) + 1
    words = re.findall(r"[a-z']+", low[ls:start])[-3:]
    return " ".join(words)[-30:]


def find_numbers_ex(text, hints=None, anti=None):
    """Numeros de document candidats [{'value','score','label','hint','anti'}] : libelles appris d'abord (« n° de police », « identifiant »...), puis les motifs usuels."""
    t = text or ""
    low = _fold_keep(t)
    cands = {}
    pats = [(re.compile(re.escape(h) + r"(?: *(?:n *[°o]|numero))?\.? *[:#]? *" + _NUM_TOKEN), 12.0, True) for h in (hints or []) if h] + [(rx, w, False) for rx, w in _NUM_PATTERNS]
    for rx, w, hinted in pats:
        for mm in rx.finditer(low):
            start = mm.start(1)
            v = _clean_number(t[start:mm.end(1)])
            if not v:
                continue
            sc = w + 1.0 * (1 - mm.start() / max(1, len(low)))
            label = _num_label(low, start)
            antied = bool(anti and any(h and h in low[max(0, mm.start() - 5):start] for h in anti)) and not hinted
            if antied:
                sc -= 8.0
            if v not in cands or cands[v]["score"] < sc:
                cands[v] = {"value": v, "score": sc, "label": label, "hint": hinted, "anti": antied}
    lines = [l.strip() for l in t.splitlines()]
    for i, l in enumerate(lines[:-1]):
        if l and len(l) < 40 and _NUM_LABEL_ONLY.match(fold(l)):
            nxt = next((x for x in lines[i + 1:i + 3] if x), "")
            v = _clean_number(nxt.split()[0] if nxt.split() else "")
            if v and v not in cands:
                cands[v] = {"value": v, "score": 6.0, "label": fold(l)[:30], "hint": False, "anti": False}
    return sorted(cands.values(), key=lambda x: -x["score"])


def find_numbers(text):
    """Numeros de document candidats [(valeur, score)], du plus probable au moins probable."""
    return [(x["value"], x["score"]) for x in find_numbers_ex(text)]


# ----- montants
_AMT = r"(-?\d{1,3}(?:[ \u00a0.]\d{3})+[,.]\d{2}|-?\d+[,.]\d{2})"
import types
_AMT_KEYS = (
    (re.compile(r"net a payer"), 10.0), (re.compile(r"net a percevoir|net a verser|salaire net a payer"), 9.5), (re.compile(r"total ttc|montant ttc|total t\.t\.c|montant total ttc"), 10.0), (re.compile(r"total a payer|montant a payer|a regler|somme a payer|reste a payer"), 9.0),
    (re.compile(r"nouveau solde|solde de cloture|solde au|solde fin|solde crediteur|solde debiteur|solde du compte"), 8.5), (re.compile(r"net paye"), 8.0),
    (re.compile(r"total general|total facture|total de la facture|montant de la facture|montant facture|montant total"), 7.5), (re.compile(r"\bttc\b"), 6.0), (re.compile(r"\btotal\b"), 5.5),
    (re.compile(r"\bmontant\b"), 4.5), (re.compile(r"\bsolde\b"), 4.5),
)
_AMT_NEG = re.compile(r"\bht\b|hors taxe|\btva\b|ancien solde|solde precedent|solde anterieur|remise|frais|acompte|deja paye|dont")


def _fmt_amount(s):
    s = s.replace("\u00a0", " ").strip()
    neg = s.startswith("-"); s = s.lstrip("-")
    m_ = re.fullmatch(r"(\d{1,3}(?:[ .]\d{3})*|\d+)[,.](\d{2})", s)
    if not m_:
        return ""
    ent = re.sub(r"[ .]", "", m_[1])
    ent = f"{int(ent):,}".replace(",", " ")
    return ("-" if neg else "") + ent + "," + m_[2]


_AMT_FUZZY = (("net a payer", 10.0), ("total ttc", 10.0), ("montant ttc", 10.0), ("total a payer", 9.0), ("montant a payer", 9.0), ("a regler", 9.0), ("reste a payer", 9.0),
              ("nouveau solde", 8.5), ("net paye", 8.0), ("montant total", 7.5), ("total general", 7.5), ("montant facture", 7.5))


def _prep_amt(s):
    """Remet en forme un morceau de ligne pour lire un montant abime par un vieux scan : « 55 , 00 », « 1'234,50 », « 1,234.56 », « 1 2 3 4,56 »."""
    s = re.sub(r"(\d) ?([,.]) ?(\d{2})(?!\d)", lambda m_: m_[1] + m_[2] + m_[3] if m_[0].count(" ") else m_[0], s)
    s = re.sub(r"(?<=\d)['’](?=\d{3}\b)", " ", s)
    s = re.sub(r"(?<![\d,.])(\d{1,3}(?:,\d{3})+)\.(\d{2})(?!\d)", lambda m_: m_[1].replace(",", " ") + "," + m_[2], s)
    s = re.sub(r"(?<![\d,.])(\d(?: \d){1,6})(?=[,.]\d{2}(?!\d))", lambda m_: m_[1].replace(" ", ""), s)
    return s


def _amount_in(seg, loose=True):
    """Premier montant d'un morceau de ligne : (valeur formatee, penalite) ou None. Accepte, avec penalite, un montant sans virgule (« 1234 56 ») ou a un seul chiffre apres la virgule."""
    seg = _prep_amt(seg)
    am = re.search(_AMT, seg)
    if am:
        v = _fmt_amount(am.group(am.lastindex or 0))
        if v:
            return v, 0.0
    if loose:
        lm = re.match(r"[\s:=.\u2026_-]*(\d{1,3}(?: \d{3})*|\d{1,6}) (\d{2})(?!\d)(?=\s*(?:€|eur|euros?|f\b|ff\b|c\b)|\s*$)", seg, flags=re.I)
        if lm:
            v = _fmt_amount(lm[1] + "," + lm[2])
            if v:
                return v, 2.0
        lm = re.match(r"[\s:=.\u2026_-]*(\d{1,6})[,.](\d)(?!\d)", seg)
        if lm:
            v = _fmt_amount(lm[1] + "," + lm[2] + "0")
            if v:
                return v, 1.5
    return None


def _amt_label(lf, end):
    """Libelle d'un montant : les (au plus 4) mots qui le precedent sur sa ligne."""
    p = re.search(r"\d", lf[end:])
    words = re.findall(r"[a-z']+", lf[:end + p.start()] if p else lf)[-4:]
    lab = " ".join(words)
    return lab[-34:].strip()


# ----- montants en colonnes (bulletins de paie, factures) : « Brut | Net imposable | Net a payer » puis une ligne de valeurs, ou une liste d'intitules puis une liste de valeurs
_HDR_WORD = re.compile(r"brut|net|cotis|charge|retenue|heure|taux|base|cumul|impot|verse|salaire|conge|prime|total|montant|solde|deduction|allegement|ttc|\bht\b|tva|remise|frais|acompte|quantite|prix|designation|debit|credit|percevoir|imposable")
_HDR_TOKEN = re.compile(r"salaire brut|total brut|brut|net imposable|net a payer avant impot(?: sur le revenu)?|net a payer|net a percevoir|net a verser|net paye|total ttc|montant ttc|total ht|montant ht|\btva\b|cotisations?(?: salariales| patronales)?|charges?(?: salariales| patronales)?|retenues?|heures?|taux|\bbase\b|cumuls?|quantite|prix unitaire|total general|total a payer|nouveau solde|ancien solde|\bttc\b|\bht\b")
_UNIT_LINE = re.compile(r"^\W*\(?\s*(?:en\s+)?(?:euros?|eur|€)\s*\)?\W*$", re.I)


def _line_amounts(line):
    seg = _prep_amt(line or "")
    out = []
    for mm in re.finditer(_AMT, seg):
        v = _fmt_amount(mm.group(mm.lastindex or 0))
        if v:
            out.append((v, mm.start() / max(1, len(seg))))
    return out


def _label_only(line):
    f = _fold_keep(line or "")
    return bool(f.strip()) and re.search(r"[a-z]{3}", f) is not None and not _line_amounts(line) and len(f.split()) <= 10 and bool(_HDR_WORD.search(f))


def _value_line(line):
    """Ligne de valeurs : des montants et au plus un symbole monetaire, pas de texte."""
    if not _line_amounts(line):
        return False
    rest = re.sub(_AMT, " ", _prep_amt(line))
    return re.search(r"[A-Za-z]{3}", re.sub(r"(?i)euros?|eur", " ", rest)) is None


def _column_amount(lines, i, lfa, kstart):
    """Montant d'un intitule dont les valeurs sont sur les lignes suivantes, en colonnes. (valeur, penalite, contexte) ou None.
    - intitules sur une meme ligne : la valeur de meme rang sur la ligne de valeurs (a defaut, la plus proche en position) ;
    - intitules en liste (un par ligne) puis valeurs en liste : la valeur de meme rang."""
    toks = list(_HDR_TOKEN.finditer(lfa))
    if len(toks) >= 2 and not _line_amounts(lines[i]):
        idx = min(range(len(toks)), key=lambda k: abs(toks[k].start() - kstart))
        seen = 0
        for j in range(i + 1, len(lines)):
            if not lines[j].strip():
                continue
            seen += 1
            if seen > 3:
                break
            A = _line_amounts(lines[j])
            if not A:
                if _UNIT_LINE.match(lines[j]):
                    continue
                break
            if len(A) < 2:
                break
            if len(A) == len(toks):
                return A[idx][0], 0.2, lines[i] + " " + lines[j]
            rel = kstart / max(1, len(lfa))
            k = min(range(len(A)), key=lambda n_: abs(A[n_][1] - rel))
            return A[k][0], 0.8, lines[i] + " " + lines[j]
    if not _label_only(lines[i]):
        return None
    L = [l for l in lines if l.strip()]
    try:
        pos = next(n_ for n_, l in enumerate(L) if l is lines[i])
    except StopIteration:
        return None
    a = b = pos
    while a > 0 and _label_only(L[a - 1]) and pos - a < 8:
        a -= 1
    while b + 1 < len(L) and _label_only(L[b + 1]) and b - pos < 8:
        b += 1
    g, p = b - a + 1, pos - a
    if g < 2:
        return None
    vals, q = [], b + 1
    while q < len(L) and len(vals) < 14:
        if _value_line(L[q]):
            vals.extend(v for v, _ in _line_amounts(L[q]))
        elif not _UNIT_LINE.match(L[q]):
            break
        q += 1
    n = len(vals)
    if n < 2:
        return None
    k = p if n >= g else p - (g - n)
    if 0 <= k < n:
        return vals[k], (0.3 if n == g else 1.0), " ".join(L[a:b + 1]) + " -> " + " ".join(vals)
    return None


_PAYSLIP = re.compile(r"bulletin de (?:paie|salaire)|net imposable|salaire brut|net a payer avant impot|cotisations salariales|net paye")


def find_amounts_ex(text, hints=None, anti=None):
    """Montants candidats [{'value','score','ctx','label','hint','anti'}] : libelles appris d'abord, puis « net a payer » / « total TTC » / « nouveau solde »...
    (meme avec des fautes d'OCR), plutot en fin de document ; tolere les montants abimes des vieux scans."""
    t = normalize_ocr_numbers(text or "")
    lines = [l for l in t.splitlines()]
    nl = max(1, len(lines))
    cands = {}
    keys = [(re.compile(re.escape(h)), 12.0, True) for h in (hints or []) if h] + [(rx, w, False) for rx, w in _AMT_KEYS]
    for i, line in enumerate(lines):
        lf = _fold_keep(line)
        if not lf.strip():
            continue
        lfa = re.sub(r"(?<=[a-z])[01358](?=[a-z])", lambda m_: {"0": "o", "1": "l", "3": "e", "5": "s", "8": "b"}[m_[0]], lf)
        hit = None
        for rx, w, hinted in keys:
            mk = rx.search(lfa)
            if mk:
                hit = (mk, w, hinted); break
        if hit is None:
            words = list(re.finditer(r"\S+", lfa))
            for phrase, w in _AMT_FUZZY:
                n = len(phrase.split())
                for k in range(0, max(0, len(words) - n + 1)):
                    chunk = lfa[words[k].start():words[k + n - 1].end()]
                    if abs(len(chunk) - len(phrase)) <= 3 and difflib.SequenceMatcher(None, phrase, chunk).ratio() >= 0.82:
                        hit = (types.SimpleNamespace(start=lambda s_=words[k].start(): s_, end=lambda e_=words[k + n - 1].end(): e_), w * 0.92, False); break
                if hit:
                    break
        if hit is None:
            continue
        mk, w, hinted = hit
        got = _amount_in(line[mk.end():])
        ctx = line
        if not got:
            col = _column_amount(lines, i, lfa, mk.start())
            if col:
                got, ctx = (col[0], col[1]), col[2]
        j = i + 1
        while not got and j < len(lines) and j <= i + 3:
            if lines[j].strip():
                if _UNIT_LINE.match(lines[j]):
                    j += 1
                    continue
                got = _amount_in(re.sub(r"^\s*(?:[:=]|eur|€)?\s*", "", lines[j]), loose=False)
                ctx = line + " " + lines[j]
                if not got:
                    break
            j += 1
        if not got:
            continue
        v, pen = got
        sc = w + 1.5 * (i / nl) - pen
        antied = False
        if _AMT_NEG.search(lf[max(0, mk.start() - 14):mk.end() + 6]):
            sc -= 5.0
        if anti and any(h and h in lfa[:mk.end()] for h in anti) and not hinted:
            sc -= 8.0; antied = True
        label = _amt_label(lf, mk.end())
        if v not in cands or cands[v]["score"] < sc:
            cands[v] = {"value": v, "score": sc, "ctx": ctx, "label": label, "hint": hinted, "anti": antied, "_key": lfa[mk.start():mk.end()], "_line": lf}
    if _PAYSLIP.search(_fold_keep(t)):
        for cd in cands.values():
            if cd["hint"]:
                continue
            if re.search(r"net a payer|net a percevoir|net a verser|net paye", cd["_key"]):
                cd["score"] += 2.5
            elif re.search(r"brut|imposable|cotis|charge|retenue|cumul|conge", cd["_line"] + " " + cd["ctx"].lower()):
                cd["score"] -= 6.0
    for mm in re.finditer(_AMT + r"\s*(?:€|eur\b|euros?\b)", t, flags=re.I):
        v = _fmt_amount(mm[1])
        if v and v not in cands:
            ls = t.rfind("\n", 0, mm.start()) + 1
            cands[v] = {"value": v, "score": 1.0 + 0.5 * (t.count("\n", 0, mm.start()) / nl), "ctx": mm.group(0), "label": _amt_label(_fold_keep(t[ls:mm.start()]), mm.start() - ls), "hint": False, "anti": False}
    return sorted(cands.values(), key=lambda x: -x["score"])


def find_amounts(text):
    """Montants candidats [(valeur, score, contexte)] : « net a payer » / « total TTC » / « nouveau solde » en priorite, plutot en fin de document."""
    return [(x["value"], x["score"], x["ctx"]) for x in find_amounts_ex(text)]


def amount_from_text(text):
    """Montant lu dans un court texte (zone tracee sur le PDF) : tolere les chiffres abimes ; '' si rien."""
    t = clean(text or "")
    t = re.sub(r"(?<![\w])[0-9OoIl|SBZ][0-9OoIl|SBZ ']{0,10} ?[,.] ?[0-9OoIl|SBZ]{2}(?![\w])", lambda m_: m_[0].translate(_DIGIT_FIX), t)
    t = _prep_amt(normalize_ocr_numbers(t))
    best = ""
    for mm in re.finditer(_AMT, t):
        v = _fmt_amount(mm[1])
        if v:
            best = v if not best or len(v) >= len(best) else best
    if best:
        return best
    got = _amount_in(" " + t.strip())
    return got[0] if got else ""


# ----- client / destinataire : libelles (« destinataire », « titulaire »...), civilites (« Madame Claire Dupont »), blocs d'adresse, clients deja connus, libelles appris
_CIV = r"(?:m\.|mr\.?|monsieur|mme\.?|madame|mlle\.?|mademoiselle|m\. et mme|mr et mme|monsieur et madame|m et mme)"
_CLIENT_LABELS = (
    (re.compile(r"factur[ee] a\b|adress[ee]e? a\b|a l'attention de|a l attention de|destinataire"), 8.0, "destinataire"),
    (re.compile(r"\bclient(?:e)?\b(?! *(?:n|no|numero|ref|reference|id)\b)"), 7.5, "client"),
    (re.compile(r"\btitulaire\b|\bassure(?:e)?\b|\bbeneficiaire\b|\blocataire\b|\badherent(?:e)?\b|\babonne(?:e)?\b|\bcotisant(?:e)?\b|\bporteur\b|\bproprietaire\b"), 7.0, "titulaire"),
    (re.compile(r"nom (?:et|&) prenom|nom prenom|\bnom\b *:|\bnom\b *$"), 5.5, "nom"),
)
_NOT_PERSON = re.compile(r"\b(?:sarl|sas|sasu|eurl|sci|sa|s\.a|snc|banque|mutuelle|assurances?|mairie|service|direction|agence|societe|caisse|centre|cabinet|ministere|tresor|impots|finances|syndic|ets|etablissements?|compagnie|groupe|association|entreprise|hopital|clinique|ecole|college|lycee|universite|prefecture|departement|region|republique|facture|devis|releve|bulletin|avis|page|date|total|tva|siret|siren|iban|bic|tel|telephone|fax|www|montant|reference|numero|objet|contrat|attestation|quittance|echeance|paiement|reglement|abonnement|consommation|energie|electricite|gaz|eau|internet|mobile|telecom|operateur)\b")
_ADDR_WORD = re.compile(r"\b(?:rue|avenue|av\.|bd|boulevard|chemin|impasse|allee|place|route|cedex|b\.?p\.?|cours|quai|residence|lotissement|hameau|zone|za|zi)\b")


def _civ_strip(s):
    return re.sub(r"(?i)^\W*" + _CIV + r"\s+", "", s or "").strip()


def _clean_client(s):
    s = re.sub(r"\s+", " ", s or "").strip(" :;,-.\u2022\u00b7|_")
    s = _civ_strip(s)
    s = re.sub(r"\s*\b\d{5}\b.*$", "", s)
    return s.strip(" :;,-.")


def _person_like(s, strict=True):
    v = _clean_client(s)
    f = fold(v)
    if not (3 <= len(v) <= 48) or re.search(r"\d|@|https?:|www\.", v):
        return False
    words = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’\-]*\.?", v)
    if not words or len(words) > 5 or " ".join(words).replace(".", "") != v.replace(".", ""):
        return False
    if _ADDR_WORD.search(f):
        return False
    if strict:
        if _NOT_PERSON.search(f) or len(words) < 2:
            return False
        if sum(1 for w in words if w[0].isupper()) < len(words) - 1 and not v.isupper():
            return False
        if all(len(w) <= 2 for w in words):
            return False
    return True


def find_clients(text, known_clients=None, hints=None, anti=None, issuer=""):
    """Clients / destinataires candidats [{'value','score','ctx','label','hint','anti','source'}] ; les clients deja connus (meme abimes par l'OCR) et les libelles appris passent en premier."""
    lines = [l for l in (text or "").splitlines()]
    nl = max(1, len(lines))
    fi = fold(issuer or "")
    out = {}

    def put(value, score, ctx, label, source, hinted=False, antied=False):
        v = _clean_client(value)
        if not v:
            return
        if fi and (fold(v) == fi or difflib.SequenceMatcher(None, fold(v), fi).ratio() >= 0.88):
            return
        k = fold(v)
        if k not in out or out[k]["score"] < score:
            out[k] = {"value": v, "score": score, "ctx": ctx.strip()[:60], "label": label, "hint": hinted, "anti": antied, "source": source}

    def next_text(i):
        for j in range(i + 1, min(len(lines), i + 4)):
            if lines[j].strip():
                return lines[j], j
        return "", i

    lab_rx = [(re.compile(re.escape(h)), 12.0, h, True) for h in (hints or []) if h] + [(rx, w, name, False) for rx, w, name in _CLIENT_LABELS]
    for i, line in enumerate(lines):
        lf = _fold_keep(line)
        if not lf.strip():
            continue
        pos = 1.2 * (1 - i / nl)
        for rx, w, name, hinted in lab_rx:
            mk = rx.search(lf)
            if not mk:
                continue
            rest = line[mk.end():].lstrip(" :;-.\u2022")
            val = rest if rest.strip() else None
            ctx = line
            if val is None:
                nxt, j = next_text(i)
                val, ctx = nxt, line + " / " + nxt
            val = re.split(r"\s{2,}|\s\|\s|\bn[°o]\b|\bref\b|\bdate\b|\bne(?:e)? le\b|\bne(?:e)? en\b|\d", val or "")[0]
            if _person_like(val, strict=False) and not _NOT_PERSON.search(fold(_clean_client(val))) or (hinted and _person_like(val, strict=False)):
                antied = bool(anti and any(h and h in lf for h in anti)) and not hinted
                put(val, w + pos - (8.0 if antied else 0.0), ctx, name if not hinted else mk.group(0), "libelle", hinted, antied)
            break
        mc = re.match(r"^\W*(" + _CIV + r")\s+(.+)$", line.strip(), flags=re.I)
        if mc and i <= nl * 0.7:
            val = re.split(r"\s{2,}|\s\|\s|\d", mc[2])[0]
            if _person_like(val, strict=False) and not _NOT_PERSON.search(fold(val)):
                put(val, 6.5 + pos, line, "civilite", "civilite")
    for i, line in enumerate(lines[:-1]):
        s = line.strip()
        if not s or i > nl * 0.75 or not _person_like(s, strict=True):
            continue
        nxt, j = next_text(i)
        nf = _fold_keep(nxt)
        if re.match(r"\s*\d{1,4}[a-z]?(?: ?(?:bis|ter))?[,\- ]+\S", nxt) and (_ADDR_WORD.search(nf) or re.search(r"\d", nf)) or re.match(r"\s*\d{5}\b", nxt):
            put(s, 4.0 + 1.2 * (1 - i / nl), s + " / " + nxt, "bloc adresse", "adresse")
    for kc in (known_clients or [])[:300]:
        kf = fold(kc)
        n_w = max(1, len(kf.split()))
        for i, line in enumerate(lines):
            lf = fold(line)
            if len(lf) < 4:
                continue
            words = lf.split()
            hit = ""
            for k in range(0, max(1, len(words) - n_w + 1)):
                chunk = " ".join(words[k:k + n_w])
                if chunk == kf or (abs(len(chunk) - len(kf)) <= 3 and difflib.SequenceMatcher(None, kf, chunk).ratio() >= 0.86):
                    hit = chunk; break
            if hit:
                put(kc, 9.0 + 1.0 * (1 - i / nl), line, "client connu", "connu")
                break
    return sorted(out.values(), key=lambda x: -x["score"])


def client_from_text(text):
    """Nom lu dans un court texte (zone tracee sur le PDF) : on enleve la civilite, l'adresse et les chiffres ; '' si rien d'exploitable."""
    for line in (text or "").splitlines() or [""]:
        v = _clean_client(line)
        if _person_like(v, strict=False):
            return v
    v = _clean_client(re.sub(r"\s+", " ", text or ""))
    return v[:48] if v and not re.search(r"\d", v) and not _ADDR_WORD.search(fold(v)) else ""


# ----- types de document
_TYPE_RULES = (
    ("Facture", "Factures", ((r"\bfacture\b", 6.0),), ((r"montant ttc|total ttc|\btva\b|net a payer|date d.echeance|reference client|total ht", 1.0),)),
    ("Avoir", "Factures", ((r"\bavoir\b", 6.5),), ()),
    ("Devis", "Factures", ((r"\bdevis\b|proposition commerciale|bon pour accord", 6.0),), ()),
    ("Fiche de paie", "Fiches de paie", ((r"bulletin de (?:paie|salaire)|fiche de paie|bulletin de paye", 7.5),), ((r"salaire brut|net a payer avant impot|cotisations|conges payes|net imposable|heures travaillees|smic", 1.6),)),
    ("RIB", "Banque", ((r"releve d.identite bancaire|\brib\b", 7.5),), ()),
    ("Relevé bancaire", "Banque", ((r"releve de compte|releve bancaire|releve de comptes|extrait de compte", 7.5),), ((r"\bsolde\b|\biban\b|\bdebit\b|\bcredit\b|virement|prelevement|operations?", 1.1),)),
    ("Taxe foncière", "Impôts", ((r"taxe fonciere|avis de taxe fonciere", 8.0),), ()),
    ("Avis d'imposition", "Impôts", ((r"avis d.imposition|avis d.impot|impot sur le revenu|avis de situation declarative|taxe d.habitation|finances publiques|\burssaf\b|\bdgfip\b", 7.0),), ()),
    ("Quittance", "Divers", ((r"quittance de loyer|\bquittance\b", 7.0),), ()),
    ("Contrat", "Contrats", ((r"\bcontrat\b|\bavenant\b|conditions particulieres|conditions generales|\bbail\b|convention", 5.0),), ()),
    ("Assurance", "Assurance", ((r"attestation d.assurance|avis d.echeance|\bassurance\b|sinistre|\bprime\b|\bgarantie", 4.5),), ()),
    ("Attestation", "Divers", ((r"\battestation\b|certificat", 4.0),), ()),
    ("Courrier", "Divers", ((r"\bobjet *:|madame, *monsieur|\bcher\b|veuillez agreer", 3.0),), ()),
)


def detect_doc_type(text):
    lines = [l for l in (text or "").splitlines() if l.strip()]
    head = fold("\n".join(lines[:12]))
    top = fold("\n".join(lines[:40]))
    full = fold(text or "")
    best, bs = ("Document", "Divers"), 0.0
    for name, cat, titles, bodies in _TYPE_RULES:
        s = 0.0
        for rx, w in titles:
            if re.search(rx, head):
                s += w * 1.7
            elif re.search(rx, top):
                s += w * 1.15
            elif re.search(rx, full):
                s += w * 0.6
        for rx, w in bodies:
            s += min(3.0, w * len(re.findall(rx, full)))
        if s > bs + 0.01:
            best, bs = (name, cat), s
    return best[0], best[1], bs


# ----- emetteurs
_LEGAL = re.compile(r"\b(?:sas|sasu|sarl|eurl|sa|sci|snc|gie|scop|association|groupe|banque|caisse|mutuelle|mutuelles|assurances?|mairie|ville de|tresor public|direction generale|ministere|cpam|caf|urssaf|dgfip|impots?)\b")
_ISS_BAD = re.compile(r"\b(?:facture|devis|releve|bulletin|avis|page|date|client|total|tva|siret|siren|iban|bic|tel|tél|telephone|fax|www|montant|reference|numero|objet|madame|monsieur|mme|rue|avenue|boulevard|chemin|impasse|allee|cedex|bp|code|paiement|adresse|periode|echeance|solde|details?|designation|quantite|prix|net a payer|ttc|original|duplicata|copie)\b|@|\d{5}|\b\d{4,}\b")
_ISS_DOC_WORD = re.compile(r"^(?:facture|devis|releve|bulletin|avis|attestation|contrat|quittance|avoir)\b")


def _tidy_issuer(s):
    s = re.sub(r"\s+", " ", s or "").strip(" -–—:;,.|*_")
    s = re.sub(r"(?i)\s*(?:au capital|rcs|siret|siren|n° tva|tva).*$", "", s).strip(" -–—:;,.|")
    if s.isupper() and len(s) > 10:
        s = " ".join(w if (len(w) <= 4 and w.isalpha() and w in ("EDF", "GDF", "CAF", "CPAM", "SNCF", "MAIF", "MACIF", "AXA", "BNP", "LCL", "SFR", "RATP", "URSSAF", "DGFIP", "SAS", "SARL", "SA")) else w.capitalize() for w in s.split(" "))
    return s[:80]


def plausible_issuer(s):
    s = clean(s)
    return 2 <= len(s) <= 70 and len(re.findall(r"[A-Za-zÀ-ÿ]", s)) >= 2 and len(re.findall(r"\d", s)) < 6 and not _ISS_DOC_WORD.match(fold(s))


def find_issuers(text, known=None):
    """Emetteurs candidats [(nom, score)] : noms deja connus trouves dans le texte (en tete de page surtout), mentions legales (SA, SAS, « au capital de »),
    noms de domaine, lignes d'en-tete plausibles. Les adresses, destinataires et mots de document sont ecartes."""
    t = text or ""
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    n = max(1, len(lines))
    low_lines = [fold(l) for l in lines]
    full = "\n".join(low_lines)
    cands = {}

    def add(name, sc):
        name = _tidy_issuer(name)
        if len(name) < 2 or len(re.findall(r"[A-Za-zÀ-ÿ]", name)) < 2:
            return
        k = fold(name)
        if k not in cands or cands[k][1] < sc:
            cands[k] = (name, sc)

    for kn in (known or []):
        fk = fold(kn)
        if len(fk) < 3:
            continue
        rx = re.compile(r"(?<![a-z0-9])" + re.escape(fk) + r"(?![a-z0-9])")
        hits = [i for i, l in enumerate(low_lines) if rx.search(l)]
        if hits:
            add(kn, 10.0 + (3.0 if hits[0] < 15 else 0.0) + min(2.0, 0.4 * len(hits)))
    for i, (l, lf) in enumerate(zip(lines[:40], low_lines[:40])):
        if len(l) < 3 or len(l) > 70:
            continue
        legal = bool(_LEGAL.search(lf))
        bad = bool(_ISS_BAD.search(lf)) or bool(_ISS_DOC_WORD.match(lf)) or bool(re.search(r"\d[,.]\d|€|%|\bkwh\b|\bm3\b", lf))
        if bad and not (legal and not re.search(r"\d|@|\bwww\b", lf)):
            continue
        if re.search(r"^\W*(?:m|mme|mlle|mr)\b\.?\s", lf):
            continue
        sc = max(0.0, 4.0 - 0.25 * i) + (3.0 if legal else 0.0)
        if re.fullmatch(r"[A-Z0-9ÉÈÀÇ][A-Z0-9ÉÈÀÇ &'’\-\.]{1,40}", l):
            sc += 2.0
        if len(l.split()) > 6:
            sc -= 2.0
        add(l, sc)
    for mm in re.finditer(r"([A-Z][A-Za-zÀ-ÿ&'’\- ]{2,40}?)[ \t]*(?:,|-)?[ \t]*(?:SA|SAS|SARL|SASU|SCI)?[ \t]*(?:au capital de|RCS\b|SIRET\b)", t):
        add(mm[1], 5.0)
    for mm in re.finditer(r"(?:www\.|@)([a-z0-9\-]{3,25})\.(?:fr|com|net|org|eu)", t.lower()):
        dom = mm[1]
        if dom not in ("gmail", "orange", "hotmail", "outlook", "yahoo", "free", "wanadoo", "sfr", "laposte", "live", "icloud"):
            add(dom.capitalize(), 3.5)
    return sorted(cands.values(), key=lambda x: -x[1])


def extract_fields(text, known_issuers=None, hints=None, anti=None, known_clients=None, learn=None):
    """Extraction complete a partir du texte : meilleure valeur + alternatives pour chaque champ."""
    dtype, cat, _ = detect_doc_type(text)
    dts = find_dates(text, period_end_bonus=5.0 if dtype in ("Relevé bancaire", "Fiche de paie") else 0.0, hints=hints, anti=anti)
    good = [x for x in dts if x["score"] > -2.5]       # echeances, validites et naissances restent en propositions mais ne sont jamais choisies seules
    full = [x for x in good if x["iso"]]
    pick = (full or good or [None])[0]
    if pick and full and good[0] is not pick and good[0]["score"] > pick["score"] + 3:
        pick = good[0]
    lr = learn or {}
    nxs = find_numbers_ex(text, *(lr.get("number") or (None, None)))
    nums = [(x["value"], x["score"]) for x in nxs]
    axs = find_amounts_ex(text, *(lr.get("amount") or (None, None)))
    iss = find_issuers(text, known_issuers)
    amount = ""
    if axs:
        amount = convert_francs(axs[0]["ctx"], axs[0]["value"])
    cls = find_clients(text, known_clients, *(lr.get("client") or (None, None)), issuer=iss[0][0] if iss else "")
    cl_alts = []
    for x in cls:
        if not any(difflib.SequenceMatcher(None, fold(x["value"]), fold(y)).ratio() >= 0.85 for y in cl_alts):
            cl_alts.append(x["value"])
    amts = [(x["value"], x["score"], x["ctx"]) for x in axs]

    return {"doc_type": dtype, "category": cat, "issuer": iss[0][0] if iss else "", "number": nums[0][0] if nums else "", "amount": amount,
            "date": pick["iso"] if pick else "", "year": pick["year"] if pick else "", "month": pick["month"] if pick else "",
            "date_alts": [{"iso": x["iso"], "year": x["year"], "month": x["month"], "ctx": x.get("ctx", ""), "label": x.get("label", "")} for x in dts[:6]],
            "date_reason": ((f"Lue après « {pick['ctx']} »" if pick.get("ctx") else "Aucun libellé devant la date : la plus probable du document") + (f" (libellé appris « {pick['label']} »)" if pick.get("hint") else "")) if pick else "Aucune date trouvée dans le texte",
            "date_weak": bool(pick and pick["score"] < 2.0),
            "issuer_alts": [x[0] for x in iss[:5]], "number_alts": [x[0] for x in nums[:5]], "amount_alts": [x[0] for x in amts[:5]],
            "amount_cands": [{"value": x["value"], "label": x["label"]} for x in axs[:6]],
            "number_cands": [{"value": x["value"], "label": x["label"]} for x in nxs[:6]],
            "number_reason": (f"Lu après « {nxs[0]['label'] or 'numéro'} »" + (" (libellé appris)" if nxs[0]["hint"] else "")) if nxs else "",
            "amount_reason": (f"Lue après « {axs[0]['label'] or 'valeur'} »" + (" (libellé appris)" if axs[0]["hint"] else "")) if axs else "Aucune valeur trouvée dans le texte",
            "amount_weak": bool(axs and axs[0]["score"] < 5.0),
            "client": cls[0]["value"] if cls else "", "client_alts": cl_alts[:6],
            "client_reason": (("Client déjà connu" if cls[0]["source"] == "connu" else f"Lu après « {cls[0]['label']} »" if cls[0]["source"] == "libelle" else "Lu dans le bloc d'adresse" if cls[0]["source"] == "adresse" else "Lu après la civilité") if cls else "")}


@_ext
def learn_template_issuer(self, tid, issuer):
    """Un style sans emetteur memorise adopte l'emetteur confirme par l'utilisateur : il sera repris tel quel sur les documents suivants."""
    issuer = clean(issuer)
    if not tid or not plausible_issuer(issuer):
        return False
    r = self.conn.execute("SELECT issuer_name FROM templates WHERE id=?", (tid,)).fetchone()
    if r and not (r["issuer_name"] or "").strip():
        self.conn.execute("UPDATE templates SET issuer_name=? WHERE id=?", (issuer, tid)); self.conn.commit()
        log(f"Style #{tid} : emetteur memorise = {issuer}")
        return True
    return False


# ================================================================== 10.10.2 -> 12.0 : DATES APPRISES, CORRIGEES, RELUES ; RECHERCHE ET BASE OPTIMISEES
@_ext
def redetect_dates(self, ids=None, only_suspect=True, apply=False):
    """Relit la date de documents deja classes a partir de leur texte, en ecartant les dates d'impression / de telechargement / d'import et en appliquant
    les libelles appris. Suspect = date du document a 3 jours ou moins de la date d'import (ou absente). Retourne [(id, titre, ancienne, nouvelle)]."""
    q = "SELECT id, title, doc_type, text, doc_date, year, month, imported_at, rule_id, keep_manual, event_date, template_id, issuer FROM documents"
    rows = self.conn.execute(q + (f" WHERE id IN ({','.join('?' * len(ids))})" if ids else ""), list(ids or [])).fetchall()
    out = []
    for r in rows:
        text = r["text"] or ""
        if not text.strip():
            continue
        try:
            imp = date.fromisoformat((r["imported_at"] or "")[:10])
        except ValueError:
            imp = date.today()
        suspect = (not r["doc_date"]) or (abs((date.fromisoformat(r["doc_date"]) - imp).days) <= 3 if re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["doc_date"] or "") else False)
        if only_suspect and not suspect:
            continue
        iso, y, mo = best_date(text, imp, r["doc_type"] or "", hints=hints_for(r["template_id"], r["issuer"]) or None, anti=hints_for(r["template_id"], r["issuer"], anti=True) or None)
        if not y or iso == (r["doc_date"] or ""):
            continue
        if iso and r["doc_date"] and abs((date.fromisoformat(iso) - imp).days) <= 3 and only_suspect:
            continue          # la meilleure date reste proche de l'import : rien de plus sur a proposer
        out.append((r["id"], r["title"], r["doc_date"] or "", iso or f"{mo}/{y}"))
        if apply:
            self.conn.execute("UPDATE documents SET doc_date=?, year=?, month=? WHERE id=?", (iso, y, mo, r["id"]))
            if not r["keep_manual"] and r["rule_id"]:
                k = compute_keep(get_rule(r["rule_id"]), iso, y, mo, r["event_date"] or "")
                self.conn.execute("UPDATE documents SET keep_until=?, keep_mode=?, keep_note=? WHERE id=?", (k["until"], k["mode"], k["label"], r["id"]))
    if apply and out:
        self.conn.commit()
        self.log_action("dates", None, f"{len(out)} date(s) de document relue(s)")
    return out


# ----- libelles appris : « pour ce style / cet emetteur, la date du document est celle qui suit tel libelle »
HINTS = {}
ANTI = {}
ISSUER_ALIAS = {}


def hints_for(template_id=None, issuer="", field="date", anti=False):
    out = []
    src = ANTI if anti else HINTS
    for key in (("style", str(template_id)) if template_id else None, ("issuer", fold(issuer or "")) if issuer else None):
        if key:
            out += src.get(key + (field,), [])
    out.sort(key=lambda x: -x[1])
    seen, res = set(), []
    for h, _ in out:
        if h not in seen:
            seen.add(h); res.append(h)
    return res[:5]


@_ext
def all_hints(self, anti=False):
    out = {}
    for r in self.conn.execute("SELECT scope, key, field, hint, n FROM " + ("field_antihints" if anti else "field_hints")):
        out.setdefault((r["scope"], r["key"], r["field"]), []).append((r["hint"], r["n"]))
    return out


@_ext
def learn_date_hint(self, template_id, issuer, text, iso):
    """Apres validation : memorise le libelle qui precede la date choisie (« date de facture »...) pour ce style et pour cet emetteur."""
    global HINTS
    if not iso or not text:
        return ""
    cand = next((x for x in find_dates(text) if x["iso"] == iso), None)
    label = (cand or {}).get("label", "")
    if not label or _DATE_NEG.search(label) or _DATE_PRINT.search(label):
        return ""
    for scope, key in (("style", str(template_id) if template_id else ""), ("issuer", fold(issuer or ""))):
        if key:
            self.conn.execute("INSERT INTO field_hints(scope, key, field, hint, n) VALUES (?,?,?,?,1) ON CONFLICT(scope, key, field, hint) DO UPDATE SET n=n+1", (scope, key, "date", label))
            self.conn.execute("DELETE FROM field_antihints WHERE scope=? AND key=? AND field='date' AND hint=?", (scope, key, label))
    self.conn.commit(); HINTS = self.all_hints()
    log(f"Libelle de date appris : « {label} » (style {template_id}, emetteur {issuer})")
    return label


def _label_of(text, iso, hints=None):
    if not iso or not text:
        return ""
    cand = next((x for x in find_dates(text, hints=hints) if x["iso"] == iso), None)
    return (cand or {}).get("label", "")


@_ext
def record_date_feedback(self, doc_id, template_id, issuer, text, proposed, final, source="import"):
    """Garde la trace de ce qu'Archiveo avait propose et de ce que vous avez valide. Date confirmee : le libelle est renforce. Date corrigee :
    le libelle choisi est appris et le libelle de la date refusee est ecarte pour ce style / cet emetteur."""
    global HINTS, ANTI
    if not final:
        return {}
    pl, fl = _label_of(text, proposed), _label_of(text, final)
    self.conn.execute("INSERT INTO date_feedback(ts, doc_id, template_id, issuer, proposed, final, proposed_label, final_label, source) VALUES (?,?,?,?,?,?,?,?,?)",
                      (datetime.now().isoformat(timespec="seconds"), doc_id, template_id, issuer or "", proposed or "", final, pl, fl, source))
    self.conn.commit()
    learned = self.learn_date_hint(template_id, issuer, text, final)
    banned = ""
    if proposed and proposed != final and pl and pl != fl and not _DATE_PRINT.search(pl):
        for scope, key in (("style", str(template_id) if template_id else ""), ("issuer", fold(issuer or ""))):
            if key:
                self.conn.execute("INSERT INTO field_antihints(scope, key, field, hint, n) VALUES (?,?,?,?,1) ON CONFLICT(scope, key, field, hint) DO UPDATE SET n=n+1", (scope, key, "date", pl))
                self.conn.execute("DELETE FROM field_hints WHERE scope=? AND key=? AND field='date' AND hint=?", (scope, key, pl))
        self.conn.commit(); banned = pl
        log(f"Libelle de date ecarte : « {pl} » (style {template_id}, emetteur {issuer})")
    HINTS = self.all_hints(); ANTI = self.all_hints(anti=True)
    return {"learned": learned, "banned": banned, "corrected": bool(proposed and proposed != final)}


@_ext
def date_stats(self, limit=200):
    rows = self.conn.execute("SELECT proposed, final FROM date_feedback ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    n = len(rows)
    ok = sum(1 for r in rows if r["proposed"] == r["final"])
    last = rows[:30]
    return {"total": n, "ok": ok, "corrected": n - ok, "rate": (ok / n) if n else None,
            "recent_rate": (sum(1 for r in last if r["proposed"] == r["final"]) / len(last)) if last else None,
            "hints": self.conn.execute("SELECT COUNT(*) FROM field_hints WHERE field='date'").fetchone()[0],
            "anti": self.conn.execute("SELECT COUNT(*) FROM field_antihints WHERE field='date'").fetchone()[0]}


@_ext
def hint_rows(self, anti=False, field="date"):
    tn = {str(r["id"]): r["name"] for r in self.conn.execute("SELECT id, name FROM templates")}
    out = []
    for r in self.conn.execute("SELECT scope, key, field, hint, n FROM " + ("field_antihints" if anti else "field_hints") + " WHERE field=? ORDER BY scope, key, n DESC", (field,)):
        out.append({"scope": r["scope"], "key": r["key"], "hint": r["hint"], "n": r["n"], "who": ("Style : " + tn.get(r["key"], "#" + r["key"])) if r["scope"] == "style" else "Émetteur : " + r["key"]})
    return out


@_ext
def hint_delete(self, scope, key, hint, anti=False, field="date"):
    global HINTS, ANTI
    self.conn.execute("DELETE FROM " + ("field_antihints" if anti else "field_hints") + " WHERE scope=? AND key=? AND field=? AND hint=?", (scope, key, field, hint)); self.conn.commit()
    HINTS = self.all_hints(); ANTI = self.all_hints(anti=True)


@_ext
def hint_add(self, scope, key, hint, anti=False, field="date"):
    global HINTS, ANTI
    hint = fold(hint).strip(" :;-")
    if len(hint) < 4 or not key:
        return False
    key = str(key) if scope == "style" else fold(key)
    self.conn.execute("INSERT INTO " + ("field_antihints" if anti else "field_hints") + "(scope, key, field, hint, n) VALUES (?,?,?,?,3) ON CONFLICT(scope, key, field, hint) DO UPDATE SET n=n+1", (scope, key, field, hint))
    self.conn.execute("DELETE FROM " + ("field_hints" if anti else "field_antihints") + " WHERE scope=? AND key=? AND field=? AND hint=?", (scope, key, field, hint))
    self.conn.commit(); HINTS = self.all_hints(); ANTI = self.all_hints(anti=True)
    return True


@_ext
def reset_date_learning(self):
    global HINTS, ANTI
    for t in ("field_hints", "field_antihints", "date_feedback", "field_feedback"):
        self.conn.execute(f"DELETE FROM {t}")
    self.conn.commit(); HINTS, ANTI = {}, {}
    self.log_action("apprentissage", None, "Apprentissage des dates réinitialisé")


@_ext
def doc_date_candidates(self, doc_id):
    """Dates trouvees dans le texte d'un document deja classe (avec contexte), notees comme a l'import."""
    d = self.conn.execute("SELECT text, doc_type, imported_at, template_id, issuer FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not d or not (d["text"] or "").strip():
        return []
    try:
        imp = date.fromisoformat((d["imported_at"] or "")[:10])
    except ValueError:
        imp = date.today()
    return find_dates(d["text"], imp, 5.0 if d["doc_type"] in ("Relevé bancaire", "Fiche de paie") else 0.0, hints=hints_for(d["template_id"], d["issuer"]) or None, anti=hints_for(d["template_id"], d["issuer"], anti=True) or None)


@_ext
def similar_docs(self, doc_id):
    d = self.conn.execute("SELECT template_id, issuer FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not d:
        return []
    ids = set()
    if d["template_id"]:
        ids |= {r[0] for r in self.conn.execute("SELECT id FROM documents WHERE template_id=?", (d["template_id"],))}
    if (d["issuer"] or "").strip():
        ids |= {r[0] for r in self.conn.execute("SELECT id FROM documents WHERE lower(issuer)=lower(?)", (d["issuer"],))}
    ids.discard(doc_id)
    return sorted(ids)


@_ext
def correct_doc_date(self, doc_id, iso, source="correction"):
    """Fixe la date d'un document deja classe, recalcule sa conservation et apprend de la correction. Retourne les identifiants de documents semblables."""
    d = self.conn.execute("SELECT doc_date, year, month, text, template_id, issuer, rule_id, keep_manual, event_date FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not d or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso or ""):
        return []
    y, mo = iso[:4], iso[5:7]
    self.conn.execute("UPDATE documents SET doc_date=?, year=?, month=? WHERE id=?", (iso, y, mo, doc_id))
    if not d["keep_manual"] and d["rule_id"]:
        k = compute_keep(get_rule(d["rule_id"]), iso, y, mo, d["event_date"] or "")
        self.conn.execute("UPDATE documents SET keep_until=?, keep_mode=?, keep_note=? WHERE id=?", (k["until"], k["mode"], k["label"], doc_id))
    self.conn.commit()
    self.record_date_feedback(doc_id, d["template_id"], d["issuer"], d["text"] or "", d["doc_date"] or "", iso, source)
    self.log_action("dates", doc_id, f"Date corrigée : {d['doc_date'] or '(vide)'} -> {iso}")
    return self.similar_docs(doc_id)


@_ext
def set_zone(self, tid, field, page, n, label=""):
    """Cree ou deplace la zone d'un champ pour un style (n = rectangle normalise x0, y0, x1, y1)."""
    cur = self.conn.execute("UPDATE zones SET x0=?, y0=?, x1=?, y1=?, page=? WHERE template_id=? AND field=?", (n[0], n[1], n[2], n[3], int(page), tid, field)).rowcount
    if not cur:
        self.conn.execute("INSERT INTO zones(template_id, field, label, x0, y0, x1, y1, page) VALUES (?,?,?,?,?,?,?,?)", (tid, field, label or field, n[0], n[1], n[2], n[3], int(page)))
    self.conn.commit()
    log(f"Zone {field} du style #{tid} {'deplacee' if cur else 'creee'} (page {page})")


@_ext
def known_hashes(self):
    return {r[0] for r in self.conn.execute("SELECT sha256 FROM documents")}


@_ext
def optimize_db(self, rebuild_text=True):
    """Maintenance : instantane de securite, ANALYZE, reconstruction de l'index de recherche, VACUUM. Retourne tailles et durees."""
    t0 = time.time()
    dbp = DIRS["base"] / "archiveo.db"
    before = dbp.stat().st_size if dbp.exists() else 0
    self.snapshot("optimisation")
    self.conn.commit()
    steps = {}
    t = time.time(); self.conn.execute("ANALYZE"); steps["analyse"] = time.time() - t
    if FTS_OK and rebuild_text:
        t = time.time()
        self.conn.execute("INSERT INTO documents_fts(documents_fts) VALUES ('rebuild')")
        self.conn.execute("INSERT INTO documents_fts(documents_fts) VALUES ('optimize')"); self.conn.commit(); steps["index de recherche"] = time.time() - t
    t = time.time(); self.conn.execute("PRAGMA optimize"); self.conn.commit(); self.conn.execute("VACUUM"); steps["compactage"] = time.time() - t
    after = dbp.stat().st_size if dbp.exists() else 0
    t = time.time(); n = len(self.search("facture", light=True)); probe = time.time() - t
    self.log_action("optimisation", None, f"Base optimisee : {before / 1e6:.1f} -> {after / 1e6:.1f} Mo en {time.time() - t0:.1f} s")
    return {"before": before, "after": after, "seconds": time.time() - t0, "steps": steps, "search_ms": probe * 1000, "search_hits": n}

# ----- valeur finale et client : memes retours, memes libelles appris / ecartes que pour la date
_GENERIC_AMT = {"total", "montant", "solde", "ttc", "net", "a payer", "somme"}
_DEFAULT_CLIENT_LABELS = {"client", "destinataire", "titulaire", "nom", "civilite", "bloc adresse", "client connu"}


def _same_amount(a, b):
    fa, fb = _amount_float(a), _amount_float(b)
    return fa is not None and fb is not None and abs(fa - fb) < 0.005


def _label_before(text, variants, max_words=3):
    """Libelle qui precede une valeur dans le texte : mots avant elle sur sa ligne, sinon petite ligne du dessus (« Patient : Claire DUPONT » -> « patient »)."""
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        lf = _fold_keep(line)
        for v in variants:
            vf = fold(v)
            k = lf.find(vf) if vf else -1
            if k < 0:
                continue
            words = re.findall(r"[a-z']+", lf[:k])[-max_words:]
            if words and not set(words) <= {"le", "la", "de", "du", "au", "a", "et", "en", "l", "d"}:
                return " ".join(words)[-34:]
            for j in range(i - 1, max(-1, i - 3), -1):
                prev = lines[j].strip()
                if prev:
                    pw = re.findall(r"[a-z']+", _fold_keep(prev))
                    return " ".join(pw[-max_words:])[-34:] if pw and len(prev) <= 34 and not re.search(r"\d", prev) else ""
            return ""
    return ""


def _field_label(field, text, value, known_clients=None):
    if not value or not text:
        return ""
    if field == "amount":
        lab = next((x["label"] for x in find_amounts_ex(text) if _same_amount(x["value"], value)), "")
        if lab:
            return lab
        fv = _amount_float(value)
        return _label_before(text, {value, value.replace(" ", ""), f"{fv:.2f}".replace(".", ",") if fv is not None else value}) if fv is not None else ""
    if field == "client":
        x = next((x for x in find_clients(text, known_clients) if difflib.SequenceMatcher(None, fold(x["value"]), fold(value)).ratio() >= 0.85 and x["source"] == "libelle"), None)
        if x:
            return x["label"]
        return _label_before(text, {value}, 2)
    if field == "number":
        lab = next((x["label"] for x in find_numbers_ex(text) if fold(x["value"]) == fold(value)), "")
        return lab or _label_before(text, {value}, 3)
    return ""


def _learnable(field, label):
    if not label or len(label) < 5 or _DATE_PRINT.search(label):
        return False
    if field == "number":
        return label not in {"numero", "reference", "facture", "contrat", "dossier", "police", "avis", "devis", "numero de facture", "numero de contrat", "numero de dossier"}
    if field == "amount":
        return label not in _GENERIC_AMT and not _AMT_NEG.search(label)
    if field == "client":
        return label not in _DEFAULT_CLIENT_LABELS
    return True


@_ext
def record_field_feedback(self, field, doc_id, template_id, issuer, text, proposed, final, source="import"):
    """Retour de l'utilisateur sur la valeur finale ou le client : trace, libelle de la bonne valeur appris, libelle de la valeur refusee ecarte (style + emetteur)."""
    global HINTS, ANTI
    if field == "date":
        return self.record_date_feedback(doc_id, template_id, issuer, text, proposed, final, source)
    final, proposed = (final or "").strip(), (proposed or "").strip()
    if not final:
        return {}
    if field == "issuer":
        return self._issuer_feedback(doc_id, template_id, proposed, final, source)
    same = _same_amount(proposed, final) if field == "amount" else fold(proposed) == fold(final)
    pl, fl = _field_label(field, text, proposed), _field_label(field, text, final)
    self.conn.execute("INSERT INTO field_feedback(ts, doc_id, field, template_id, issuer, proposed, final, proposed_label, final_label, source) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (datetime.now().isoformat(timespec="seconds"), doc_id, field, template_id, issuer or "", proposed, final, pl, fl, source))
    scopes = (("style", str(template_id) if template_id else ""), ("issuer", fold(issuer or "")))
    learned = banned = ""
    if _learnable(field, fl):
        for scope, key in scopes:
            if key:
                self.conn.execute("INSERT INTO field_hints(scope, key, field, hint, n) VALUES (?,?,?,?,1) ON CONFLICT(scope, key, field, hint) DO UPDATE SET n=n+1", (scope, key, field, fl))
                self.conn.execute("DELETE FROM field_antihints WHERE scope=? AND key=? AND field=? AND hint=?", (scope, key, field, fl))
        learned = fl
    if not same and proposed and _learnable(field, pl) and pl != fl:
        for scope, key in scopes:
            if key:
                self.conn.execute("INSERT INTO field_antihints(scope, key, field, hint, n) VALUES (?,?,?,?,1) ON CONFLICT(scope, key, field, hint) DO UPDATE SET n=n+1", (scope, key, field, pl))
                self.conn.execute("DELETE FROM field_hints WHERE scope=? AND key=? AND field=? AND hint=?", (scope, key, field, pl))
        banned = pl
    self.conn.commit()
    HINTS = self.all_hints(); ANTI = self.all_hints(anti=True)
    if learned or banned:
        log(f"Libelle appris pour {field} : « {learned} » ; ecarte : « {banned} » (style {template_id}, emetteur {issuer})")
    return {"learned": learned, "banned": banned, "corrected": not same}


@_ext
def field_stats(self, field, limit=200):
    if field == "date":
        return self.date_stats(limit)
    rows = self.conn.execute("SELECT proposed, final FROM field_feedback WHERE field=? ORDER BY id DESC LIMIT ?", (field, limit)).fetchall()
    eq = (lambda r: _same_amount(r["proposed"], r["final"])) if field == "amount" else (lambda r: fold(r["proposed"]) == fold(r["final"]))
    n, ok = len(rows), sum(1 for r in rows if eq(r))
    last = rows[:30]
    return {"total": n, "ok": ok, "corrected": n - ok, "rate": (ok / n) if n else None,
            "recent_rate": (sum(1 for r in last if eq(r)) / len(last)) if last else None,
            "hints": self.conn.execute("SELECT COUNT(*) FROM field_hints WHERE field=?", (field,)).fetchone()[0],
            "anti": self.conn.execute("SELECT COUNT(*) FROM field_antihints WHERE field=?", (field,)).fetchone()[0]}


@_ext
def known_clients(self):
    """Clients deja saisis (les plus frequents d'abord) : ils servent a reconnaitre et a corriger un nom abime par l'OCR."""
    cnt = {}
    for r in self.conn.execute("SELECT fields_json FROM documents WHERE fields_json LIKE '%\"client\"%'"):
        try:
            v = (json.loads(r[0] or "{}").get("client") or "").strip()
        except Exception:
            continue
        if v:
            cnt[v] = cnt.get(v, 0) + 1
    return [k for k, _ in sorted(cnt.items(), key=lambda kv: -kv[1])][:200]


def _doc_client(row):
    try:
        return (json.loads(row["fields_json"] or "{}").get("client") or "").strip()
    except Exception:
        return ""


doc_client = _doc_client


@_ext
def doc_field_candidates(self, doc_id, field):
    """Valeurs / clients / numeros / emetteurs trouves dans le texte d'un document deja classe : [{'value','label','score','hint','anti','source'}]."""
    d = self.conn.execute("SELECT text, template_id, issuer FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not d or not (d["text"] or "").strip():
        return []
    h, a = hints_for(d["template_id"], d["issuer"], field) or None, hints_for(d["template_id"], d["issuer"], field, anti=True) or None
    if field == "amount":
        return [{"value": x["value"], "label": x["label"], "score": x["score"], "hint": x["hint"], "anti": x["anti"], "source": ""} for x in find_amounts_ex(d["text"], h, a)]
    if field == "number":
        return [{"value": x["value"], "label": x["label"], "score": x["score"], "hint": x["hint"], "anti": x["anti"], "source": ""} for x in find_numbers_ex(d["text"], h, a)]
    if field == "issuer":
        rej = hints_for(d["template_id"], None, "issuer", anti=True) if d["template_id"] else []
        return [{"value": n, "label": "", "score": s, "hint": False, "anti": fold(n) in rej, "source": ""} for n, s in find_issuers(d["text"], self.known_issuers())]
    if field == "client":
        return find_clients(d["text"], self.known_clients(), h, a, d["issuer"] or "")
    return []


@_ext
def correct_doc_field(self, doc_id, field, value, source="correction"):
    """Fixe la valeur finale, le client, le numero ou l'emetteur d'un document classe et apprend de la correction. Retourne les documents semblables."""
    d = self.conn.execute("SELECT amount, number, issuer, fields_json, text, template_id FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not d:
        return []
    value = (value or "").strip()
    if field == "amount":
        value = amount_from_text(value) or value
        old = d["amount"] or ""
        self.conn.execute("UPDATE documents SET amount=? WHERE id=?", (value, doc_id))
    elif field == "number":
        old = d["number"] or ""
        self.conn.execute("UPDATE documents SET number=? WHERE id=?", (value, doc_id))
    elif field == "issuer":
        old = d["issuer"] or ""
        self.conn.execute("UPDATE documents SET issuer=? WHERE id=?", (value, doc_id))
    elif field == "client":
        old = _doc_client(d)
        try:
            fj = json.loads(d["fields_json"] or "{}")
        except Exception:
            fj = {}
        fj["client"] = value
        self.conn.execute("UPDATE documents SET fields_json=? WHERE id=?", (json.dumps(fj, ensure_ascii=False), doc_id))
    else:
        return []
    self.conn.commit()
    self.record_field_feedback(field, doc_id, d["template_id"], value if field == "issuer" else d["issuer"], d["text"] or "", old, value, source)
    self.log_action("champs", doc_id, f"{FIELD_NAMES_FR.get(field, field)} corrigé(e) : {old or '(vide)'} -> {value}")
    return self.similar_docs(doc_id)


FIELD_NAMES_FR = {"amount": "Valeur", "client": "Client", "number": "Numéro", "issuer": "Émetteur", "date": "Date"}


@_ext
def redetect_field(self, field, ids=None, only_suspect=True, apply=False):
    """Relit la valeur finale, le client, le numero ou l'emetteur de documents deja classes avec la lecture tolerante et les libelles appris. Retourne [(id, titre, ancien, nouveau)]."""
    rows = self.conn.execute("SELECT id, title, amount, number, issuer, fields_json, text, template_id FROM documents" + (f" WHERE id IN ({','.join('?' * len(ids))})" if ids else ""), list(ids or [])).fetchall()
    kc = self.known_clients() if field == "client" else None
    ki = self.known_issuers() if field == "issuer" else None
    out = []
    for r in rows:
        text = r["text"] or ""
        if not text.strip():
            continue
        h, a = hints_for(r["template_id"], r["issuer"], field) or None, hints_for(r["template_id"], r["issuer"], field, anti=True) or None
        if field == "amount":
            old = (r["amount"] or "").strip()
            if only_suspect and old:
                continue
            cs = find_amounts_ex(text, h, a)
            new = convert_francs(cs[0]["ctx"], cs[0]["value"]) if cs else ""
            same = bool(old) and bool(new) and (_same_amount(old, new) or old == new)
        elif field == "number":
            old = (r["number"] or "").strip()
            if only_suspect and old:
                continue
            cs = find_numbers_ex(text, h, a)
            new = cs[0]["value"] if cs else ""
            same = fold(old) == fold(new)
        elif field == "issuer":
            old = (r["issuer"] or "").strip()
            if only_suspect and old:
                continue
            rej = hints_for(r["template_id"], None, "issuer", anti=True) if r["template_id"] else []
            cs = [n for n, s in find_issuers(text, ki) if fold(n) not in rej]
            new = ISSUER_ALIAS.get(fold(cs[0]), cs[0]) if cs else ""
            same = fold(old) == fold(new)
        else:
            old = _doc_client(r)
            if only_suspect and old:
                continue
            cs = find_clients(text, kc, h, a, r["issuer"] or "")
            new = cs[0]["value"] if cs and cs[0]["score"] >= 4.0 else ""
            same = fold(old) == fold(new)
        if not new or same:
            continue
        out.append((r["id"], r["title"], old, new))
        if apply:
            if field == "amount":
                self.conn.execute("UPDATE documents SET amount=? WHERE id=?", (new, r["id"]))
            elif field == "number":
                self.conn.execute("UPDATE documents SET number=? WHERE id=?", (new, r["id"]))
            elif field == "issuer":
                self.conn.execute("UPDATE documents SET issuer=? WHERE id=?", (new, r["id"]))
            else:
                try:
                    fj = json.loads(r["fields_json"] or "{}")
                except Exception:
                    fj = {}
                fj["client"] = new
                self.conn.execute("UPDATE documents SET fields_json=? WHERE id=?", (json.dumps(fj, ensure_ascii=False), r["id"]))
    if apply and out:
        self.conn.commit()
        self.log_action("champs", None, f"{len(out)} {FIELD_NAMES_FR.get(field, field).lower()}(s) relu(e)s")
    return out



# ================================================================== 12.4 : RAPPELS D'ECHEANCES (contrats, assurances, garanties, factures, impots...)
_REMINDER_KINDS = (
    (re.compile(r"renouvellement|reconduction|tacite"), "Renouvellement"),
    (re.compile(r"resiliation|preavis"), "Résiliation avant le"),
    (re.compile(r"fin (?:de |du |d')?(?:la )?(?:garantie|contrat|bail|validite|periode|engagement)|garantie jusqu|jusqu.au terme"), "Fin de garantie / contrat"),
    (re.compile(r"expir|valable jusqu|valide jusqu|validite|date limite de validite"), "Expiration / validité"),
    (re.compile(r"a regler avant|a payer avant|paiement avant|reglement avant|avant le|date limite de paiement|date limite|au plus tard"), "À régler avant"),
    (re.compile(r"echeance|date d.echeance|prelevement le|prelevement du"), "Échéance"),
)
REMINDER_SKIP_TYPES = ("Relevé bancaire", "Fiche de paie", "RIB")


@_ext
def reminder_add(self, doc_id, label, due, source="manuel"):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due or ""):
        return None
    if self.conn.execute("SELECT 1 FROM reminders WHERE doc_id IS ? AND due_date=? AND label=?", (doc_id, due, label)).fetchone():
        return None
    cur = self.conn.execute("INSERT INTO reminders(doc_id, label, due_date, source, done, created_at) VALUES (?,?,?,?,0,?)", (doc_id, label, due, source, datetime.now().isoformat(timespec="seconds")))
    self.conn.commit()
    return cur.lastrowid


@_ext
def detect_reminders(self, doc_id):
    """Cherche dans le texte d'un document les dates a venir precedees d'un libelle d'echeance (renouvellement, expiration, a regler avant...) et cree les rappels."""
    d = self.conn.execute("SELECT title, text, doc_type FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not d or not (d["text"] or "").strip() or d["doc_type"] in REMINDER_SKIP_TYPES:
        return 0
    today = date.today().isoformat()
    horizon = (date.today() + timedelta(days=365 * 4)).isoformat()
    n = 0
    for x in find_dates(d["text"]):
        if not x["iso"] or x["iso"] < today or x["iso"] > horizon:
            continue
        ctx = fold(x.get("ctx", "") + " " + x.get("label", ""))
        kind = next((name for rx, name in _REMINDER_KINDS if rx.search(ctx)), None)
        if not kind:
            continue
        label = f"{kind} - {d['title']}"[:140]
        if self.conn.execute("SELECT 1 FROM reminders WHERE doc_id=? AND due_date=? AND source<>'manuel' AND label LIKE ?", (doc_id, x["iso"], kind + "%")).fetchone():
            continue
        if self.reminder_add(doc_id, label, x["iso"], "détecté"):
            n += 1
    if n:
        self.log_action("rappel", doc_id, f"{n} rappel(s) détecté(s)")
    return n


@_ext
def detect_reminders_all(self):
    n = 0
    for r in self.conn.execute("SELECT id FROM documents WHERE status='classé'").fetchall():
        n += self.detect_reminders(r[0])
    return n


@_ext
def reminder_done(self, rid):
    self.conn.execute("UPDATE reminders SET done=1 WHERE id=?", (rid,)); self.conn.commit()


@_ext
def reminder_dismiss(self, rid):
    self.conn.execute("UPDATE reminders SET done=2 WHERE id=?", (rid,)); self.conn.commit()          # ignore, mais ne sera pas recree par la detection


@_ext
def reminder_snooze(self, rid, days=7):
    self.conn.execute("UPDATE reminders SET snooze_until=? WHERE id=?", ((date.today() + timedelta(days=days)).isoformat(), rid)); self.conn.commit()


@_ext
def upcoming_all(self, days=90, include_overdue=True):
    """Tout ce qui arrive a echeance : rappels de documents, echeances des sujets, fin des durees de conservation. [{'kind','when','label','doc_id','ref','subject'}]"""
    today = date.today().isoformat()
    lim = (date.today() + timedelta(days=days)).isoformat()
    lo = "0000-00-00" if include_overdue else today
    out = []
    for r in self.conn.execute("SELECT r.*, d.title FROM reminders r LEFT JOIN documents d ON d.id=r.doc_id WHERE r.done=0 AND r.due_date BETWEEN ? AND ? AND (r.snooze_until IS NULL OR r.snooze_until='' OR r.snooze_until<=?) ORDER BY r.due_date", (lo, lim, today)):
        out.append({"kind": "Rappel", "when": r["due_date"], "label": r["label"], "doc_id": r["doc_id"], "ref": r["id"], "subject": ""})
    for e in self.conn.execute("SELECT e.*, s.name AS subject FROM subject_events e JOIN subjects s ON s.id=e.subject_id WHERE e.done=0 AND e.due_date<>'' AND e.due_date BETWEEN ? AND ? ORDER BY e.due_date", (lo, lim)):
        out.append({"kind": "Sujet", "when": e["due_date"], "label": e["label"], "doc_id": None, "ref": e["id"], "subject": e["subject"]})
    for r in self.conn.execute("SELECT id, title, keep_until, keep_mode FROM documents WHERE rule_id IS NOT NULL AND rule_id<>'' AND keep_until IS NOT NULL AND keep_until<>'' AND COALESCE(keep_mode,'') NOT IN ('permanent','variable','event','none') AND keep_until BETWEEN ? AND ?", (lo, lim)):
        out.append({"kind": "Conservation", "when": r["keep_until"], "label": f"Fin de la durée de conservation - {r['title']}", "doc_id": r["id"], "ref": r["id"], "subject": ""})
    return sorted(out, key=lambda x: (x["when"], x["kind"]))


def _ics_escape(s):
    return str(s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _ics_fold(line):
    b = line.encode("utf-8")
    if len(b) <= 74:
        return line
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > (74 if not out else 73):
            out.append(cur); cur = ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n ".join(out)


@_ext
def export_ics(self, dest, days=730):
    """Exporte les echeances (rappels, sujets, fin de conservation) en fichier calendrier .ics (journee entiere, alarmes J-7 et J-1)."""
    items = self.upcoming_all(days, include_overdue=False)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Archiveo//Echeances//FR", "CALSCALE:GREGORIAN", "X-WR-CALNAME:Archiveo - échéances"]
    for it in items:
        d0 = date.fromisoformat(it["when"])
        uid = hashlib.sha1(f"{it['kind']}|{it['ref']}|{it['when']}|{it['label']}".encode("utf-8")).hexdigest()[:24] + "@archiveo"
        desc = it["label"] + (f" ({it['subject']})" if it["subject"] else "")
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{d0:%Y%m%d}", f"DTEND;VALUE=DATE:{d0 + timedelta(days=1):%Y%m%d}",
                  _ics_fold("SUMMARY:" + _ics_escape(("[" + it["kind"] + "] " if it["kind"] != "Rappel" else "") + it["label"])), _ics_fold("DESCRIPTION:" + _ics_escape(desc)), "TRANSP:TRANSPARENT"]
        for trig in ("-P7D", "-P1D"):
            lines += ["BEGIN:VALARM", f"TRIGGER:{trig}", "ACTION:DISPLAY", "DESCRIPTION:" + _ics_escape(it["label"][:60]), "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    Path(dest).write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
    log(f"Calendrier exporte : {len(items)} echeance(s) -> {dest}")
    return len(items)



@_ext
def _issuer_feedback(self, doc_id, template_id, proposed, final, source):
    """Emetteur corrige : l'ancienne lecture est refusee pour ce style ; si c'est une variante d'orthographe, elle est ramenee a l'emetteur valide (alias)."""
    global HINTS, ANTI, ISSUER_ALIAS
    self.conn.execute("INSERT INTO field_feedback(ts, doc_id, field, template_id, issuer, proposed, final, proposed_label, final_label, source) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (datetime.now().isoformat(timespec="seconds"), doc_id, "issuer", template_id, final, proposed, final, "", "", source))
    same = fold(proposed) == fold(final)
    banned = ""
    if proposed and not same:
        if template_id:
            self.conn.execute("INSERT INTO field_antihints(scope, key, field, hint, n) VALUES ('style',?,?,?,1) ON CONFLICT(scope, key, field, hint) DO UPDATE SET n=n+1", (str(template_id), "issuer", fold(proposed)))
            self.conn.execute("DELETE FROM field_hints WHERE scope='style' AND key=? AND field='issuer' AND hint=?", (str(template_id), fold(proposed)))
            banned = proposed
        if difflib.SequenceMatcher(None, fold(proposed), fold(final)).ratio() >= 0.55:
            self.conn.execute("INSERT INTO issuer_alias(alias, canonical, n) VALUES (?,?,1) ON CONFLICT(alias) DO UPDATE SET canonical=excluded.canonical, n=n+1", (fold(proposed), final))
    self.conn.execute("DELETE FROM issuer_alias WHERE alias=?", (fold(final),))
    if template_id:
        self.conn.execute("DELETE FROM field_antihints WHERE scope='style' AND key=? AND field='issuer' AND hint=?", (str(template_id), fold(final)))
    self.conn.commit()
    HINTS = self.all_hints(); ANTI = self.all_hints(anti=True)
    ISSUER_ALIAS = {r[0]: r[1] for r in self.conn.execute("SELECT alias, canonical FROM issuer_alias")}
    if banned:
        log(f"Emetteur refuse pour le style {template_id} : « {proposed} » -> « {final} »")
    return {"learned": "", "banned": banned, "corrected": not same}


# ================================================================== 12.4 : QUASI-DOUBLONS (meme document numerise deux fois, a des qualites differentes)
@functools.lru_cache(maxsize=6000)
def _shingles(text, n=5, limit=4000):
    t = re.sub(r"[^a-z0-9]+", " ", fold(text or ""))[:limit]
    t = t.translate(str.maketrans("oiluz", "01102")) if False else t
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


@functools.lru_cache(maxsize=6000)
def _numtoks(text):
    t = (text or "")[:6000].translate(_DIGIT_FIX)
    return {x for x in re.findall(r"\d{2,}", t)}


def text_similarity(a, b):
    """(ressemblance du texte 0..1, ressemblance des nombres 0..1). Tolere le bruit d'OCR (n-grammes de caracteres) ; les nombres distinguent deux factures d'un meme emetteur."""
    sa, sb = _shingles(a), _shingles(b)
    if len(sa) < 30 or len(sb) < 30:
        return 0.0, 0.0
    jt = len(sa & sb) / float(len(sa | sb))
    na, nb = _numtoks(a), _numtoks(b)
    jn = (len(na & nb) / float(len(na | nb))) if (na or nb) else 1.0
    return jt, jn


NEAR_TEXT, NEAR_NUMS = 0.62, 0.6


def _amount_conflict(a, b):
    """Deux montants lisibles et nettement differents (hors simple faute de lecture d'un chiffre) : ce ne sont pas deux copies du meme document."""
    a, b = str(a or "").translate(_DIGIT_FIX), str(b or "").translate(_DIGIT_FIX)
    fa, fb = _amount_float(a), _amount_float(b)
    if fa is None or fb is None or abs(fa - fb) < 0.011:
        return False
    da, db_ = re.sub(r"\D", "", a), re.sub(r"\D", "", b)
    if len(da) == len(db_) and sum(x != y for x, y in zip(da, db_)) <= 1:
        return False
    return True


def _is_near(a_text, b_text):
    jt, jn = text_similarity(a_text, b_text)
    return (jt >= NEAR_TEXT and jn >= NEAR_NUMS), jt, jn


@_ext
def near_duplicates(self, max_docs=3000):
    """Groupes de quasi-doublons : meme contenu lu a des qualites differentes (emetteur voisin, texte tres proche, memes nombres). [{'docs': [...], 'sim': 0..1}]"""
    rows = self.conn.execute("SELECT id, title, issuer, doc_type, doc_date, amount, number, text, ocr_score, stored_path, imported_at FROM documents WHERE status='classé' AND text IS NOT NULL AND length(text)>80 ORDER BY imported_at DESC LIMIT ?", (max_docs,)).fetchall()
    buckets = {}
    for r in rows:
        buckets.setdefault((fold(r["issuer"] or "")[:12], r["doc_type"] or ""), []).append(r)
    exact = {frozenset(x["id"] for x in g) for g in self.find_duplicates()}
    groups, seen = [], set()
    for b in buckets.values():
        b = b[:400]
        for i in range(len(b)):
            for j in range(i + 1, len(b)):
                ok, jt, jn = _is_near(b[i]["text"], b[j]["text"])
                if ok and not _amount_conflict(b[i]["amount"], b[j]["amount"]):
                    ids = frozenset((b[i]["id"], b[j]["id"]))
                    if ids in exact or ids in seen:
                        continue
                    seen.add(ids)
                    groups.append({"docs": [b[i], b[j]], "sim": round(min(jt, 1.0), 2)})
    return sorted(groups, key=lambda g: -g["sim"])


@_ext
def near_duplicate_of(self, text, issuer="", doc_type=""):
    """Document deja archive qui ressemble au texte d'un document en cours d'import : {'row','sim'} ou None."""
    if len((text or "")) < 80:
        return None
    q = "SELECT id, title, issuer, doc_type, doc_date, amount, text, imported_at FROM documents WHERE status='classé' AND text IS NOT NULL AND length(text)>80"
    p = []
    if issuer:
        q += " AND lower(issuer)=lower(?)"; p.append(issuer)
    elif doc_type:
        q += " AND doc_type=?"; p.append(doc_type)
    best = None
    ax = find_amounts_ex(text)
    new_amt = ax[0]["value"] if ax else ""
    for r in self.conn.execute(q + " ORDER BY imported_at DESC LIMIT 400", p):
        ok, jt, jn = _is_near(text, r["text"])
        if ok and not _amount_conflict(new_amt, r["amount"]) and (best is None or jt > best["sim"]):
            best = {"row": r, "sim": round(min(jt, 1.0), 2)}
    return best


# ================================================================== 12.4 : FEUILLE INTERCALAIRE (separer automatiquement un lot numerise)
def is_separator(gray):
    """Feuille intercalaire Archiveo : grande bande noire en haut de page, reste de la page presque vide (le texte central reste tolere)."""
    if np is None or gray is None:
        return False
    a = np.asarray(gray.convert("L").resize((120, 170)), dtype=np.float32)
    dark = a < 90
    H, W = dark.shape
    rowfrac = dark[:, int(0.06 * W):int(0.94 * W)].mean(axis=1)
    band = rowfrac > 0.88
    best = run = end = 0
    for y in range(int(H * 0.5)):
        if band[y]:
            run += 1
            if run > best:
                best, end = run, y
        else:
            run = 0
    if best < 0.10 * H:
        return False
    rest = dark[min(H - 1, end + 4):, :]
    return rest.size > 0 and float(rest.mean()) < 0.06


def make_separator_image(width=1240, height=1754):
    """Image A4 (150 dpi) de la feuille intercalaire a imprimer : bande noire + consigne."""
    from PIL import ImageDraw, ImageFont
    im = Image.new("L", (width, height), 255)
    d = ImageDraw.Draw(im)
    d.rectangle([int(width * 0.03), int(height * 0.03), int(width * 0.97), int(height * 0.03) + int(height * 0.16)], fill=0)

    def font(sz):
        for name in ("arial.ttf", "Arial.ttf", "DejaVuSans.ttf", "segoeui.ttf"):
            try:
                return ImageFont.truetype(name, sz)
            except Exception:
                continue
        try:
            return ImageFont.load_default(size=sz)
        except Exception:
            return ImageFont.load_default()
    d.text((width // 2, int(height * 0.42)), "INTERCALAIRE", fill=0, font=font(int(width * 0.07)), anchor="mm")
    d.text((width // 2, int(height * 0.50)), "Archiveo : le document suivant commence après cette feuille.", fill=0, font=font(int(width * 0.025)), anchor="mm")
    d.text((width // 2, int(height * 0.54)), "Glissez cette feuille entre deux documents dans le chargeur.", fill=0, font=font(int(width * 0.022)), anchor="mm")
    return im


def make_separator_pdf(dest, copies=1):
    """PDF de feuilles intercalaires a imprimer (PIL seul : pas besoin de PyMuPDF)."""
    imgs = [make_separator_image().convert("L") for _ in range(max(1, int(copies)))]
    imgs[0].save(str(dest), "PDF", resolution=150.0, save_all=True, append_images=imgs[1:])
    return str(dest)


# ================================================================== 13.0 : FACTUR-X, FIABILITE, ALERTES, TOTAUX
def _xml_local(tag):
    return str(tag).rsplit("}", 1)[-1]


def _xml_find(el, *path):
    cur = [el]
    for name in path:
        nxt = []
        for e in cur:
            nxt.extend(ch for ch in e if _xml_local(ch.tag) == name)
        cur = nxt
        if not cur:
            return None
    return cur[0]


def _xml_text(el, *path):
    n = _xml_find(el, *path) if (el is not None and path) else el
    return (n.text or "").strip() if n is not None else ""


def fmt_eur(x):
    """1234.5 -> « 1 234,50 »."""
    return f"{abs(float(x)):,.2f}".replace(",", " ").replace(".", ",") if x >= 0 else "-" + f"{abs(float(x)):,.2f}".replace(",", " ").replace(".", ",")


def parse_facturx_xml(data):
    """Lit un XML Factur-X / ZUGFeRD (profil CII) : {issuer, number, date, amount, client, currency} ; {} si ce n'est pas une facture CII."""
    if not data or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        return {}
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return {}
    if _xml_local(root.tag) != "CrossIndustryInvoice":
        return {}
    trade = _xml_find(root, "SupplyChainTradeTransaction")
    out = {"number": _xml_text(root, "ExchangedDocument", "ID")}
    ds = _xml_text(root, "ExchangedDocument", "IssueDateTime", "DateTimeString")
    if re.fullmatch(r"\d{8}", ds):
        out["date"] = f"{ds[:4]}-{ds[4:6]}-{ds[6:]}"
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", ds):
        out["date"] = ds
    if trade is not None:
        agr = _xml_find(trade, "ApplicableHeaderTradeAgreement")
        if agr is not None:
            out["issuer"] = _xml_text(agr, "SellerTradeParty", "Name")
            out["client"] = _xml_text(agr, "BuyerTradeParty", "Name")
        st = _xml_find(trade, "ApplicableHeaderTradeSettlement")
        if st is not None:
            out["currency"] = _xml_text(st, "InvoiceCurrencyCode")
            for nm in ("DuePayableAmount", "GrandTotalAmount"):
                v = _xml_text(st, "SpecifiedTradeSettlementHeaderMonetarySummation", nm)
                try:
                    out["amount"] = fmt_eur(round(float(v), 2)) if v else ""
                except ValueError:
                    out["amount"] = ""
                if out.get("amount"):
                    break
    return {k: v for k, v in out.items() if v}


def facturx_fields(path):
    """XML Factur-X / ZUGFeRD embarque dans un PDF/A-3 : lecture exacte, sans OCR. {} s'il n'y en a pas."""
    if fitz is None:
        return {}
    try:
        doc = fitz.open(str(path))
    except Exception:
        return {}
    try:
        names = list(doc.embfile_names()) if hasattr(doc, "embfile_names") else []
        for nm in sorted(names, key=lambda n: (0 if any(k in n.lower() for k in ("factur", "zugferd", "xrechnung")) else 1, n)):
            if not nm.lower().endswith(".xml"):
                continue
            try:
                r = parse_facturx_xml(doc.embfile_get(nm))
            except Exception:
                continue
            if r.get("amount") or r.get("number"):
                return r
    except Exception:
        log_exception("Lecture Factur-X")
    finally:
        doc.close()
    return {}


def sum_amounts(rows):
    """Total des valeurs d'une liste de documents : (total, nombre de documents avec valeur)."""
    tot, n = 0.0, 0
    for r in rows:
        try:
            v = _amount_float((r["amount"] if hasattr(r, "keys") else r.get("amount")) or "")
        except Exception:
            v = None
        if v is not None:
            tot += v; n += 1
    return round(tot, 2), n


def _norm_cmp(kind, v):
    v = (v or "").strip()
    if kind == "amount":
        f = _amount_float(v)
        return None if f is None else round(f, 2)
    if kind == "date":
        return v[:10]
    return re.sub(r"[^a-z0-9]", "", fold(v))


@_ext
def reliability_report(self, progress=None, limit=None):
    """Controle de fiabilite : relit le texte de chaque document classe et compare avec les valeurs deja validees. Retourne
    {'docs', 'fields': {champ: {'n', 'ok', 'rate'}}, 'details': [{'id', 'title', 'field', 'stored', 'reread'}]}."""
    sql = "SELECT * FROM documents WHERE status='classé' AND length(COALESCE(text,''))>40 ORDER BY id DESC" + (f" LIMIT {int(limit)}" if limit else "")
    rows = self.conn.execute(sql).fetchall()
    ki, kc = self.known_issuers(), self.known_clients()
    stats = {k: {"n": 0, "ok": 0} for k in ("date", "amount", "number", "issuer", "client")}
    details = []
    for i, d in enumerate(rows):
        try:
            r = extract_fields(d["text"], ki, known_clients=kc)
        except Exception:
            continue
        stored = {"date": d["doc_date"] or "", "amount": d["amount"] or "", "number": d["number"] or "", "issuer": d["issuer"] or "", "client": doc_client(d) or ""}
        for k in stats:
            if not stored[k]:
                continue
            got = r.get(k) or ""
            if k == "date" and not got and r.get("year") and r.get("month"):
                got = f"{r['year']}-{str(r['month']).zfill(2)}"           # periode seule (fiche de paie, releve) : on compare le mois
            stats[k]["n"] += 1
            if k == "date" and len(got) == 7:
                same = stored[k][:7] == got
            else:
                same = _norm_cmp(k, stored[k]) == _norm_cmp(k, got) and _norm_cmp(k, got) not in (None, "")
            if same:
                stats[k]["ok"] += 1
            elif len(details) < 400:
                details.append({"id": d["id"], "title": d["title"], "field": k, "stored": stored[k], "reread": got})
        if progress and i % 20 == 0:
            progress(int(i * 100 / max(1, len(rows))), f"{i + 1}/{len(rows)} documents")
    for k, s in stats.items():
        s["rate"] = (s["ok"] / s["n"]) if s["n"] else None
    return {"docs": len(rows), "fields": stats, "details": details}


def reliability_csv(report, dest):
    import csv
    with open(dest, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Champ", "Documents comparés", "Identiques", "Taux"])
        for k, s in report["fields"].items():
            w.writerow([k, s["n"], s["ok"], "" if s["rate"] is None else f"{s['rate']:.1%}".replace(".", ",")])
        w.writerow([])
        w.writerow(["Document", "Champ", "Valeur validée", "Relecture"])
        for x in report["details"]:
            w.writerow([x["title"], x["field"], x["stored"], x["reread"]])
    return dest


def _month_index(iso):
    return int(iso[:4]) * 12 + int(iso[5:7]) - 1


@_ext
def smart_alerts(self, today=None, ignored=()):
    """Alertes intelligentes : montant inhabituel (par rapport aux derniers documents du meme emetteur et type) et document periodique manquant.
    Retourne [{'key','kind','title','detail','doc_id','when'}]."""
    today = today or date.today()
    ignored = set(ignored or ())
    rows = self.conn.execute("SELECT id,title,issuer,doc_type,amount,doc_date FROM documents WHERE status='classé' AND issuer<>'' AND doc_date<>''").fetchall()
    groups = {}
    for r in rows:
        iso = (r["doc_date"] or "")[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso):
            continue
        groups.setdefault((fold(r["issuer"]), r["doc_type"] or ""), []).append({"id": r["id"], "title": r["title"], "issuer": r["issuer"], "type": r["doc_type"] or "", "date": iso, "amount": _amount_float(r["amount"] or "")})
    out = []
    cur = today.year * 12 + today.month - 1
    for (_, dtype), docs in groups.items():
        if len(docs) < 4:
            continue
        docs.sort(key=lambda d: d["date"])
        last = docs[-1]
        label_ = f"{last['issuer']} ({dtype})" if dtype else last["issuer"]
        # 1) montant inhabituel
        if dtype != "Relevé bancaire" and last["amount"] and last["amount"] > 0 and (today - date.fromisoformat(last["date"])).days <= 120:
            prev = [d["amount"] for d in docs[:-1][-6:] if d["amount"] and d["amount"] > 0]
            if len(prev) >= 3:
                med = statistics.median(prev)
                ratio = last["amount"] / med if med else 1.0
                if ratio >= 1.30 or ratio <= 0.60:
                    key = f"montant|{last['issuer']}|{dtype}|{last['id']}"
                    if key not in ignored:
                        out.append({"key": key, "kind": "Montant inhabituel", "title": label_, "doc_id": last["id"], "when": last["date"],
                                    "detail": f"{fmt_eur(last['amount'])} € le {last['date'][8:]}/{last['date'][5:7]}/{last['date'][:4]}, soit {ratio - 1:+.0%} par rapport à l'habitude ({fmt_eur(med)} €)".replace("+-", "-")})
        # 2) document periodique manquant (serie mensuelle reguliere qui s'interrompt)
        months = sorted({_month_index(d["date"]) for d in docs})
        if len(months) >= 4:
            recent = months[-6:]
            steps = [b - a for a, b in zip(recent, recent[1:])]
            if len(steps) >= 3 and sum(1 for s in steps if s == 1) / len(steps) >= 0.7:
                lag = cur - months[-1]
                usual_day = int(statistics.median([int(d["date"][8:10]) for d in docs[-6:]]))      # jour habituel d'arrivee dans le mois
                if (lag >= 2 or (lag == 1 and today.day >= min(28, usual_day + 10))) and lag <= 3:
                    exp = months[-1] + 1
                    key = f"manquant|{last['issuer']}|{dtype}|{exp}"
                    if key not in ignored:
                        out.append({"key": key, "kind": "Document manquant", "title": label_, "doc_id": last["id"], "when": f"{exp // 12}-{exp % 12 + 1:02d}-01",
                                    "detail": f"aucun document reçu pour {exp % 12 + 1:02d}/{exp // 12} (dernier : {last['date'][8:]}/{last['date'][5:7]}/{last['date'][:4]})"})
    return sorted(out, key=lambda a: (a["kind"], a["when"]))


# ================================================================== 13.2 : DOUBLONS A QUATRE NIVEAUX (fichier, contenu, cle metier, texte, mise en page)
LEVELS = {"identique": 3, "tres_probable": 2, "possible": 1}
LEVEL_LABELS = {"identique": "Identique", "tres_probable": "Très probable", "possible": "Possible"}


def text_fingerprint(text):
    """Empreinte du contenu : texte normalise (sans accents, ponctuation ni espaces). '' si le texte est trop court pour etre significatif."""
    t = re.sub(r"[^a-z0-9]", "", fold(text or ""))
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:32] if len(t) >= 120 else ""


def _num_key(n):
    return re.sub(r"[^a-z0-9]", "", fold(str(n or "").translate(_DIGIT_FIX)))


def _number_conflict(a, b):
    """Deux numeros lisibles et differents (une seule lettre de difference, de meme longueur = erreur de lecture)."""
    a, b = _num_key(a), _num_key(b)
    if not a or not b or a == b:
        return False
    return not (len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 1)


def _g(r, k, default=""):
    try:
        v = r[k]
    except (KeyError, IndexError, TypeError):
        v = default
    return default if v is None else v


def pair_verdict(a, b):
    """Compare deux documents (lignes de base ou resultats d'analyse). Retourne (niveau, score, [raisons]) ou None.
    Niveaux : identique (fichier ou texte strictement identique), tres_probable, possible. Les montants et numeros contradictoires ecartent les copies
    (deux factures mensuelles d'un meme emetteur se ressemblent mais ne sont pas des doublons)."""
    sha_a, sha_b = _g(a, "sha256"), _g(b, "sha256")
    if sha_a and sha_a == sha_b:
        return "identique", 1.0, ["même fichier (empreinte SHA-256)"]
    fa, fb = _g(a, "fp_text"), _g(b, "fp_text")
    if fa and fa == fb:
        return "identique", 0.99, ["texte strictement identique (fichier réenregistré ou retéléchargé)"]
    ia, ib = fold(_g(a, "issuer")), fold(_g(b, "issuer"))
    same_issuer = bool(ia and ib and (ia == ib or ia[:6] == ib[:6]))
    amt_conf = _amount_conflict(_g(a, "amount"), _g(b, "amount"))
    num_conf = _number_conflict(_g(a, "number"), _g(b, "number"))
    na, nb = _num_key(_g(a, "number")), _num_key(_g(b, "number"))
    same_num = bool(na and na == nb and len(na) >= 4 and same_issuer)
    da, db_ = _g(a, "doc_date") or _g(a, "date"), _g(b, "doc_date") or _g(b, "date")
    date_conf = bool(da and db_ and str(da)[:10] != str(db_)[:10])
    pa, pb = _g(a, "fp_page") or _g(a, "page_hash"), _g(b, "fp_page") or _g(b, "page_hash")
    vis = hash_similarity(pa, pb) if (pa and pb) else 0.0
    n_a, n_b = _g(a, "pages", None), _g(b, "pages", None)
    same_pages = (n_a is None or n_b is None or n_a == n_b)
    if amt_conf:
        return ("possible", 0.5, ["même numéro, mais montants différents"]) if same_num else None
    if num_conf:
        return None                                                  # deux numeros differents : documents distincts (factures mensuelles)
    jt, jn = text_similarity(_g(a, "text"), _g(b, "text"))
    if same_num and not date_conf:
        return "tres_probable", 0.97, ["même émetteur et même numéro" + (" ; texte " + f"{jt:.0%} commun" if jt else "")]
    if jt >= 0.80 and jn >= 0.80 and not num_conf and not date_conf:
        return "tres_probable", round(min(jt, 1.0), 2), [f"texte {jt:.0%} commun et mêmes nombres" + (f" ; mise en page {vis:.0%} semblable" if vis >= 0.9 else "")]
    if vis >= 0.93 and same_pages and jt >= 0.5 and not num_conf and not date_conf:
        return "tres_probable", round(vis, 2), [f"même mise en page ({vis:.0%}) et texte {jt:.0%} commun"]
    if jt >= NEAR_TEXT and jn >= NEAR_NUMS and not num_conf:
        return "possible", round(min(jt, 1.0), 2), [f"texte {jt:.0%} commun" + (" ; dates différentes" if date_conf else "")]
    if vis >= 0.93 and same_pages and not num_conf and (jt >= 0.3 or not _g(a, "text") or not _g(b, "text")):
        return "possible", round(vis, 2), [f"même mise en page ({vis:.0%})"]
    if same_num:
        return "possible", 0.6, ["même numéro, dates différentes"]
    return None


@_ext
def find_existing(self, a):
    """Document deja archive qui correspond a un document en cours d'import (resultat d'analyse) : {'level','row','score','reasons'} ou None."""
    ids = set()
    rows = {}
    def add(sql, p=()):
        for r in self.conn.execute(sql, p):
            rows[r["id"]] = r
    cols = "id,title,issuer,doc_type,doc_date,amount,number,text,ocr_score,stored_path,imported_at,sha256,fp_text,fp_page,pages"
    if a.get("sha256"):
        add(f"SELECT {cols} FROM documents WHERE sha256=?", (a["sha256"],))
    fp = text_fingerprint(a.get("text", ""))
    if fp:
        add(f"SELECT {cols} FROM documents WHERE fp_text=?", (fp,))
    nk = _num_key(a.get("number"))
    if nk and len(nk) >= 4:
        add(f"SELECT {cols} FROM documents WHERE issuer<>'' AND replace(replace(lower(number),' ',''),'-','')=?", (nk,))
    if a.get("issuer"):
        add(f"SELECT {cols} FROM documents WHERE lower(issuer)=lower(?) ORDER BY imported_at DESC LIMIT 400", (a["issuer"],))
    elif a.get("doc_type"):
        add(f"SELECT {cols} FROM documents WHERE doc_type=? ORDER BY imported_at DESC LIMIT 300", (a["doc_type"],))
    if a.get("page_hash"):
        for r in self.conn.execute(f"SELECT {cols} FROM documents WHERE fp_page<>'' AND pages=? ORDER BY imported_at DESC LIMIT 600", (a.get("pages"),)):
            rows[r["id"]] = r
    probe = dict(a, fp_text=fp, fp_page=a.get("page_hash", ""))
    best = None
    for r in rows.values():
        v = pair_verdict(probe, r)
        if not v:
            continue
        lvl, score, reasons = v
        key = (LEVELS[lvl], score)
        if best is None or key > best[0]:
            best = (key, {"level": lvl, "row": r, "score": score, "sim": score, "reasons": reasons})
    return best[1] if best else None


@_ext
def ensure_fingerprints(self, with_pages=False, progress=None):
    """Calcule les empreintes manquantes des documents deja archives : contenu (depuis le texte) et, si with_pages, mise en page de la 1re page (depuis le PDF)."""
    n = 0
    rows = self.conn.execute("SELECT id, text, stored_path, fp_text, fp_page FROM documents").fetchall()
    for i, r in enumerate(rows):
        fp_t = r["fp_text"] if r["fp_text"] is not None else None
        upd = {}
        if fp_t is None:
            upd["fp_text"] = text_fingerprint(r["text"] or "")
        if with_pages and not r["fp_page"] and fitz is not None and r["stored_path"] and Path(r["stored_path"]).exists():
            try:
                d = fitz.open(r["stored_path"])
                try:
                    upd["fp_page"] = page_hash(d[0]) if len(d) else ""
                finally:
                    d.close()
            except Exception:
                upd["fp_page"] = ""
        if upd:
            self.conn.execute("UPDATE documents SET " + ",".join(f"{k}=?" for k in upd) + " WHERE id=?", (*upd.values(), r["id"])); n += 1
        if progress and i % 25 == 0:
            progress(int(i * 100 / max(1, len(rows))), f"{i + 1}/{len(rows)} documents")
    self.conn.commit()
    if n:
        log(f"Empreintes calculees : {n} document(s)" + (" (mise en page incluse)" if with_pages else ""))
    return n


@_ext
def duplicate_groups(self, progress=None):
    """Groupes de doublons avec niveau et raisons : [{'level','reasons','score','docs':[lignes, le meilleur scan en premier]}]. Les niveaux identique et tres probable
    forment des groupes (liens transitifs) ; les « possibles » restent des paires."""
    self.ensure_fingerprints()
    rows = self.conn.execute("SELECT id,title,issuer,doc_type,doc_date,amount,number,text,ocr_score,stored_path,imported_at,sha256,fp_text,fp_page,pages FROM documents WHERE length(COALESCE(text,''))>0 OR fp_page<>''").fetchall()
    byid = {r["id"]: r for r in rows}
    cand = set()
    def bucket(keyfn, cap=400):
        d = {}
        for r in rows:
            k = keyfn(r)
            if k:
                d.setdefault(k, []).append(r["id"])
        for ids in d.values():
            if 1 < len(ids) <= cap:
                for i in range(len(ids)):
                    for j in range(i + 1, len(ids)):
                        cand.add((ids[i], ids[j]))
    bucket(lambda r: r["fp_text"])
    bucket(lambda r: (fold(r["issuer"] or "")[:6], _num_key(r["number"])) if (r["issuer"] and len(_num_key(r["number"])) >= 4) else None)
    bucket(lambda r: (fold(r["issuer"] or "")[:8], r["doc_type"] or "") if r["issuer"] and len(r["text"] or "") > 80 else None)
    bucket(lambda r: ("d", fold(r["issuer"] or "")[:6], str(r["doc_date"] or "")[:10]) if r["issuer"] and r["doc_date"] and len(r["text"] or "") > 80 else None)     # gros emetteurs : meme jour
    bucket(lambda r: ("m", fold(r["issuer"] or "")[:6], re.sub(r"\D", "", r["amount"] or "")) if r["issuer"] and r["amount"] and len(r["text"] or "") > 80 else None)  # gros emetteurs : meme valeur
    for band in range(18):                                          # mise en page : 18 tranches de 14 bits, deux pages semblables (>= 93 %) partagent au moins une tranche
        bucket(lambda r, b=band: (band, r["fp_page"][b * 14:(b + 1) * 14]) if r["fp_page"] and len(r["fp_page"]) >= 252 else None, cap=60)
    pairs = []
    for k, (i, j) in enumerate(cand):
        v = pair_verdict(byid[i], byid[j])
        if v:
            pairs.append((i, j, v))
        if progress and k % 500 == 0:
            progress(int(k * 100 / max(1, len(cand))), f"{k}/{len(cand)} comparaisons")
    parent = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for i, j, (lvl, sc, rs) in pairs:
        if LEVELS[lvl] >= 2:
            parent[find(i)] = find(j)
    groups = {}
    for i, j, (lvl, sc, rs) in pairs:
        if LEVELS[lvl] >= 2:
            g = groups.setdefault(find(i), {"ids": set(), "level": lvl, "score": sc, "reasons": []})
            g["ids"].update((i, j))
            if LEVELS[lvl] > LEVELS[g["level"]]:
                g["level"] = lvl
            g["score"] = max(g["score"], sc)
            for r in rs:
                if r not in g["reasons"]:
                    g["reasons"].append(r)
    out = [{"level": g["level"], "score": g["score"], "reasons": g["reasons"][:3], "docs": sorted((byid[x] for x in g["ids"]), key=lambda r: (-(r["ocr_score"] or 0.0), r["imported_at"] or ""))} for g in groups.values()]
    for i, j, (lvl, sc, rs) in pairs:
        if lvl == "possible" and find(i) != find(j):
            out.append({"level": "possible", "score": sc, "reasons": rs, "docs": sorted((byid[i], byid[j]), key=lambda r: (-(r["ocr_score"] or 0.0), r["imported_at"] or ""))})
    return sorted(out, key=lambda g: (-LEVELS[g["level"]], -g["score"]))


# ================================================================== 13.5 : CLASSEMENT PAR ANNEE (migration des documents existants)
def _remove_empty_dirs(root, min_depth=1):
    """Supprime les dossiers vides sous root (du plus profond au plus haut) ; les dossiers a moins de min_depth niveaux sous root sont conserves."""
    n = 0
    root = Path(root)
    if not root.exists():
        return 0
    for d in sorted((p for p in root.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        try:
            if len(d.relative_to(root).parts) >= min_depth and not any(d.iterdir()):
                d.rmdir(); n += 1
        except OSError:
            pass
    return n


@_ext
def relocate_documents(self, ids=None, progress=None, journal=None, prefer=None):
    """Range les documents classes dans Rangement / Annee : deplace le fichier (et son original conserve), met la base a jour. ids=None : toute la bibliotheque.
    Retourne {'moved','already','missing','errors','empty_dirs'} ; journal (liste) recoit une ligne par document deplace pour pouvoir annuler."""
    q = "SELECT id, category, year, doc_type, issuer, text, fields_json, stored_path, original_path, ocr_path FROM documents WHERE status='classé'"
    rows = self.conn.execute(q).fetchall()
    if ids is not None:
        want = set(ids); rows = [r for r in rows if r["id"] in want]
    out = {"moved": 0, "already": 0, "missing": 0, "errors": 0, "empty_dirs": 0, "clients_lus": 0}
    known = None
    for k, r in enumerate(rows):
        try:
            src = Path(r["stored_path"] or "")
            if not r["stored_path"] or not src.exists():
                out["missing"] += 1; continue
            client = _doc_client(r)
            if is_payslip(r["doc_type"]) and not client and (r["text"] or "").strip():
                if known is None:
                    known = self.known_clients()
                try:
                    cls = find_clients(r["text"], known, issuer=r["issuer"] or "")
                except Exception:
                    cls = []
                if cls:
                    client = cls[0]["value"]
                    try:
                        fj = json.loads(r["fields_json"] or "{}")
                    except ValueError:
                        fj = {}
                    fj["client"] = client
                    self.conn.execute("UPDATE documents SET fields_json=? WHERE id=?", (json.dumps(fj, ensure_ascii=False), r["id"]))
                    out["clients_lus"] += 1
            target = year_dir(r["category"], r["year"], r["doc_type"], client, prefer)
            if os.path.normcase(str(src.parent.resolve())) == os.path.normcase(str(target.resolve())):
                out["already"] += 1; continue
            dest = safe_move(src, target / src.name)
            new_orig, new_ocr = r["original_path"] or "", r["ocr_path"] or ""
            if new_orig and Path(new_orig).exists():
                new_orig = str(safe_move(new_orig, orig_dest(dest)))
            if new_ocr and Path(new_ocr).exists() and Path(new_ocr).parent == src.parent:
                new_ocr = str(safe_move(new_ocr, dest.parent / Path(new_ocr).name))
            self.conn.execute("UPDATE documents SET stored_path=?, original_path=?, ocr_path=? WHERE id=?", (str(dest), new_orig, new_ocr, r["id"]))
            if journal is not None:
                journal.append((r["id"], r["stored_path"], str(dest), r["original_path"] or "", new_orig, r["ocr_path"] or "", new_ocr))
            out["moved"] += 1
            if out["moved"] % 50 == 0:
                self.conn.commit()
        except Exception:
            out["errors"] += 1; log_exception(f"Rangement par annee : document #{r['id']}")
        if progress and k % 10 == 0:
            progress(int(k * 100 / max(1, len(rows))), f"{k + 1}/{len(rows)} documents")
    self.conn.commit()
    if out["moved"]:
        out["empty_dirs"] = _remove_empty_dirs(DIRS["lib"], 2) + _remove_empty_dirs(DIRS["orig"], 2)
    return out


@_ext
def reorganize_by_year(self, progress=None):
    """Reorganise TOUTE la bibliotheque en Rangement / Annee (suppression des dossiers par mois et par emetteur). Sauvegarde de la base + journal CSV pour annuler."""
    import csv
    self.snapshot("rangement_par_annee")
    journal = []
    out = self.relocate_documents(None, progress, journal)
    if not journal:
        out["journal"] = ""
        log("Rangement par annee : rien a deplacer")
        return out
    DIRS["journaux"].mkdir(parents=True, exist_ok=True)
    jp = DIRS["journaux"] / f"rangement_par_annee_{datetime.now():%Y%m%d_%H%M%S}.csv"
    k_ = 1
    while jp.exists():
        jp = DIRS["journaux"] / f"rangement_par_annee_{datetime.now():%Y%m%d_%H%M%S}_{k_}.csv"; k_ += 1
    with open(jp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";"); w.writerow(["id", "ancien_fichier", "nouveau_fichier", "ancien_original", "nouvel_original", "ancien_ocr", "nouvel_ocr"]); w.writerows(journal)
    out["journal"] = str(jp)
    log(f"Rangement par annee : {out['moved']} deplace(s), {out['already']} deja bien rangé(s), {out['missing']} introuvable(s), {out['errors']} erreur(s), {out['empty_dirs']} dossier(s) vide(s) supprime(s) ; journal {jp}")
    return out


def last_reorganization_journal():
    try:
        return sorted(DIRS["journaux"].glob("rangement_par_annee_*.csv"), key=lambda p: (p.stat().st_mtime, p.name))[-1]
    except IndexError:
        return None


@_ext
def undo_reorganization(self, journal=None, progress=None):
    """Annule le dernier rangement par annee : remet chaque fichier a son ancien emplacement (d'apres le journal CSV)."""
    import csv
    jp = Path(journal) if journal else last_reorganization_journal()
    if not jp or not Path(jp).exists():
        raise RuntimeError("Aucun journal de rangement à annuler.")
    with open(jp, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    out = {"restored": 0, "missing": 0, "errors": 0}
    for k, r in enumerate(rows):
        try:
            cur = Path(r["nouveau_fichier"])
            if not cur.exists():
                out["missing"] += 1; continue
            back = safe_move(cur, r["ancien_fichier"])
            orig = r["ancien_original"]
            if orig and r["nouvel_original"] and Path(r["nouvel_original"]).exists():
                orig = str(safe_move(r["nouvel_original"], orig))
            ocr = r["ancien_ocr"]
            if ocr and r["nouvel_ocr"] and Path(r["nouvel_ocr"]).exists():
                ocr = str(safe_move(r["nouvel_ocr"], ocr))
            self.conn.execute("UPDATE documents SET stored_path=?, original_path=?, ocr_path=? WHERE id=?", (str(back), orig, ocr, int(r["id"])))
            out["restored"] += 1
        except Exception:
            out["errors"] += 1; log_exception("Annulation du rangement par annee")
        if progress and k % 10 == 0:
            progress(int(k * 100 / max(1, len(rows))), f"{k + 1}/{len(rows)}")
    self.conn.commit()
    _remove_empty_dirs(DIRS["lib"], 2); _remove_empty_dirs(DIRS["orig"], 2)
    return out


@_ext
def misplaced_count(self):
    """Nombre de documents classes dont le fichier n'est pas a sa place (Rangement / Annee ; fiches de paie : Rangement / Destinataire / Annee)."""
    n = 0
    for r in self.conn.execute("SELECT category, year, doc_type, fields_json, stored_path FROM documents WHERE status='classé'"):
        p = Path(r["stored_path"] or "")
        if r["stored_path"] and p.exists() and os.path.normcase(str(p.parent)) != os.path.normcase(str(year_dir(r["category"], r["year"], r["doc_type"], _doc_client(r)))):
            n += 1
    return n


# ================================================================== 13.10 : DESTINATAIRES (fusion des orthographes differentes)
def _edit1(a, b):
    """Vrai si a et b different d'au plus une lettre (substitution, ajout ou oubli)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    a, b = (a, b) if len(a) < len(b) else (b, a)
    return any(a == b[:i] + b[i + 1:] for i in range(len(b)))


def _similar_person(ka, kb):
    """Deux cles de personne (voir person_key) designent probablement la meme personne : memes mots, a une faute de frappe / de lecture pres (mots de 5 lettres ou plus).
    « Paul DUPONT » et « Pauline DUPONT » restent distincts."""
    if ka == kb:
        return True
    ta, tb = ka.split(), kb.split()
    if not ta or len(ta) != len(tb):
        return False
    libres = list(tb)
    for x in ta:
        hit = next((y for y in libres if x == y or (len(x) >= 5 and len(y) >= 5 and _edit1(x, y))), None)
        if hit is None:
            return False
        libres.remove(hit)
    return True


@_ext
def client_stats(self):
    """Destinataires / clients saisis : [{'value','key','docs','payslips','ids'}] (ordre alphabetique de la cle, les variantes voisines se suivent)."""
    st = {}
    for r in self.conn.execute("SELECT id, doc_type, fields_json FROM documents"):
        v = _doc_client(r)
        if not v:
            continue
        d = st.setdefault(v, {"value": v, "key": person_key(v), "docs": 0, "payslips": 0, "ids": []})
        d["docs"] += 1; d["payslips"] += 1 if is_payslip(r["doc_type"]) else 0; d["ids"].append(r["id"])
    return sorted(st.values(), key=lambda d: (d["key"], d["value"]))


@_ext
def client_suggestions(self):
    """Groupes de graphies proches d'un meme destinataire : [{'names': [(valeur, nb documents)...], 'canonical': valeur la plus frequente}] (au moins deux graphies)."""
    stats = self.client_stats()
    parent = list(range(len(stats)))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for i in range(len(stats)):
        for j in range(i + 1, len(stats)):
            if _similar_person(stats[i]["key"], stats[j]["key"]):
                parent[find(i)] = find(j)
    groups = {}
    for i, s in enumerate(stats):
        groups.setdefault(find(i), []).append(s)
    out = []
    for g in groups.values():
        if len(g) > 1:
            g = sorted(g, key=lambda s: (-s["docs"], s["value"]))
            out.append({"names": [(s["value"], s["docs"]) for s in g], "canonical": g[0]["value"]})
    return sorted(out, key=lambda x: x["canonical"].lower())


@_ext
def canonical_client(self, name):
    """Graphie retenue pour un destinataire : alias memorises (fusions passees), sinon graphie deja connue ayant la meme cle (casse, ordre, civilite)."""
    name = (name or "").strip()
    key = person_key(name)
    if not key:
        return name
    r = self.conn.execute("SELECT canonical FROM client_aliases WHERE alias_key=?", (key,)).fetchone()
    if r:
        return r[0]
    best = [s for s in self.client_stats() if s["key"] == key]
    if best:
        return max(best, key=lambda s: (s["docs"], s["value"] == name))["value"]
    return name


@_ext
def rename_client(self, olds, new, remember=True, progress=None):
    """Fusionne / renomme des destinataires : tous les documents dont le destinataire est dans olds recoivent le nom new ; les fiches de paie rejoignent le dossier de ce nom.
    remember : les anciennes graphies sont memorisees (les prochains documents recevront directement le bon nom). Retourne {'docs','moved','errors'}."""
    new = clean(new)
    if not new:
        raise ValueError("Le nom du destinataire est vide.")
    keys = {person_key(o) for o in olds} | {person_key(new)}
    ids = []
    for s in self.client_stats():
        if s["key"] in keys or s["value"] in set(olds):
            ids += s["ids"]
    self.snapshot("destinataires")
    for i in ids:
        r = self.conn.execute("SELECT fields_json FROM documents WHERE id=?", (i,)).fetchone()
        try:
            fj = json.loads(r[0] or "{}")
        except ValueError:
            fj = {}
        fj["client"] = new
        self.conn.execute("UPDATE documents SET fields_json=? WHERE id=?", (json.dumps(fj, ensure_ascii=False), i))
    if remember:
        for o in set(olds) | {new}:
            k = person_key(o)
            if k:
                self.conn.execute("INSERT OR REPLACE INTO client_aliases(alias_key, canonical) VALUES (?,?)", (k, new))
    self.conn.commit()
    rel = self.relocate_documents(ids, progress, prefer={person_key(new): new})
    self.log_action("destinataire", None, f"{len(ids)} document(s) : {', '.join(sorted(set(olds)))} -> {new}")
    log(f"Destinataires fusionnes : {sorted(set(olds))} -> {new} ({len(ids)} document(s), {rel['moved']} fichier(s) deplace(s))")
    return {"docs": len(ids), "moved": rel["moved"], "errors": rel["errors"]}
