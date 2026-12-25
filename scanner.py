# -*- coding: utf-8 -*-
"""Archiveo 9.2 - numerisation depuis une imprimante multifonction :
 - WIA (pilote Windows, USB ou reseau) : vitre, chargeur automatique (ADF), recto-verso, couleur / gris / noir et blanc, resolution, format ;
 - eSCL / AirScan (reseau, sans pilote) : detection automatique (zeroconf) ou adresse IP saisie ;
 - fenetre native du pilote WIA en secours."""
import io, re, ssl, time, socket, urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime
from PIL import Image
import core

log = core.log
WIA_FORMAT_PNG = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"
WIA_ERR = {0x80210003: "Le chargeur de documents est vide : placez les pages face visible dans le chargeur.",
           0x80210001: "Le scanner est occupé. Patientez quelques secondes puis réessayez.",
           0x80210006: "Le scanner est occupé. Patientez quelques secondes puis réessayez.",
           0x80210005: "Le scanner est hors ligne ou éteint.",
           0x80210015: "Aucun scanner n'est connecté.",
           0x80210002: "Bourrage papier dans le chargeur.",
           0x80210004: "Problème de papier (format ou alimentation).",
           0x80210007: "Le capot du scanner est ouvert.",
           0x8021000D: "L'appareil est verrouillé par une autre application."}
SOURCES = {"flatbed": "Vitre (une page à la fois)", "feeder": "Chargeur automatique (ADF)", "duplex": "Chargeur recto-verso"}
COLORS = {"color": "Couleur", "gray": "Niveaux de gris", "bw": "Noir et blanc"}
PAPERS = {"A4": (8.27, 11.69), "A5": (5.83, 8.27), "A3": (11.69, 16.54), "Lettre": (8.5, 11.0), "Légal": (8.5, 14.0), "Automatique": None, "Personnalisé": None}
INTENTS = {"mixed": ("Texte et images", "TextAndGraphic"), "text": ("Texte (document)", "Document"), "photo": ("Photo", "Photo")}


def compute_region(paper, custom_mm=None, area=None):
    """Zone a numeriser en pouces (x, y, largeur, hauteur) : saisie personnalisee (mm) ou cadre trace sur l'apercu ; None = tout."""
    if paper == "Personnalisé" and custom_mm:
        x, y, w, h = custom_mm
        if w > 5 and h > 5:
            return (x / 25.4, y / 25.4, w / 25.4, h / 25.4)
        return None
    size = PAPERS.get(paper)
    if size and area:
        x0, y0, x1, y1 = area
        if x1 - x0 > 0.02 and y1 - y0 > 0.02:
            return (x0 * size[0], y0 * size[1], (x1 - x0) * size[0], (y1 - y0) * size[1])
    return None


def is_blank_image(im):
    """Page blanche (verso vide) : tres peu d'encre apres neutralisation du fond."""
    try:
        import numpy as np
        g = im.convert("L")
        g.thumbnail((400, 400))
        a = np.asarray(g, dtype="float32")
        return float((a < np.median(a) - 45).mean()) < 0.0015
    except Exception:
        return False


def remove_blank_pages(images):
    keep = [im for im in images if not is_blank_image(im)]
    return keep if keep else images


class ScannerError(Exception):
    pass


def default_pdf_name():
    return f"Scan_{datetime.now():%Y-%m-%d_%H-%M-%S}.pdf"


# ------------------------------------------------------------------ WIA (pilote Windows)
def wia_available():
    try:
        import win32com.client, pythoncom  # noqa
        return True
    except Exception:
        return False


def _prop(props, pid, value=None):
    """Lit (value=None) ou ecrit une propriete WIA par son identifiant ; False / None si le pilote ne la gere pas."""
    try:
        for p in props:
            if int(p.PropertyID) == pid:
                if value is None:
                    return p.Value
                p.Value = value
                return True
    except Exception:
        pass
    return None if value is None else False


def _hresults(e):
    codes = set()
    try:
        if e.args and isinstance(e.args[0], int):
            codes.add(e.args[0] & 0xFFFFFFFF)
        if len(e.args) > 2 and e.args[2] and len(e.args[2]) > 5 and isinstance(e.args[2][5], int):
            codes.add(e.args[2][5] & 0xFFFFFFFF)
    except Exception:
        pass
    return codes


def _wia_message(e):
    for c in _hresults(e):
        if c in WIA_ERR:
            return WIA_ERR[c]
    return f"Erreur du scanner (WIA) : {e}"


def _set_frac(props, pid, frac):
    """Regle une propriete WIA a plage (luminosite, contraste, seuil) : frac 0..1 -> plage reelle du pilote."""
    try:
        for p in props:
            if int(p.PropertyID) == pid:
                try:
                    lo, hi = float(p.SubTypeMin), float(p.SubTypeMax)
                    if hi <= lo:
                        return False
                except Exception:
                    return False
                p.Value = int(round(lo + (hi - lo) * max(0.0, min(1.0, frac))))
                return True
    except Exception:
        pass
    return False


def list_wia_devices():
    try:
        import win32com.client as wc
    except Exception:
        return []
    out = []
    try:
        mgr = wc.Dispatch("WIA.DeviceManager")
        for i in range(1, int(mgr.DeviceInfos.Count) + 1):
            info = mgr.DeviceInfos.Item(i)
            if int(info.Type) == 1:   # scanner
                name = _prop(info.Properties, 7) or "Scanner"
                out.append({"kind": "wia", "id": str(info.DeviceID), "name": str(name)})
    except Exception as e:
        log(f"WIA : liste des scanners impossible : {e}", "WARNING")
    return out


def scan_wia(device_id, source="flatbed", color="color", dpi=300, paper="A4", on_page=None, status=None, max_pages=200, opts=None):
    """Numerise via WIA. Retourne la liste des images (PIL). Chargeur : toutes les pages jusqu'a ce qu'il soit vide."""
    try:
        import win32com.client as wc
    except Exception:
        raise ScannerError("Le composant Windows (pywin32) est absent : utilisez l'adresse réseau (eSCL) ou la fenêtre du pilote.")
    try:
        mgr = wc.Dispatch("WIA.DeviceManager")
        info = None
        for i in range(1, int(mgr.DeviceInfos.Count) + 1):
            if str(mgr.DeviceInfos.Item(i).DeviceID) == device_id:
                info = mgr.DeviceInfos.Item(i)
        if info is None:
            raise ScannerError("Scanner introuvable : est-il allumé et connecté ?")
        dev = info.Connect()
    except ScannerError:
        raise
    except Exception as e:
        raise ScannerError(_wia_message(e))
    feeder = source in ("feeder", "duplex")
    _prop(dev.Properties, 3088, (1 | (4 if source == "duplex" else 0)) if feeder else 2)   # Document Handling Select
    if feeder:
        _prop(dev.Properties, 3096, 1)   # une page par transfert ; on boucle jusqu'a chargeur vide
    item = dev.Items.Item(1)
    ip = item.Properties
    _prop(ip, 6146, {"color": 1, "gray": 2, "bw": 4}[color])        # intention
    _prop(ip, 6147, int(dpi)); _prop(ip, 6148, int(dpi))              # resolution
    _prop(ip, 4103, {"color": 3, "gray": 2, "bw": 0}[color])        # type de donnees
    opts = opts or {}
    size, region = PAPERS.get(paper), opts.get("region")
    if not feeder:
        if region:
            for pid, v in ((6149, int(region[0] * dpi)), (6150, int(region[1] * dpi)), (6151, int(region[2] * dpi)), (6152, int(region[3] * dpi))):
                _prop(ip, pid, v)
        elif size:
            for pid, v in ((6149, 0), (6150, 0), (6151, int(size[0] * dpi)), (6152, int(size[1] * dpi))):
                _prop(ip, pid, v)
    if opts.get("brightness"):
        _set_frac(ip, 6154, (opts["brightness"] + 100) / 200.0)
    if opts.get("contrast"):
        _set_frac(ip, 6155, (opts["contrast"] + 100) / 200.0)
    if opts.get("threshold") is not None and color == "bw":
        _set_frac(ip, 6159, opts["threshold"] / 100.0)
    images = []
    limit = (opts.get("max_pages") or max_pages) if feeder else 1
    while len(images) < limit:
        if status:
            status(f"Numérisation de la page {len(images) + 1}...")
        try:
            f = item.Transfer(WIA_FORMAT_PNG)
        except Exception as e:
            if feeder and images and 0x80210003 in _hresults(e):
                break
            raise ScannerError(_wia_message(e))
        im = Image.open(io.BytesIO(bytes(f.FileData.BinaryData)))
        im.load()
        images.append(im)
        if on_page:
            on_page(im)
    return images


def scan_wia_dialog():
    """Fenetre native du pilote (reglages du constructeur). Retourne une liste de 0 ou 1 image."""
    try:
        import win32com.client as wc
        dlg = wc.Dispatch("WIA.CommonDialog")
        f = dlg.ShowAcquireImage(1, 0, 2, WIA_FORMAT_PNG, True, True, False)
    except Exception as e:
        raise ScannerError(_wia_message(e))
    if f is None:
        return []
    im = Image.open(io.BytesIO(bytes(f.FileData.BinaryData)))
    im.load()
    return [im]


# ------------------------------------------------------------------ eSCL / AirScan (reseau)
def normalize_escl_base(text):
    t = (text or "").strip().strip('"').rstrip("/")
    if not t:
        raise ScannerError("Adresse vide.")
    if not re.match(r"^https?://", t, re.I):
        t = "http://" + t
    if not re.search(r"/escl$", t, re.I):
        t += "/eSCL"
    return t


def _http(url, method="GET", data=None, headers=None, timeout=30):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    ctx = ssl._create_unverified_context() if url.lower().startswith("https") else None   # scanners en https auto-signe
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, body
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        raise ScannerError(f"Scanner injoignable sur le réseau ({e}). Vérifiez l'adresse et que l'imprimante est allumée.")


def escl_capabilities(base):
    st, _, body = _http(base + "/ScannerCapabilities", timeout=10)
    if st != 200:
        raise ScannerError(f"Ce n'est pas un scanner eSCL / AirScan compatible (réponse {st}).")
    root = ET.fromstring(body)
    for el in root.iter():
        el.tag = el.tag.split("}")[-1]
    name = (root.findtext(".//MakeAndModel") or root.findtext(".//ModelName") or "Scanner réseau").strip()
    ranges = {}
    for nm in ("Brightness", "Contrast", "Threshold", "Sharpen"):
        el = root.find(f".//{nm}Support")
        if el is not None:
            try:
                ranges[nm] = (int(el.findtext("Min")), int(el.findtext("Max")), int(el.findtext("Normal") or 0))
            except (TypeError, ValueError):
                pass
    return {"name": name, "ranges": ranges, "platen": root.find(".//Platen") is not None, "adf": root.find(".//Adf") is not None,
            "duplex": root.find(".//AdfDuplexInputCaps") is not None,
            "resolutions": sorted({int(x.text) for x in root.iter("XResolution") if x.text and x.text.strip().isdigit()})}


def discover_escl(timeout=3.0):
    """Detecte les scanners AirScan / eSCL du reseau (mDNS) si le module zeroconf est present."""
    try:
        from zeroconf import Zeroconf, ServiceBrowser
    except Exception:
        return []
    found = {}

    class Listener:
        def add_service(self, zc, type_, name):
            try:
                info = zc.get_service_info(type_, name, timeout=2000)
                if not info:
                    return
                addrs = [a for a in info.parsed_addresses() if re.match(r"^\d+\.\d+\.\d+\.\d+$", a)] or info.parsed_addresses()
                if not addrs:
                    return
                host = addrs[0] if ":" not in addrs[0] else f"[{addrs[0]}]"
                props = {(k.decode() if isinstance(k, bytes) else k): (v.decode(errors="ignore") if isinstance(v, bytes) else v) for k, v in (info.properties or {}).items() if v}
                rs = (props.get("rs") or "eSCL").strip("/")
                scheme = "https" if "uscans" in type_ else "http"
                url = f"{scheme}://{host}:{info.port}/{rs}"
                found[url] = {"kind": "escl", "name": props.get("ty") or name.split(".")[0], "url": url}
            except Exception as e:
                log(f"eSCL : detection ignoree : {e}", "WARNING")

        def update_service(self, *a): pass
        def remove_service(self, *a): pass

    zc = Zeroconf()
    try:
        _ = [ServiceBrowser(zc, t, Listener()) for t in ("_uscan._tcp.local.", "_uscans._tcp.local.")]
        time.sleep(timeout)
    finally:
        zc.close()
    return list(found.values())


def scan_escl(base, source="flatbed", color="color", dpi=300, paper="A4", on_page=None, status=None, max_pages=200, opts=None):
    """Numerise via eSCL (HTTP). Chaque NextDocument renvoie une page (JPEG) ; 404 = plus de page."""
    src = "Platen" if source == "flatbed" else "Feeder"
    col = {"color": "RGB24", "gray": "Grayscale8", "bw": "BlackAndWhite1"}[color]
    duplex = '<scan:Duplex>true</scan:Duplex>' if source == "duplex" else ""
    opts = opts or {}
    size, reg = PAPERS.get(paper), opts.get("region")
    region = ""
    box = None
    if reg and source == "flatbed":
        box = tuple(int(round(v * 300)) for v in reg)
    elif size and source == "flatbed":
        box = (0, 0, int(size[0] * 300), int(size[1] * 300))
    if box:
        region = (f'<pwg:ScanRegions><pwg:ScanRegion><pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>'
                  f'<pwg:XOffset>{box[0]}</pwg:XOffset><pwg:YOffset>{box[1]}</pwg:YOffset><pwg:Width>{box[2]}</pwg:Width><pwg:Height>{box[3]}</pwg:Height>'
                  f'</pwg:ScanRegion></pwg:ScanRegions>')
    adj = ""
    wanted = {"Brightness": (opts.get("brightness") or 0, True), "Contrast": (opts.get("contrast") or 0, True),
              "Threshold": (opts.get("threshold"), False)}
    if any((v not in (0, None)) for v, _ in wanted.values()):
        try:
            rng = escl_capabilities(base).get("ranges", {})
        except Exception:
            rng = {}
        for nm, (v, signed) in wanted.items():
            if v in (0, None) or nm not in rng or (nm == "Threshold" and color != "bw"):
                continue
            lo, hi, _n = rng[nm]
            frac = (v + 100) / 200.0 if signed else v / 100.0
            adj += f"<scan:{nm}>{int(round(lo + (hi - lo) * max(0.0, min(1.0, frac))))}</scan:{nm}>"
    pages_xml = f"<scan:NumberOfPages>{int(opts['max_pages'])}</scan:NumberOfPages>" if opts.get("max_pages") and source != "flatbed" else ""
    intent = opts.get("intent") or "TextAndGraphic"
    xml = ('<?xml version="1.0" encoding="UTF-8"?>'
           '<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">'
           f'<pwg:Version>2.0</pwg:Version><scan:Intent>{intent}</scan:Intent><pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat>'
           f'<pwg:InputSource>{src}</pwg:InputSource><scan:ColorMode>{col}</scan:ColorMode>{duplex}{pages_xml}'
           f'<scan:XResolution>{int(dpi)}</scan:XResolution><scan:YResolution>{int(dpi)}</scan:YResolution>{adj}{region}</scan:ScanSettings>')
    if status:
        status("Envoi de la demande au scanner...")
    st, h, body = _http(base + "/ScanJobs", "POST", xml.encode("utf-8"), {"Content-Type": "text/xml"}, timeout=30)
    if st == 503:
        raise ScannerError("Le scanner est occupé ou son chargeur est vide. Réessayez dans un instant.")
    if st not in (200, 201) or not h.get("location"):
        raise ScannerError(f"Le scanner a refusé la demande (réponse {st}). Essayez un autre format, une autre résolution ou la fenêtre du pilote.")
    job = urllib.parse.urljoin(base + "/", h["location"]).rstrip("/")
    images, waited = [], 0
    try:
        while len(images) < (max_pages if source != "flatbed" else 1):
            if status:
                status(f"Numérisation de la page {len(images) + 1}...")
            st, _, data = _http(job + "/NextDocument", timeout=90)
            if st == 503:
                waited += 1
                if waited > 120:
                    raise ScannerError("Le scanner ne répond plus (délai dépassé).")
                time.sleep(1)
                continue
            waited = 0
            if st == 404:
                break
            if st != 200:
                raise ScannerError(f"Le scanner a renvoyé l'erreur {st}.")
            im = Image.open(io.BytesIO(data))
            im.load()
            images.append(im)
            if on_page:
                on_page(im)
    finally:
        try:
            _http(job, "DELETE", timeout=5)
        except Exception:
            pass
    if not images:
        raise ScannerError("Aucune page reçue : le chargeur est vide ou la vitre n'a rien numérisé.")
    return images


def scan_preview(dev, paper="A4", color="color", status=None, source="flatbed", dpi=100):
    """Apercu rapide de la vitre entiere (100 dpi) pour tracer la zone a numeriser, ou page d'essai du chargeur (calibrage)."""
    col = "gray" if color == "bw" else color
    fn = scan_wia if dev["kind"] == "wia" else scan_escl
    target = dev["id"] if dev["kind"] == "wia" else dev["url"]
    imgs = fn(target, source if source in ("flatbed", "feeder") else "feeder", col, dpi, paper, status=status, opts={} if source == "flatbed" else {"max_pages": 1}, max_pages=1)
    return imgs[0]


# ------------------------------------------------------------------ PDF
def images_to_pdf(images, path, dpi=300, quality=88):
    """Assemble les pages numerisees en un PDF (JPEG, ou PNG 1 bit pour le noir et blanc)."""
    doc = core.fitz.open()
    for im in images:
        buf = io.BytesIO()
        if im.mode == "1":
            im.save(buf, "PNG", optimize=True)
        else:
            (im if im.mode in ("L", "RGB") else im.convert("RGB")).save(buf, "JPEG", quality=int(quality), dpi=(dpi, dpi))
        pg = doc.new_page(width=im.width * 72.0 / dpi, height=im.height * 72.0 / dpi)
        pg.insert_image(pg.rect, stream=buf.getvalue())
    doc.save(str(path), deflate=True, garbage=3)
    doc.close()
    log(f"Numerisation : {len(images)} page(s) -> {path}")
    return str(path)


# ------------------------------------------------------------------ calibrage automatique (apercu ou page numerisee)
ALLOWED_DPI = (200, 300, 400, 600)


def _pick_dpi(need):
    """Plus petite resolution standard qui couvre le besoin (tolerance 15 %)."""
    for d in ALLOWED_DPI:
        if d >= need * 0.85:
            return d
    return ALLOWED_DPI[-1]


def analyze_scan(im, dpi=150):
    """Analyse un apercu ou une page numerisee et propose les reglages : zone du document, couleur, resolution utile, luminosite / contraste du scanner,
    type de document et retouche conseillee. Retourne {} si NumPy est absent. Rien n'est applique : l'utilisateur garde la main."""
    np = core.np
    if np is None or im is None:
        return {}
    rgb = im.convert("RGB")
    k = 1400.0 / max(rgb.size)
    if k < 1:
        rgb = rgb.resize((max(1, int(rgb.width * k)), max(1, int(rgb.height * k))))
    dpi_eff = float(dpi) * min(1.0, k)
    a = np.asarray(rgb, dtype=np.float32)
    g = a @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    H, W = g.shape
    out = {"notes": [], "flags": [], "area": None}
    # ---- zone du document : papier different du couvercle du scanner (sinon page entiere)
    bw_ = max(2, int(0.02 * min(H, W)))
    border = np.concatenate([g[:bw_].ravel(), g[-bw_:].ravel(), g[:, :bw_].ravel(), g[:, -bw_:].ravel()])
    lid = float(np.median(border))
    centre = g[int(H * 0.2):int(H * 0.8), int(W * 0.2):int(W * 0.8)]
    paper_lvl = float(np.percentile(centre, 80))
    box = None
    if abs(lid - paper_lvl) >= 14:
        sm = np.asarray(Image.fromarray(g.astype("uint8")).resize((max(1, W // 6), max(1, H // 6)), Image.BILINEAR), dtype=np.float32)
        mask = np.abs(sm - lid) > 0.45 * abs(paper_lvl - lid)
        rows, cols = np.where(mask.mean(axis=1) > 0.12)[0], np.where(mask.mean(axis=0) > 0.12)[0]
        if len(rows) and len(cols):
            y0, y1, x0, x1 = rows[0] / sm.shape[0], (rows[-1] + 1) / sm.shape[0], cols[0] / sm.shape[1], (cols[-1] + 1) / sm.shape[1]
            if 0.05 <= (x1 - x0) * (y1 - y0) <= 0.93:
                m_ = 0.012
                box = (max(0.0, x0 - m_), max(0.0, y0 - m_), min(1.0, x1 + m_), min(1.0, y1 + m_))
    out["area"] = box
    if box:
        out["notes"].append(f"Document plus petit que la vitre détecté : zone proposée ({(box[2] - box[0]) * 100:.0f} % × {(box[3] - box[1]) * 100:.0f} % de la vitre).")
    x0i, y0i, x1i, y1i = (int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H)) if box else (0, 0, W, H)
    reg, rreg = g[y0i:y1i, x0i:x1i], a[y0i:y1i, x0i:x1i]
    if reg.size < 1000:
        reg, rreg = g, a
    bg, ink = float(np.percentile(reg, 85)), float(np.percentile(reg, 2))
    contrast = bg - ink
    dark_frac = float((reg < bg - 60).mean())
    mid_frac = float(((reg > ink + 30) & (reg < bg - 60)).mean())
    paper_px = reg > bg - 25
    tint = float((rreg[..., 0] - rreg[..., 2])[paper_px].mean()) if paper_px.any() else 0.0
    paper_rgb = np.array([float(np.median(rreg[..., c][paper_px])) for c in range(3)]) if paper_px.any() else np.array([255.0, 255.0, 255.0])
    nrm = np.clip(rreg / np.maximum(paper_rgb, 1.0) * 255.0, 0, 255)        # balance des blancs : un papier jauni ne compte pas comme « couleur »
    mx, mn = nrm.max(axis=2), nrm.min(axis=2)
    sat = (mx - mn) / (mx + 1.0)
    colorful = float(((sat > 0.28) & (mx > 90)).mean())
    # ---- resolution utile : interligne -> taille des caracteres
    dpi_text, strength = None, 0.0
    inkm = reg < (bg - 50)
    if inkm.shape[0] > 60:
        prof = inkm.mean(axis=1).astype("float64")
        x = prof - prof.mean()
        if float((x ** 2).sum()) > 0:
            ac = np.correlate(x, x, "full")[len(x) - 1:]
            ac = ac / ac[0]
            lo, hi = max(3, int(0.07 * dpi_eff)), min(len(ac) - 1, int(0.5 * dpi_eff))
            if hi > lo + 2:
                pk = lo + int(np.argmax(ac[lo:hi]))
                strength = float(ac[pk])
                if strength > 0.12:
                    pitch_in = pk / dpi_eff
                    dpi_text = 58.0 / pitch_in
                    out["pitch_mm"] = round(pitch_in * 25.4, 1)
    faint = contrast < 100
    yellow = tint > 18 and bg < 232
    darkpaper = bg < 195
    dpi_rec = _pick_dpi(dpi_text) if dpi_text else 300
    if (faint or yellow or darkpaper) and dpi_rec < 400:
        dpi_rec = 400
    out["dpi"] = dpi_rec
    out["notes"].append(f"Résolution conseillée : {dpi_rec} dpi" + (f" (interligne mesuré {out['pitch_mm']} mm)" if "pitch_mm" in out else " (taille des caractères non mesurable)") + (" ; document dégradé : 400 dpi minimum." if (faint or yellow or darkpaper) else "."))
    # ---- couleur et type
    if colorful > 0.01:
        out["color"] = "color"; out["notes"].append(f"Couleur conservée : {colorful * 100:.1f} % de l'image est colorée (logo, tampon, photo).")
    else:
        out["color"] = "gray"; out["notes"].append("Niveaux de gris conseillés : texte sans couleur utile (meilleure lecture OCR, PDF plus léger).")
    out["intent"] = "photo" if (mid_frac > 0.25 or colorful > 0.25) else ("text" if (dark_frac > 0.003 and strength > 0.12) else "mixed")
    # ---- luminosite / contraste du scanner (échelle -100..100 du pilote)
    bright = int(max(0, min(45, round((228 - bg) / 255.0 * 100 * 0.8)))) if bg < 215 else 0
    contr = int(max(0, min(60, round((130 - contrast) * 0.8)))) if contrast < 130 else 0
    out["brightness"], out["contrast"] = bright, contr
    if bright or contr:
        out["notes"].append(f"Réglages du scanner : luminosité {bright:+d}, contraste {contr:+d} (fond mesuré {bg:.0f}/255, encre {ink:.0f}/255).")
    # ---- etat du document
    if yellow: out["flags"].append("jauni")
    if faint: out["flags"].append("pâle")
    if darkpaper: out["flags"].append("fond sombre")
    skew = 0.0
    try:
        skew = core.estimate_skew(reg)
    except Exception:
        pass
    if abs(skew) >= 0.5:
        out["flags"].append("penché")
    out["skew"] = round(float(skew), 2)
    if out["flags"]:
        out["notes"].append("État du papier : " + ", ".join(out["flags"]) + (f" (inclinaison {skew:+.1f}°, redressée par l'atelier)." if "penché" in out["flags"] else "."))
    if colorful > 0.01 and "jauni" not in out["flags"] and "pâle" not in out["flags"]:
        preset = "Couleur propre"
    elif out["intent"] == "photo":
        preset = "Photo de document (sans retouche forte)"
    elif yellow or darkpaper:
        preset = "Vieux document jauni"
    elif faint:
        preset = "Photocopie pâle"
    else:
        preset = "Automatique (recommandé)"
    out["preset"] = preset
    out["poor"] = bool(faint or yellow or darkpaper or abs(skew) >= 1.0)
    out["metrics"] = {"fond": round(bg), "encre": round(ink), "contraste": round(contrast), "teinte": round(tint, 1), "couleur": round(colorful, 3), "lignes": round(strength, 2)}
    return out


def describe_analysis(res):
    """Texte lisible des reglages proposes (affiche a l'utilisateur avant de numeriser)."""
    if not res:
        return "Analyse impossible (NumPy absent)."
    color = COLORS.get(res.get("color"), "")
    head = f"{color}, {res.get('dpi')} dpi, luminosité {res.get('brightness', 0):+d}, contraste {res.get('contrast', 0):+d}, retouche « {res.get('preset')} »"
    return head + "\n" + "\n".join("• " + n for n in res.get("notes", []))


# ------------------------------------------------------------------ qualite d'un PDF numerise deja importe (alerte « renumeriser ? »)
def pdf_scan_quality(path):
    """Qualite d'un PDF issu d'un scan : resolution effective, contraste, papier ; None si ce n'est pas un scan (PDF texte).
    Retourne {'eff_dpi','level' ('bon'/'moyen'/'faible'),'summary','lines','rescan':{color,dpi,brightness,contrast,intent}}."""
    fitz = core.fitz
    if fitz is None or core.np is None:
        return None
    doc = fitz.open(str(path))
    try:
        page = doc[0]
        infos = page.get_image_info() or []
        if not infos:
            return None
        big = max(infos, key=lambda i: i["width"] * i["height"])
        bb = fitz.Rect(big["bbox"])
        if bb.get_area() < 0.5 * page.rect.get_area():
            return None
        eff = int(round(big["width"] / (bb.width / 72.0))) if bb.width > 36 else None
        pix = page.get_pixmap(dpi=150, colorspace=fitz.csRGB, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    finally:
        doc.close()
    res = analyze_scan(img, 150)
    if not res:
        return None
    lines, bad = [], 0
    if eff and eff < 200:
        lines.append(f"résolution effective {eff} dpi (200 à 300 dpi sont recommandés)"); bad += 2
    elif eff and eff < 250:
        lines.append(f"résolution effective {eff} dpi (un peu juste pour les petits caractères)"); bad += 1
    if "pâle" in res["flags"]:
        lines.append("encre pâle, contraste faible"); bad += 1
    if "jauni" in res["flags"]:
        lines.append("papier jauni"); bad += 1
    if "fond sombre" in res["flags"]:
        lines.append("fond sombre"); bad += 1
    if "penché" in res["flags"]:
        lines.append(f"page penchée ({res['skew']:+.1f}°)")
        if abs(res["skew"]) >= 1.5:
            bad += 1
    level = "faible" if bad >= 2 else ("moyen" if bad == 1 else "bon")
    rescan = {"color": res["color"], "dpi": max(int(res["dpi"]), 300), "brightness": res["brightness"], "contrast": res["contrast"], "intent": res["intent"]}
    summary = ("Scan de qualité " + level + (" : " + ", ".join(lines) + "." if lines else ".") + (f" Une renumérisation en {COLORS.get(rescan['color'], '').lower()}, {rescan['dpi']} dpi (luminosité {rescan['brightness']:+d}, contraste {rescan['contrast']:+d}) lirait mieux ce document." if level != "bon" else ""))
    return {"eff_dpi": eff, "level": level, "summary": summary, "lines": lines, "rescan": rescan, "analysis": res}
