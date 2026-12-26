# -*- coding: utf-8 -*-
"""Archiveo 13.10 - interface : reconnaissance de style renforcee (90 %), vieux scans, conservation legale, mises a jour, OCR."""
import sys, os, re, shutil, datetime, json, threading, subprocess, time
from pathlib import Path
import core
import scanner
import phone
from core import (APP_NAME, APP_VERSION, FIELDS, FIELD_COLORS, LAYOUTS, DIRS, LOG_FILE, log, log_exception, fatal_box, resource_path, safe_name)


def _crash(exc_type, exc, tb):
    import traceback
    msg = "".join(traceback.format_exception(exc_type, exc, tb))
    log(f"ERREUR NON GEREE\n{msg}", "ERROR")
    fatal_box(APP_NAME, f"Une erreur est survenue.\nDetails dans :\n{LOG_FILE}\n\n{exc}")


sys.excepthook = _crash

try:
    from PySide6.QtCore import Qt, QThread, Signal, QRectF, QUrl, QSettings, QSize, QTimer, QObject
    from PySide6.QtGui import QIcon, QPixmap, QImage, QPainter, QColor, QPen, QBrush, QFont, QDesktopServices, QPainterPath
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QComboBox,
        QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem, QTextEdit, QFileDialog, QMessageBox, QInputDialog,
        QDialog, QFrame, QStackedWidget, QProgressBar, QGraphicsView, QGraphicsScene, QGraphicsRectItem,
        QGraphicsSimpleTextItem, QAbstractItemView, QHeaderView, QFormLayout, QScrollArea, QTabWidget, QCheckBox,
        QSlider, QSplitter, QSpinBox, QGraphicsPathItem, QMenu, QSystemTrayIcon)
except Exception:
    log_exception("Impossible de charger PySide6")
    fatal_box(APP_NAME, f"Le composant d'interface (PySide6) est introuvable.\nVoir le journal :\n{LOG_FILE}")
    sys.exit(1)

fitz = core.fitz
Database = core.Database
SOURCE_URL = "https://www.service-public.gouv.fr/particuliers/vosdroits/F19134"

THEMES = {
    "Turquoise": dict(bg="#eef3f6", panel="#ffffff", text="#1f2d3a", muted="#6b7c8a", accent="#0e8fa3", accent_text="#ffffff", side="#0e8fa3", side_text="#ffffff", border="#dbe4ea", input="#ffffff", quick="#7ccba8"),
    "Clair": dict(bg="#f5f7fb", panel="#ffffff", text="#1f2937", muted="#64748b", accent="#2563eb", accent_text="#ffffff", side="#1e3a8a", side_text="#ffffff", border="#d8e0ea", input="#ffffff", quick="#93c5fd"),
    "Sombre": dict(bg="#12161d", panel="#1a2029", text="#e8edf5", muted="#8d9bb0", accent="#1d8cff", accent_text="#ffffff", side="#0c1016", side_text="#e8edf5", border="#2c3542", input="#212936", quick="#2b5d9c"),
    "Bleu nuit": dict(bg="#0b1220", panel="#101a2c", text="#e6efff", muted="#8fa8c4", accent="#00b4d8", accent_text="#04121c", side="#070d18", side_text="#e6efff", border="#223049", input="#16233a", quick="#0e6f86"),
    "Forêt": dict(bg="#101a14", panel="#16221b", text="#e7f2e9", muted="#92ab9b", accent="#2f9e6d", accent_text="#ffffff", side="#0b130e", side_text="#e7f2e9", border="#2b3a30", input="#1d2a22", quick="#2a6e4f"),
}


def make_style(t):
    return f"""
    QMainWindow, QDialog {{ background:{t['bg']}; }}
    QWidget {{ color:{t['text']}; font-size:13px; }}
    QStackedWidget, QScrollArea, #page {{ background:{t['bg']}; }}
    QFrame#card {{ background:{t['panel']}; border:1px solid {t['border']}; border-radius:12px; }}
    QFrame#side {{ background:{t['side']}; }}
    QFrame#side QLabel {{ color:{t['side_text']}; background:transparent; }}
    QFrame#side QPushButton {{ background:transparent; color:{t['side_text']}; text-align:left; padding:10px 14px; border-radius:8px; border:none; }}
    QFrame#side QPushButton:hover {{ background:rgba(255,255,255,0.15); }}
    QFrame#side QPushButton:checked {{ background:rgba(255,255,255,0.92); color:{t['side']}; font-weight:600; }}
    QLabel#section {{ color:{t['side_text']}; font-size:11px; font-weight:700; }}
    QLabel#kpi {{ font-size:28px; font-weight:700; color:{t['accent']}; }}
    QLabel#muted {{ color:{t['muted']}; }}
    QLabel#warn {{ color:#d97706; font-weight:600; }}
    QLabel#h1 {{ font-size:22px; font-weight:700; }}
    QLabel#h2 {{ font-size:16px; font-weight:700; }}
    QLabel#step {{ font-size:18px; font-weight:700; color:{t['accent']}; }}
    QPushButton {{ background:{t['accent']}; color:{t['accent_text']}; border:none; border-radius:8px; padding:8px 16px; font-weight:600; }}
    QPushButton:disabled {{ background:{t['border']}; color:{t['muted']}; }}
    QPushButton#secondary {{ background:{t['input']}; color:{t['text']}; border:1px solid {t['border']}; }}
    QPushButton#quick {{ background:{t['quick']}; color:#10303a; min-height:54px; min-width:120px; }}
    QPushButton#danger {{ background:#dc2626; color:white; }}
    QPushButton#alert {{ background:#f59e0b; color:#1f1300; }}
    QLineEdit, QComboBox, QTextEdit, QListWidget, QTableWidget {{ background:{t['input']}; color:{t['text']}; border:1px solid {t['border']}; border-radius:8px; padding:6px; }}
    QTableWidget {{ gridline-color:{t['border']}; selection-background-color:{t['accent']}; selection-color:{t['accent_text']}; }}
    QHeaderView::section {{ background:{t['panel']}; color:{t['muted']}; border:none; padding:8px; font-weight:600; }}
    QListWidget::item:selected {{ background:{t['accent']}; color:{t['accent_text']}; }}
    QTabWidget::pane {{ border:1px solid {t['border']}; border-radius:8px; }}
    QTabBar::tab {{ background:{t['input']}; color:{t['muted']}; padding:8px 18px; border-top-left-radius:8px; border-top-right-radius:8px; }}
    QTabBar::tab:selected {{ background:{t['accent']}; color:{t['accent_text']}; }}
    QProgressBar {{ border:none; background:{t['border']}; border-radius:5px; max-height:10px; }}
    QProgressBar::chunk {{ background:{t['accent']}; border-radius:5px; }}
    QFrame#drop {{ border:2px dashed {t['border']}; border-radius:10px; background:{t['bg']}; }}
    """


def card():
    f = QFrame(); f.setObjectName("card"); return f


def fit_screen(w, width, height, minw=None, minh=None):
    """Taille souhaitee bornee a l'ecran disponible (portables 1366x768, mise a l'echelle Windows 125-150 % : sans cela, des champs et boutons sortent de l'ecran)."""
    try:
        scr = None
        try: scr = w.screen()
        except Exception: pass
        g = (scr or QApplication.primaryScreen()).availableGeometry()
        aw, ah = max(600, g.width() - 24), max(450, g.height() - 48)
    except Exception:
        aw, ah = width, height
    if minw is not None: w.setMinimumSize(min(minw, aw), min(minh, ah))
    w.resize(min(width, aw), min(height, ah))


def make_form():
    """Formulaire qui ne coupe plus les champs : les lignes trop larges passent sous leur libelle."""
    f = QFormLayout(); f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow); f.setRowWrapPolicy(QFormLayout.WrapLongRows); f.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return f


def label(text, name=None):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(True)
    return l


def open_path(p):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


def fr_date(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d/%m/%Y")
    except Exception:
        return iso or ""


STATUS_COLORS = {"Délai écoulé": "#ef4444", "Expire bientôt": "#f59e0b", "À conserver": "#22c55e", "Permanent": "#3b82f6", "À définir": "#94a3b8", "Variable": "#94a3b8"}


class BarChart(QWidget):
    def __init__(self):
        super().__init__(); self.items, self.color = [], QColor("#0e8fa3"); self.setMinimumHeight(190)

    def set_data(self, items, color):
        self.items, self.color = items, QColor(color); self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        if not self.items:
            p.setPen(QColor("#8d9bb0")); p.drawText(self.rect(), int(Qt.AlignCenter), "Aucun document classé pour le moment"); return
        mx = max(v for _, v in self.items) or 1
        w, h = self.width(), self.height() - 34
        bw = max(18, min(70, w // (len(self.items) * 2)))
        gap = (w - bw * len(self.items)) / (len(self.items) + 1)
        for i, (name, val) in enumerate(self.items):
            x = gap + i * (bw + gap); bh = (h - 18) * val / mx
            p.setBrush(QBrush(self.color)); p.setPen(Qt.NoPen); p.drawRoundedRect(QRectF(x, h - bh, bw, bh), 4, 4)
            p.setPen(self.palette().text().color())
            p.drawText(QRectF(x - 20, h - bh - 18, bw + 40, 16), int(Qt.AlignCenter), str(val))
            p.drawText(QRectF(x - gap / 2, h + 4, bw + gap, 28), int(Qt.AlignHCenter | Qt.AlignTop), name[:14])


class DropZone(QFrame):
    dropped = Signal(list); clicked = Signal()

    def __init__(self):
        super().__init__(); self.setObjectName("drop"); self.setAcceptDrops(True); self.setMinimumHeight(130)
        lay = QVBoxLayout(self)
        lay.addWidget(label("⬆", "kpi"), alignment=Qt.AlignCenter)
        lay.addWidget(label("Glissez des PDF, des e-mails (.eml, .msg) ou des dossiers ici, ou cliquez", "muted"), alignment=Qt.AlignCenter)

    def mousePressEvent(self, e): self.clicked.emit()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dropEvent(self, e):
        files = []
        for u in e.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.is_dir(): files += [str(x) for x in p.rglob("*") if x.suffix.lower() in (".pdf", ".eml", ".msg")]
            elif p.suffix.lower() in (".pdf", ".eml", ".msg"): files.append(str(p))
        if files: self.dropped.emit(files)


class ScanWorker(QThread):
    progress = Signal(int, str); done = Signal(list)

    def __init__(self, files, templates, issuers, origs=None, known=None, clients=None):
        super().__init__(); self.files, self.templates, self.issuers, self.origs, self.known, self.clients = files, templates, issuers, origs or {}, known or set(), clients or []

    def run(self):
        out = []
        for i, f in enumerate(self.files, 1):
            self.progress.emit(int((i - 1) * 100 / len(self.files)), f"Lecture et nettoyage ({i}/{len(self.files)}) : {Path(f).name}")
            try:
                if self.known:
                    h = core.sha256_file(self.origs.get(f) or f)
                    if h in self.known:                      # deja archive : inutile de lire (OCR) le document
                        out.append({"path": f, "original_name": Path(self.origs.get(f) or f).name, "sha256": h, "duplicate": True}); continue
                out.append(core.analyze_pdf(f, self.templates, known_issuers=self.issuers, orig_path=self.origs.get(f), known_clients=self.clients))
            except Exception as e:
                log_exception(f"Pre-scan {f}"); out.append({"path": f, "original_name": Path(f).name, "error": str(e)})
        self.progress.emit(100, "Terminé")
        self.done.emit(out)


class CheckWorker(QThread):
    done = Signal(object, str)

    def __init__(self, url):
        super().__init__(); self.url = url

    def run(self):
        try: self.done.emit(core.check_update(self.url), "")
        except Exception as e:
            log(f"Verification des mises a jour impossible : {e}", "WARNING"); self.done.emit(None, str(e))


class DiagWorker(QThread):
    done = Signal(list)

    def __init__(self, url):
        super().__init__(); self.url = url

    def run(self):
        try: self.done.emit(core.diagnose_update(self.url))
        except Exception as e: log_exception("Diagnostic des mises a jour"); self.done.emit([f"Diagnostic impossible : {e}"])


def friendly_update_error(err):
    e = str(err or "")
    if "404" in e: return "aucune mise à jour publiée à cette adresse (erreur 404) - voir le diagnostic"
    if "403" in e: return "GitHub refuse temporairement la requête (limite atteinte) - réessayez plus tard"
    return e


class DownloadWorker(QThread):
    progress = Signal(int); done = Signal(object, str)

    def __init__(self, info):
        super().__init__(); self.info = info

    def run(self):
        try: self.done.emit(str(core.download_update(self.info, self.progress.emit)), "")
        except Exception as e:
            log(f"Telechargement de la mise a jour impossible : {e}", "ERROR"); self.done.emit(None, str(e))


class OcrWorker(QThread):
    progress = Signal(int); done = Signal(bool, str)

    def run(self):
        try: core.download_ocr_data(self.progress.emit); self.done.emit(True, "")
        except Exception as e: self.done.emit(False, str(e))


class BatchRetouchWorker(QThread):
    """Retouche en lot : memes reglages pour tous les fichiers ; un echec n'arrete pas le lot."""
    progress = Signal(int, str); done = Signal(list)

    def __init__(self, files, p, dpi, quality, do_ocr):
        super().__init__(); self.a = (list(files), p, dpi, quality, do_ocr)

    def run(self):
        files, p, dpi, quality, do_ocr = self.a; n = len(files); out = []
        for i, f in enumerate(files):
            try:
                path = core.retouch_pdf(f, p, None, dpi, quality, do_ocr, lambda v, msg, i=i, f=f: self.progress.emit(int((i * 100 + v) / n), f"Fichier {i + 1}/{n} ({Path(f).name}) : {msg}"))
                out.append((f, path, ""))
            except Exception as e:
                log_exception(f"Retouche en lot : {f}"); out.append((f, None, str(e)))
        self.progress.emit(100, "Terminé"); self.done.emit(out)


class RetouchWorker(QThread):
    progress = Signal(int, str); done = Signal(object, str)

    def __init__(self, path, p, ov, dpi, quality, do_ocr):
        super().__init__(); self.a = (path, p, ov, dpi, quality, do_ocr)

    def run(self):
        try:
            path, p, ov, dpi, quality, do_ocr = self.a
            self.done.emit(core.retouch_pdf(path, p, ov, dpi, quality, do_ocr, lambda v, msg: self.progress.emit(v, msg)), "")
        except Exception as e:
            log_exception("Atelier scan"); self.done.emit(None, str(e))


class BackupWorker(QThread):
    progress = Signal(int, str); done = Signal(object, str)

    def __init__(self, dest, keep, password=None, mirror=None):
        super().__init__(); self.dest, self.keep, self.password, self.mirror = dest, keep, password, mirror

    def run(self):
        try:
            p, man = core.make_backup(self.dest, self.keep, lambda v, msg: self.progress.emit(v, msg), password=self.password, mirror_dir=self.mirror or None)
            self.done.emit(str(p) + ("\n" + man["miroir_erreur"] if man.get("miroir_erreur") else ""), "")
        except Exception as e:
            log_exception("Sauvegarde"); self.done.emit(None, str(e))


class RestoreWorker(QThread):
    progress = Signal(int, str); done = Signal(bool, str)

    def __init__(self, path):
        super().__init__(); self.path = path

    def run(self):
        try:
            core.restore_backup(self.path, lambda v, msg: self.progress.emit(v, msg)); self.done.emit(True, "")
        except Exception as e:
            log_exception("Restauration"); self.done.emit(False, str(e))


class AiWorker(QThread):
    done = Signal(bool, str)

    def run(self):
        core._AI["failed"] = False
        eng = core.get_ai_engine()
        self.done.emit(eng is not None, core._AI.get("error", ""))


class DiscoverWorker(QThread):
    done = Signal(list)

    def __init__(self, extra_urls):
        super().__init__(); self.extra = extra_urls

    def run(self):
        out, com = [], False
        try:
            import pythoncom
            pythoncom.CoInitialize(); com = True
        except Exception:
            pass
        try:
            out += scanner.list_wia_devices()
        except Exception:
            log_exception("Detection WIA")
        finally:
            if com: pythoncom.CoUninitialize()
        try:
            out += scanner.discover_escl(3.0)
        except Exception:
            log_exception("Detection eSCL")
        seen = {d.get("url") or d.get("id") for d in out}
        for u in self.extra:
            if u not in seen: out.append({"kind": "escl", "name": "Scanner réseau", "url": u})
        self.done.emit(out)


class ScannerWorker(QThread):
    page = Signal(object); status = Signal(str); done = Signal(bool, str)

    def __init__(self, dev, source, color, dpi, paper, opts=None, preview=False):
        super().__init__(); self.a = (dev, source, color, dpi, paper, opts or {}, preview)

    def run(self):
        dev, source, color, dpi, paper, opts, preview = self.a
        com = False
        try:
            if dev["kind"] == "wia":
                import pythoncom
                pythoncom.CoInitialize(); com = True
            if preview:
                self.page.emit(scanner.scan_preview(dev, paper, color, status=self.status.emit, source=source if opts.get("calibrate") else "flatbed", dpi=dpi))
            elif dev["kind"] == "wia":
                scanner.scan_wia(dev["id"], source, color, dpi, paper, on_page=self.page.emit, status=self.status.emit, opts=opts)
            else:
                scanner.scan_escl(dev["url"], source, color, dpi, paper, on_page=self.page.emit, status=self.status.emit, opts=opts)
            self.done.emit(True, "")
        except scanner.ScannerError as e:
            self.done.emit(False, str(e))
        except Exception as e:
            log_exception("Numerisation"); self.done.emit(False, f"Erreur inattendue : {e}")
        finally:
            if com: pythoncom.CoUninitialize()


class FinishWorker(QThread):
    """Apres la numerisation : pages blanches, retouche automatique, OCR (IA / Tesseract), PDF net + PDF brut conserve."""
    progress = Signal(int, str); done = Signal(object, object, str)

    def __init__(self, images, preset, do_ocr, engine, precision, dpi, quality, name, remove_blank):
        super().__init__(); self.a = (images, preset, do_ocr, engine, precision, dpi, quality, name, remove_blank)

    def run(self):
        images, preset, do_ocr, engine, precision, dpi, quality, name, remove_blank = self.a
        saved = (core.AI_MODE, core.AI_PRECISION); changed = False
        try:
            imgs = scanner.remove_blank_pages(list(images)) if remove_blank else list(images)
            raw = core.DIRS["tmp"] / f"{name}.pdf"
            self.progress.emit(2, "Assemblage du PDF brut...")
            scanner.images_to_pdf(imgs, raw, dpi, quality)
            params = None
            if preset is not None:
                params = dict(core.RETOUCH_DEFAULT, **preset)
                out = []
                for i, im in enumerate(imgs):
                    self.progress.emit(int(5 + 40 * i / max(1, len(imgs))), f"Retouche de la page {i + 1}/{len(imgs)}")
                    out.append(core.retouch_image(im, params))
                imgs = out
            processed = ""
            if params is not None or do_ocr:
                if do_ocr:
                    if engine != core.AI_MODE or precision != core.AI_PRECISION:
                        core.AI_MODE, core.AI_PRECISION = engine, precision; core.reset_ai(); changed = True
                path = core.DIRS["tmp"] / f"{name}_traite.pdf"
                bw = bool(params and params["mode"] in ("nb", "nb_seuil"))
                core.build_scan_pdf(imgs, path, dpi, quality, do_ocr, bw, lambda v, msg: self.progress.emit(int(45 + v * 0.55), msg))
                processed = str(path)
            self.done.emit(processed or str(raw), str(raw) if processed else "", "")
        except Exception as e:
            log_exception("Finalisation de la numerisation"); self.done.emit(None, None, str(e))
        finally:
            core.AI_MODE, core.AI_PRECISION = saved
            if changed: core.reset_ai()


class ZoneView(QGraphicsView):
    drawn = Signal(QRectF)

    def __init__(self, scene):
        super().__init__(scene); self.setRenderHint(QPainter.Antialiasing); self.start = self.rubber = None; self.setCursor(Qt.CrossCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.start = self.mapToScene(e.position().toPoint()); self.rubber = QGraphicsRectItem()
            self.rubber.setPen(QPen(QColor("#111"), 1.5, Qt.DashLine)); self.scene().addItem(self.rubber)

    def mouseMoveEvent(self, e):
        if self.rubber is not None: self.rubber.setRect(QRectF(self.start, self.mapToScene(e.position().toPoint())).normalized())

    def mouseReleaseEvent(self, e):
        if self.rubber is not None:
            r = self.rubber.rect(); self.scene().removeItem(self.rubber); self.rubber = None
            if r.width() > 8 and r.height() > 8: self.drawn.emit(r)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15; self.scale(f, f)
        else: super().wheelEvent(e)


class PageCanvas:
    def __init__(self, doc, page=0):
        self.doc, self.page = doc, 0
        self.scene = QGraphicsScene(); self.view = ZoneView(self.scene)
        self.show_page(page)

    def show_page(self, i):
        """Affiche la page i (efface les zones dessinees : l'appelant les retrace)."""
        i = max(0, min(int(i), len(self.doc) - 1))
        pix = self.doc[i].get_pixmap(dpi=110)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        self.W, self.H, self.page = pix.width, pix.height, i
        self.scene.clear(); self.scene.addPixmap(QPixmap.fromImage(img)); self.scene.setSceneRect(0, 0, self.W, self.H)

    def add_rect(self, field, text, n, dashed=False):
        x0, y0, x1, y1 = n
        col = QColor(FIELD_COLORS.get(field, "#f97316"))
        item = QGraphicsRectItem(QRectF(x0 * self.W, y0 * self.H, (x1 - x0) * self.W, (y1 - y0) * self.H))
        fill = QColor(col); fill.setAlpha(30 if dashed else 60)
        item.setPen(QPen(col, 2, Qt.DashLine if dashed else Qt.SolidLine)); item.setBrush(QBrush(fill))
        t = QGraphicsSimpleTextItem(text, item); t.setBrush(QBrush(col)); t.setPos(x0 * self.W + 3, y0 * self.H + 2)
        self.scene.addItem(item)
        return item

    def norm(self, r):
        return (r.x() / self.W, r.y() / self.H, r.right() / self.W, r.bottom() / self.H)

    def fit(self):
        self.view.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)


class PageBar(QWidget):
    """Navigation entre les pages du document pendant l'apprentissage d'un style."""
    changed = Signal(int)

    def __init__(self, n_pages):
        super().__init__(); self.n, self.i = max(1, n_pages), 0
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.b_prev = QPushButton("◀ Page précédente"); self.b_next = QPushButton("Page suivante ▶"); self.lbl = label("", "h2")
        self.cb_last = QCheckBox("Cette zone est toujours sur la dernière page")
        for b in (self.b_prev, self.b_next): b.setObjectName("secondary")
        self.b_prev.clicked.connect(lambda: self.go(self.i - 1)); self.b_next.clicked.connect(lambda: self.go(self.i + 1))
        lay.addWidget(self.b_prev); lay.addWidget(self.lbl, 1); lay.addWidget(self.cb_last); lay.addWidget(self.b_next)
        self.update_ui(); self.setVisible(self.n > 1)

    def go(self, i):
        i = max(0, min(self.n - 1, i))
        if i == self.i: return
        self.i = i; self.update_ui(); self.changed.emit(i)

    def update_ui(self):
        self.lbl.setText(f"Page {self.i + 1} / {self.n}"); self.b_prev.setEnabled(self.i > 0); self.b_next.setEnabled(self.i < self.n - 1)
        last = self.n > 1 and self.i == self.n - 1
        self.cb_last.setVisible(last); self.cb_last.setChecked(last)

    def page_value(self):
        """Valeur enregistree : -1 = derniere page du document, sinon index de la page."""
        return -1 if (self.n > 1 and self.i == self.n - 1 and self.cb_last.isChecked()) else self.i


def core_page_caption(p):
    return "dernière page" if p == -1 else f"page {p + 1}"


def page_caption(p):
    return "dernière page" if p == -1 else f"page {p + 1}"


def zones_to_dicts(doc, zones, labels=None, pages=None):
    out = []
    for field, n in zones.items():
        pg = (pages or {}).get(field, 0)
        page = doc[len(doc) - 1 if pg == -1 else min(max(pg, 0), len(doc) - 1)]
        d = dict(field=field, label=(labels or {}).get(field) or FIELDS.get(field, field), x0=n[0], y0=n[1], x1=n[2], y1=n[3], page=pg)
        if field == "logo":
            r = core.norm_rect(page, d); d["logo_hash"], d["logo_png"] = core.logo_hash(page, r), core.crop_png(page, r)
        out.append(d)
    return out


def style_signature_args(page, doc=None):
    """Empreintes enregistrees avec chaque nouveau style (mise en page + etiquettes fixes + pages suivantes)."""
    ph = core.page_hash(page)
    d = dict(page_hash=ph, label_sig=json.dumps(core.label_signature(page), ensure_ascii=False), sig_samples=1, page_hashes=json.dumps([ph]))
    if doc is not None and len(doc) > 1: d["pages_sig"] = core.pages_signature(doc)
    return d


class PdfPreview(QWidget):
    """Apercu permanent d'un PDF : pages, zoom, ajustement a la largeur."""
    pageChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc, self.page, self.zoom, self.path = None, 0, 1.0, ""
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.b_prev = QPushButton("◀"); self.b_next = QPushButton("▶"); self.b_out = QPushButton("−"); self.b_in = QPushButton("+"); self.b_fit = QPushButton("Ajuster")
        for b in (self.b_prev, self.b_next, self.b_out, self.b_in, self.b_fit): b.setObjectName("secondary"); b.setFixedHeight(30)
        for b in (self.b_prev, self.b_next, self.b_out, self.b_in): b.setFixedWidth(34)
        self.page_lbl = QLabel("Aucun aperçu"); self.page_lbl.setObjectName("muted")
        for w in (self.b_prev, self.page_lbl, self.b_next): bar.addWidget(w)
        bar.addStretch()
        for w in (self.b_out, self.b_in, self.b_fit): bar.addWidget(w)
        lay.addLayout(bar)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(False); self.scroll.setAlignment(Qt.AlignCenter)
        self.img = QLabel("Aucun aperçu disponible"); self.img.setAlignment(Qt.AlignCenter); self.scroll.setWidget(self.img)
        lay.addWidget(self.scroll, 1)
        self.b_prev.clicked.connect(lambda: self.goto(self.page - 1)); self.b_next.clicked.connect(lambda: self.goto(self.page + 1))
        self.b_in.clicked.connect(lambda: self.set_zoom(self.zoom * 1.25)); self.b_out.clicked.connect(lambda: self.set_zoom(self.zoom / 1.25)); self.b_fit.clicked.connect(lambda: self.set_zoom(1.0))
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.render)

    def load(self, path):
        self.clear()
        try:
            if path and Path(path).exists() and fitz is not None:
                self.doc = fitz.open(stream=Path(path).read_bytes(), filetype="pdf"); self.path = str(path); self.page, self.zoom = 0, 1.0   # lu en memoire : aucun verrou Windows sur le fichier
        except Exception:
            log_exception("Apercu PDF"); self.doc = None
        self.render()

    def clear(self):
        if self.doc is not None:
            try: self.doc.close()
            except Exception: pass
        self.doc, self.path = None, ""

    def goto(self, i):
        if self.doc is not None and 0 <= i < len(self.doc) and i != self.page:
            self.page = i; self.render(); self.pageChanged.emit(i)

    def set_zoom(self, z):
        self.zoom = max(0.3, min(4.0, z)); self.render()

    def resizeEvent(self, e):
        super().resizeEvent(e); self.timer.start(150)

    def render(self):
        if self.doc is None or len(self.doc) == 0:
            self.page_lbl.setText("Aucun aperçu"); self.img.setPixmap(QPixmap()); self.img.setText("Aucun aperçu disponible"); self.img.adjustSize(); return
        n = len(self.doc); pg = self.doc[self.page]
        self.page_lbl.setText(f"Page {self.page + 1} / {n}  ·  zoom {self.zoom:.0%}")
        self.b_prev.setEnabled(self.page > 0); self.b_next.setEnabled(self.page < n - 1)
        width = max(240, self.scroll.viewport().width() - 6)
        dpi = int(round(max(40, min(300, 72.0 * width / pg.rect.width * self.zoom))))   # PyMuPDF exige un entier
        pix = pg.get_pixmap(dpi=dpi)
        qi = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        self.img.setPixmap(QPixmap.fromImage(qi)); self.img.resize(qi.width(), qi.height())


class ComparePdfPreview(QWidget):
    """Apercu du PDF + (si disponible) de son original : Resultat / Original / Avant-Apres cote a cote (pages synchronisees)."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.mode = QComboBox(); self.mode.addItem("Version archivée (nettoyée)", 0); self.mode.addItem("Original (avant)", 1); self.mode.addItem("Avant / Après côte à côte", 2)
        self.mode.currentIndexChanged.connect(self.apply_mode); lay.addWidget(self.mode)
        self.stack = QStackedWidget(); lay.addWidget(self.stack, 1)
        self.p_after, self.p_before, self.c_before, self.c_after = PdfPreview(), PdfPreview(), PdfPreview(), PdfPreview()
        self.stack.addWidget(self.p_after); self.stack.addWidget(self.p_before)
        side = QWidget(); sl = QHBoxLayout(side); sl.setContentsMargins(0, 0, 0, 0)
        for title, w in (("Avant (original)", self.c_before), ("Après (résultat)", self.c_after)):
            col = QVBoxLayout(); col.addWidget(label(title, "h2")); col.addWidget(w, 1); sl.addLayout(col, 1)
        self.stack.addWidget(side)
        self.c_before.pageChanged.connect(self.c_after.goto); self.c_after.pageChanged.connect(self.c_before.goto)
        self.after_path = self.before_path = ""; self.loaded = set()

    def load(self, after_path, before_path=None):
        for w in (self.p_after, self.p_before, self.c_before, self.c_after): w.clear()
        self.loaded = set(); self.after_path = str(after_path or ""); self.before_path = str(before_path or "")
        has = bool(self.before_path) and self.before_path != self.after_path
        self.mode.setVisible(has); self.mode.blockSignals(True); self.mode.setCurrentIndex(0); self.mode.blockSignals(False)
        self.apply_mode(0)

    def apply_mode(self, _=None):
        i = self.mode.currentData() if self.mode.currentData() is not None else 0
        if self.before_path == self.after_path or not self.before_path: i = 0
        self.stack.setCurrentIndex(i)
        if i == 0 and 0 not in self.loaded: self.p_after.load(self.after_path); self.loaded.add(0)
        elif i == 1 and 1 not in self.loaded: self.p_before.load(self.before_path); self.loaded.add(1)
        elif i == 2 and 2 not in self.loaded: self.c_before.load(self.before_path); self.c_after.load(self.after_path); self.loaded.add(2)

    def clear(self):
        self.load("", None)


class SyncView(QGraphicsView):
    zoomed = Signal(float)

    def __init__(self):
        self._scene = QGraphicsScene()   # reference conservee : sinon Qt la detruit et scene() renvoie None
        super().__init__(self._scene); self.setRenderHint(QPainter.Antialiasing); self.setDragMode(QGraphicsView.ScrollHandDrag)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15; self.scale(f, f); self.zoomed.emit(f)
        else:
            super().wheelEvent(e)

    def show_image(self, img):
        sc = self._scene; sc.clear()
        pm = QPixmap.fromImage(pil_to_qimage(img)); sc.addPixmap(pm); sc.setSceneRect(0, 0, pm.width(), pm.height())

    def fit(self):
        if not self._scene.sceneRect().isEmpty(): self.fitInView(self._scene.sceneRect(), Qt.KeepAspectRatio)


class CompareView(QWidget):
    """Deux apercus cote a cote (avant / apres) : defilement et zoom (Ctrl + molette) synchronises."""

    def __init__(self, left_title="Avant", right_title="Après"):
        super().__init__()
        self._busy = False
        row = QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0)
        self.titles = []
        self.va, self.vb = SyncView(), SyncView()
        for title, v in ((left_title, self.va), (right_title, self.vb)):
            col = QVBoxLayout(); t = label(title, "h2"); self.titles.append(t); col.addWidget(t); col.addWidget(v, 1); row.addLayout(col, 1)
        for src, dst in ((self.va, self.vb), (self.vb, self.va)):
            src.horizontalScrollBar().valueChanged.connect(lambda _=0, s=src, d=dst: self._sync(s, d, True))
            src.verticalScrollBar().valueChanged.connect(lambda _=0, s=src, d=dst: self._sync(s, d, False))
            src.zoomed.connect(lambda f, d=dst: d.scale(f, f))

    def _sync(self, src, dst, horizontal):
        if self._busy: return
        self._busy = True
        try:
            sb = src.horizontalScrollBar() if horizontal else src.verticalScrollBar()
            db = dst.horizontalScrollBar() if horizontal else dst.verticalScrollBar()
            rng = sb.maximum() - sb.minimum()
            frac = (sb.value() - sb.minimum()) / rng if rng else 0.0
            db.setValue(db.minimum() + int((db.maximum() - db.minimum()) * frac))
        finally:
            self._busy = False

    def set_titles(self, left, right):
        self.titles[0].setText(left); self.titles[1].setText(right)

    def set_images(self, before, after, fit=True):
        self.va.show_image(before); self.vb.show_image(after)
        if fit: self.fit()

    def fit(self):
        self.va.fit(); self.vb.fit()


STAGE1_KEYS = ("mode", "brightness", "contrast", "gamma", "auto_levels", "background", "bg_strength", "deskew", "angle", "rotate", "remove_borders")


def pil_to_qimage(img):
    if img.mode != "L":
        img = img.convert("RGB")
    data = img.tobytes()   # garder la reference : QImage ne copie pas les donnees
    if img.mode == "L":
        qi = QImage(data, img.width, img.height, img.width, QImage.Format_Grayscale8)
    else:
        qi = QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888)
    return qi.copy()


class ScanStudio(QDialog):
    """Atelier scan : contraste, luminosite, fond, redressement, rotation, recadrage, noir et blanc... avec apercu en direct."""
    SKIP = 2
    RAW = 3

    def __init__(self, parent, pdf_path, import_mode=False, batch=None):
        super().__init__(parent)
        self.batch = [str(x) for x in batch] if batch else None; self.batch_results = []
        self.setWindowTitle(f"Atelier scan - retouche en lot ({len(self.batch)} fichiers)" if self.batch else f"Atelier scan - {Path(pdf_path).name}"); fit_screen(self, 1440, 900)
        self.src_path, self.result_path, self.import_mode = str(pdf_path), "", import_mode
        self.doc = fitz.open(self.src_path); self.n = len(self.doc); self.page = 0
        self.overrides, self.base_cache, self.s1_cache = {}, {}, {}
        self.p = dict(core.RETOUCH_DEFAULT); self.sliders = {}; self.need_fit = True; self.busy = False
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.render)
        outer = QHBoxLayout(self)
        # ---- gauche : apercu
        left = QVBoxLayout()
        bar = QHBoxLayout()
        self.b_prev = QPushButton("◀"); self.b_next = QPushButton("▶"); self.page_lbl = label("", "muted")
        for b in (self.b_prev, self.b_next): b.setObjectName("secondary"); b.setFixedWidth(40)
        self.b_prev.clicked.connect(lambda: self.goto(self.page - 1)); self.b_next.clicked.connect(lambda: self.goto(self.page + 1))
        self.cb_orig = QCheckBox("Voir l'original"); self.cb_final = QCheckBox("Voir le résultat recadré"); self.cb_final.setChecked(True)
        self.cb_cmp = QCheckBox("Avant / Après côte à côte"); self.cb_cmp.setChecked(str(QSettings(str(DIRS["config"] / "archiveo.ini"), QSettings.IniFormat).value("studio_compare", "true")).lower() == "true")
        for cb in (self.cb_orig, self.cb_final, self.cb_cmp): cb.toggled.connect(self.schedule)
        b_fit = QPushButton("Ajuster"); b_fit.setObjectName("secondary"); b_fit.clicked.connect(self.fit)
        for w in (self.b_prev, self.page_lbl, self.b_next): bar.addWidget(w)
        bar.addStretch(); bar.addWidget(self.cb_cmp); bar.addWidget(self.cb_orig); bar.addWidget(self.cb_final); bar.addWidget(b_fit)
        if self.batch:
            fb = QHBoxLayout(); fb.addWidget(label(f"Retouche en lot : {len(self.batch)} fichier(s). Vos réglages s'appliquent à tous. Aperçu sur :", "step"))
            self.file_box = QComboBox()
            for f_ in self.batch: self.file_box.addItem(Path(f_).name, f_)
            self.file_box.activated.connect(self.switch_preview); fb.addWidget(self.file_box, 1); left.addLayout(fb)
        left.addLayout(bar)
        self.scene = QGraphicsScene(); self.view = ZoneView(self.scene); self.view.drawn.connect(self.on_crop_drawn)
        self.compare = CompareView("Avant (original)", "Après (retouché)")
        self.stack = QStackedWidget(); self.stack.addWidget(self.view); self.stack.addWidget(self.compare); left.addWidget(self.stack, 1)
        self.hint = label("Avant / Après : défilement et zoom (Ctrl + molette) synchronisés. Pour recadrer : décochez « Avant / Après » et « Voir le résultat recadré », puis tracez un cadre à la souris.", "muted")
        left.addWidget(self.hint)
        outer.addLayout(left, 5)
        # ---- droite : reglages
        body = QWidget(); r = QVBoxLayout(body)
        pr = QHBoxLayout(); self.preset_box = QComboBox(); self.fill_presets()
        self.preset_box.activated.connect(self.apply_preset)
        b_save = QPushButton("Enregistrer"); b_save.setObjectName("secondary"); b_save.clicked.connect(self.save_preset)
        b_del = QPushButton("Suppr."); b_del.setObjectName("secondary"); b_del.clicked.connect(self.delete_preset)
        pr.addWidget(label("Préréglage", "muted")); pr.addWidget(self.preset_box, 1); pr.addWidget(b_save); pr.addWidget(b_del); r.addLayout(pr)
        b_auto = QPushButton("✨ Réglage automatique de cette page"); b_auto.clicked.connect(self.auto_adjust); r.addWidget(b_auto)
        r.addWidget(label("Image", "h2"))
        self.mode_box = QComboBox()
        for k, v in (("gris", "Niveaux de gris (recommandé)"), ("couleur", "Couleur"), ("nb", "Noir et blanc adaptatif"), ("nb_seuil", "Noir et blanc à seuil fixe")): self.mode_box.addItem(v, k)
        self.mode_box.currentIndexChanged.connect(self.schedule); r.addWidget(self.mode_box)
        r.addLayout(self.slider("brightness", "Luminosité", -100, 100, 0))
        r.addLayout(self.slider("contrast", "Contraste", -100, 100, 0))
        r.addLayout(self.slider("gamma", "Gamma (éclaircir les gris)", 50, 200, 100, div=100))
        r.addLayout(self.slider("bw_threshold", "Seuil du noir (mode à seuil fixe)", 60, 230, 150))
        r.addLayout(self.slider("sharpen", "Netteté", 0, 100, 0))
        r.addLayout(self.slider("denoise", "Réduction du bruit (0 à 3)", 0, 3, 0))
        self.cb_levels = self.check("Niveaux automatiques (étire le contraste)", True, r)
        self.cb_bg = self.check("Uniformiser le fond (jaunissement, taches)", True, r)
        r.addLayout(self.slider("bg_strength", "Force de l'uniformisation du fond", 0, 100, 100))
        r.addWidget(label("Page", "h2"))
        self.cb_deskew = self.check("Redresser automatiquement", True, r)
        r.addLayout(self.slider("angle", "Inclinaison manuelle (°)", -100, 100, 0, div=10))
        self.sliders["angle"][0].valueChanged.connect(self.on_angle)
        rr = QHBoxLayout()
        b_l = QPushButton("⟲ 90°"); b_r = QPushButton("⟳ 90°")
        for b, d in ((b_l, -90), (b_r, 90)): b.setObjectName("secondary"); b.clicked.connect(lambda _=False, d=d: self.rotate(d)); rr.addWidget(b)
        r.addLayout(rr)
        self.cb_all = QCheckBox("Rotation et inclinaison : appliquer à toutes les pages"); self.cb_all.setChecked(True); r.addWidget(self.cb_all)
        self.cb_borders = self.check("Effacer les bords noirs du scanner", True, r)
        self.cb_autocrop = self.check("Recadrage automatique sur le contenu", False, r)
        r.addLayout(self.slider("crop_margin", "Marge du recadrage automatique (%)", 0, 10, 1))
        cr = QHBoxLayout()
        b_c0 = QPushButton("Effacer le cadre"); b_c1 = QPushButton("Cadre → toutes les pages")
        for b in (b_c0, b_c1): b.setObjectName("secondary")
        b_c0.clicked.connect(self.clear_crop); b_c1.clicked.connect(self.crop_all); cr.addWidget(b_c0); cr.addWidget(b_c1); r.addLayout(cr)
        r.addWidget(label("Sortie", "h2"))
        self.dpi_box = QComboBox()
        for d in (200, 300, 400): self.dpi_box.addItem(f"{d} dpi", d)
        self.dpi_box.setCurrentIndex(1)
        r.addWidget(self.dpi_box)
        r.addLayout(self.slider("quality", "Qualité de l'image (JPEG)", 60, 95, 85))
        self.cb_ocr = QCheckBox("Lire le texte (OCR) et rendre le PDF consultable"); self.cb_ocr.setChecked(True); r.addWidget(self.cb_ocr)
        eng = "IA (RapidOCR)" if core.AI_MODE != "tesseract" and core.ai_installed() else ("Tesseract" if core.OCR_READY else "aucun moteur installé")
        r.addWidget(label(f"Moteur OCR : {eng}", "muted"))
        r.addStretch()
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(body); sc.setFrameShape(QFrame.NoFrame); sc.setMinimumWidth(430)
        col = QVBoxLayout(); col.addWidget(sc, 1)
        self.bar = QProgressBar(); self.bar.setVisible(False); self.status = label("", "muted"); col.addWidget(self.status); col.addWidget(self.bar)
        bt = QHBoxLayout()
        self.b_apply = QPushButton(f"✔ Appliquer à tous les fichiers ({len(self.batch)})" if self.batch else "✔ Appliquer et utiliser"); self.b_apply.clicked.connect(self.apply)
        bt.addWidget(self.b_apply)
        if import_mode:
            b1 = QPushButton("Importer tout sans retouche" if self.batch else "Importer sans retouche"); b1.setObjectName("secondary"); b1.clicked.connect(lambda: self.done(self.RAW if self.batch else 0))
            b2 = QPushButton("Annuler l'import" if self.batch else "Ignorer ce fichier"); b2.setObjectName("secondary"); b2.clicked.connect(lambda: self.done(self.SKIP))
            bt.addWidget(b1); bt.addWidget(b2)
        else:
            b1 = QPushButton("Annuler"); b1.setObjectName("secondary"); b1.clicked.connect(self.reject); bt.addWidget(b1)
        col.addLayout(bt); outer.addLayout(col, 3)
        if core.np is None:
            self.status.setText("NumPy est absent : les réglages d'image sont désactivés.")
        self.goto(0)

    # ----- construction
    def slider(self, key, text, lo, hi, val, div=1):
        row = QHBoxLayout(); lab = QLabel(text); s = QSlider(Qt.Horizontal); s.setRange(lo, hi); s.setValue(int(val)); v = QLabel(f"{val / div:g}"); v.setMinimumWidth(44)
        def ch(x): v.setText(f"{x / div:g}"); self.schedule()
        s.valueChanged.connect(ch); row.addWidget(lab, 3); row.addWidget(s, 4); row.addWidget(v)
        self.sliders[key] = (s, div, v); return row

    def check(self, text, val, lay):
        cb = QCheckBox(text); cb.setChecked(val); cb.toggled.connect(self.schedule); lay.addWidget(cb); return cb

    def val(self, key):
        s, div, _ = self.sliders[key]; return s.value() / div

    def set_val(self, key, x):
        s, div, v = self.sliders[key]; s.blockSignals(True); s.setValue(int(round(x * div))); s.blockSignals(False); v.setText(f"{x:g}")

    # ----- parametres
    def params(self):
        p = dict(self.p)
        p.update(mode=self.mode_box.currentData(), brightness=self.val("brightness"), contrast=self.val("contrast"), gamma=self.val("gamma"),
                 bw_threshold=self.val("bw_threshold"), sharpen=self.val("sharpen"), denoise=int(self.val("denoise")), auto_levels=self.cb_levels.isChecked(),
                 background=self.cb_bg.isChecked(), bg_strength=self.val("bg_strength"), deskew=self.cb_deskew.isChecked(),
                 remove_borders=self.cb_borders.isChecked(), autocrop=self.cb_autocrop.isChecked(), crop_margin=self.val("crop_margin"))
        p["angle"] = self.p.get("angle", 0.0); p["rotate"] = self.p.get("rotate", 0)
        return p

    def apply_params(self, p):
        p = dict(core.RETOUCH_DEFAULT, **p)
        self.mode_box.blockSignals(True); self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(p["mode"]))); self.mode_box.blockSignals(False)
        for k in ("brightness", "contrast", "gamma", "bw_threshold", "sharpen", "denoise", "bg_strength", "crop_margin"): self.set_val(k, p[k])
        for cb, k in ((self.cb_levels, "auto_levels"), (self.cb_bg, "background"), (self.cb_deskew, "deskew"), (self.cb_borders, "remove_borders"), (self.cb_autocrop, "autocrop")):
            cb.blockSignals(True); cb.setChecked(bool(p[k])); cb.blockSignals(False)
        self.schedule()

    def eff(self, key):
        return self.overrides.get(self.page, {}).get(key, self.p.get(key, 0))

    def sync_angle(self):
        self.set_val("angle", float(self.eff("angle")))

    # ----- presets
    def fill_presets(self):
        self.preset_box.clear()
        for k in core.RETOUCH_PRESETS: self.preset_box.addItem(k, ("b", k))
        for k in core.load_user_presets(): self.preset_box.addItem("★ " + k, ("u", k))

    def apply_preset(self, i):
        kind, name = self.preset_box.itemData(i)
        self.apply_params(core.RETOUCH_PRESETS[name] if kind == "b" else core.load_user_presets().get(name, {}))

    def save_preset(self):
        n, ok = QInputDialog.getText(self, "Enregistrer le préréglage", "Nom du préréglage :")
        if ok and n.strip(): core.save_user_preset(n.strip(), self.params()); self.fill_presets(); self.preset_box.setCurrentIndex(self.preset_box.count() - 1)

    def delete_preset(self):
        kind, name = self.preset_box.currentData()
        if kind == "u": core.delete_user_preset(name); self.fill_presets()

    def auto_adjust(self):
        try:
            p = core.auto_params(self.get_base(self.page, False)); p["mode"] = self.mode_box.currentData()
            self.apply_params(p)
        except Exception:
            log_exception("Reglage automatique")

    # ----- pages
    def goto(self, i):
        if 0 <= i < self.n:
            self.page = i; self.need_fit = True; self.sync_angle(); self.schedule()

    def rotate(self, d):
        new = (int(self.eff("rotate")) + d) % 360
        if self.cb_all.isChecked():
            self.p["rotate"] = new
            for ov in self.overrides.values(): ov.pop("rotate", None); ov.pop("crop", None)
        else:
            ov = self.overrides.setdefault(self.page, {}); ov["rotate"] = new; ov.pop("crop", None)
        self.need_fit = True; self.schedule()

    def on_angle(self, x):
        a = x / 10.0
        if self.cb_all.isChecked():
            self.p["angle"] = a
            for o in self.overrides.values(): o.pop("angle", None)
        else:
            self.overrides.setdefault(self.page, {})["angle"] = a

    # ----- recadrage
    def on_crop_drawn(self, r):
        if self.cb_final.isChecked() or self.cb_orig.isChecked() or self.cb_cmp.isChecked():
            self.status.setText("Décochez « Avant / Après », « Voir l'original » et « Voir le résultat recadré » pour tracer le cadre."); return
        W, H = self.scene.sceneRect().width(), self.scene.sceneRect().height()
        box = (max(0.0, r.left() / W), max(0.0, r.top() / H), min(1.0, r.right() / W), min(1.0, r.bottom() / H))
        self.overrides.setdefault(self.page, {})["crop"] = box; self.cb_autocrop.setChecked(False); self.schedule()

    def clear_crop(self):
        self.overrides.setdefault(self.page, {}).pop("crop", None); self.p["crop"] = None
        for ov in self.overrides.values(): ov.pop("crop", None)
        self.schedule()

    def crop_all(self):
        c = self.overrides.get(self.page, {}).get("crop")
        if c:
            self.p["crop"] = c
            for ov in self.overrides.values(): ov.pop("crop", None)
            self.schedule()

    # ----- apercu
    def get_base(self, page, color):
        key = (page, color)
        if key not in self.base_cache:
            r = self.doc[page].rect
            self.base_cache[key] = core.render_page_img(self.doc[page], 1500.0 * 72.0 / max(r.width, r.height), color)
        return self.base_cache[key]

    def schedule(self, *_):
        if hasattr(self, "timer"): self.timer.start(140)

    def fit(self):
        if self.cb_cmp.isChecked(): self.compare.fit()
        else: self.view.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)

    def showEvent(self, e):
        super().showEvent(e); self.fit()

    def render(self):
        if self.busy: return
        self.page_lbl.setText(f"Page {self.page + 1} / {self.n}")
        self.b_prev.setEnabled(self.page > 0); self.b_next.setEnabled(self.page < self.n - 1)
        try:
            p = self.params(); ov = dict(self.overrides.get(self.page, {}))
            color = p["mode"] == "couleur"
            base = self.get_base(self.page, color)
            if self.cb_orig.isChecked():
                img, crop = base, None
            else:
                key = (self.page, tuple((k, p[k]) for k in STAGE1_KEYS), tuple(sorted((k, v) for k, v in ov.items() if k in ("rotate", "angle"))))
                s1 = self.s1_cache.get(key)
                if s1 is None:
                    s1 = core.retouch_stage1(base, p, ov)
                    if len(self.s1_cache) > 6: self.s1_cache.pop(next(iter(self.s1_cache)))
                    self.s1_cache[key] = s1
                if self.cb_final.isChecked():
                    img, crop = core.retouch_stage2(s1, p, ov), None
                else:
                    img, crop = s1, ov.get("crop", p.get("crop"))
            if self.cb_cmp.isChecked():
                self.compare.set_images(base, img, fit=self.need_fit); self.stack.setCurrentIndex(1); self.need_fit = False; self.status.setText(""); return
            self.stack.setCurrentIndex(0)
            self.scene.clear()
            pm = QPixmap.fromImage(pil_to_qimage(img)); self.scene.addPixmap(pm); self.scene.setSceneRect(0, 0, pm.width(), pm.height())
            if crop:
                W, H = pm.width(), pm.height(); path = QPainterPath(); path.addRect(0, 0, W, H); path.addRect(crop[0] * W, crop[1] * H, (crop[2] - crop[0]) * W, (crop[3] - crop[1]) * H)
                path.setFillRule(Qt.OddEvenFill); it = QGraphicsPathItem(path); it.setBrush(QBrush(QColor(0, 0, 0, 110))); it.setPen(QPen(QColor("#e11d48"), 2)); self.scene.addItem(it)
            if self.need_fit: self.fit(); self.need_fit = False
            self.status.setText("")
        except Exception as e:
            log_exception("Apercu atelier"); self.status.setText(f"Aperçu impossible : {e}")

    # ----- application
    def done(self, r):
        try: QSettings(str(DIRS["config"] / "archiveo.ini"), QSettings.IniFormat).setValue("studio_compare", "true" if self.cb_cmp.isChecked() else "false")
        except Exception: pass
        super().done(r)

    def switch_preview(self, *_):
        """Lot : change le fichier utilise pour l'apercu (les reglages restent les memes)."""
        f = self.file_box.currentData()
        if not f or f == self.src_path: return
        try: nd = fitz.open(f)
        except Exception as e: self.status.setText(f"Ouverture impossible : {e}"); return
        try: self.doc.close()
        except Exception: pass
        self.src_path, self.doc, self.n, self.page = f, nd, len(nd), 0
        self.overrides.clear(); self.base_cache.clear(); self.s1_cache.clear(); self.need_fit = True; self.schedule()

    def apply(self):
        p = self.params()
        self.busy = True; self.b_apply.setEnabled(False); self.bar.setVisible(True); self.bar.setValue(0)
        if self.batch:
            self.worker = BatchRetouchWorker(self.batch, p, self.dpi_box.currentData(), int(self.val("quality")), self.cb_ocr.isChecked())
            self.worker.progress.connect(lambda v, msg: (self.bar.setValue(v), self.status.setText(msg))); self.worker.done.connect(self.batch_applied); self.worker.start(); return
        self.worker = RetouchWorker(self.src_path, p, self.overrides, self.dpi_box.currentData(), int(self.val("quality")), self.cb_ocr.isChecked())
        self.worker.progress.connect(lambda v, msg: (self.bar.setValue(v), self.status.setText(msg))); self.worker.done.connect(self.applied); self.worker.start()

    def batch_applied(self, results):
        self.busy = False; self.b_apply.setEnabled(True); self.bar.setVisible(False); self.batch_results = results; self.accept()

    def applied(self, path, err):
        self.busy = False; self.b_apply.setEnabled(True); self.bar.setVisible(False)
        if path: self.result_path = path; self.accept()
        else: self.status.setText(f"⚠ {err}")


class ScannerDialog(QDialog):
    """Numerisation depuis une imprimante multifonction (WIA / eSCL) avec reglages complets, apercu avec zone,
    pages blanches, retouche automatique et OCR (IA ou Tesseract) a la numerisation."""

    def __init__(self, parent, settings, preset=None):
        super().__init__(parent)
        self.settings, self.images, self.devices = settings, [], []; self.split_requested = False
        self.result_path, self.original_path, self.retouch = "", "", True
        self.preview_img, self.area, self._preview_mode, self._area_item = None, None, False, None
        self._calibrate = self._then_scan = self._cal_done = self._preset_manual = False; self._undo = None; self._auto_preset = None
        self.setWindowTitle("Scanner depuis l'imprimante multifonction"); fit_screen(self, 1320, 820)
        outer = QHBoxLayout(self)
        left = QVBoxLayout()
        left.addWidget(label("Scanner", "h2"))
        row = QHBoxLayout(); self.dev_box = QComboBox(); row.addWidget(self.dev_box, 1)
        self.b_find = QPushButton("🔍 Rechercher"); self.b_find.setObjectName("secondary"); self.b_find.clicked.connect(self.load_devices)
        b_add = QPushButton("+ Adresse réseau"); b_add.setObjectName("secondary"); b_add.clicked.connect(self.add_network)
        row.addWidget(self.b_find); row.addWidget(b_add); left.addLayout(row)
        self.dev_info = label("", "muted"); left.addWidget(self.dev_info)
        tabs = QTabWidget(); left.addWidget(tabs, 1)
        # --- onglet 1 : numerisation
        t1 = QWidget(); f1 = QFormLayout(t1)
        self.source_box = QComboBox(); self.color_box = QComboBox(); self.intent_box = QComboBox(); self.paper_box = QComboBox()
        for k, v in scanner.SOURCES.items(): self.source_box.addItem(v, k)
        for k, v in scanner.COLORS.items(): self.color_box.addItem(v, k)
        for k, (v, _e) in scanner.INTENTS.items(): self.intent_box.addItem(v, k)
        for k in scanner.PAPERS: self.paper_box.addItem(k + (" (pas de cadre)" if k == "Automatique" else ""), k)
        self.dpi_spin = QSpinBox(); self.dpi_spin.setRange(50, 1200); self.dpi_spin.setSingleStep(25); self.dpi_spin.setSuffix(" dpi")
        self.pages_spin = QSpinBox(); self.pages_spin.setRange(0, 500); self.pages_spin.setSpecialValueText("toutes")
        self.load_opt(self.source_box, "scan_source", "flatbed"); self.load_opt(self.color_box, "scan_color", "color"); self.load_opt(self.intent_box, "scan_intent", "mixed")
        self.load_opt(self.paper_box, "scan_paper", "A4")
        self.dpi_spin.setValue(self.int_setting("scan_dpi", 300)); self.pages_spin.setValue(self.int_setting("scan_maxpages", 0))
        f1.addRow("Alimentation", self.source_box); f1.addRow("Couleur", self.color_box); f1.addRow("Type de document", self.intent_box)
        f1.addRow("Résolution", self.dpi_spin); f1.addRow("Format (vitre)", self.paper_box); f1.addRow("Pages max. (chargeur)", self.pages_spin)
        pr_row = QHBoxLayout(); self.profile_box = QComboBox(); self.profile_box.setMinimumWidth(200); pr_row.addWidget(self.profile_box, 1)
        b_ps = QPushButton("★ Enregistrer..."); b_ps.setObjectName("secondary"); b_ps.clicked.connect(self.save_profile)
        b_pd = QPushButton("Suppr."); b_pd.setObjectName("secondary"); b_pd.clicked.connect(self.delete_profile); pr_row.addWidget(b_ps); pr_row.addWidget(b_pd)
        pw = QWidget(); pw.setLayout(pr_row); f1.addRow("Profil de numérisation", pw)
        self.profile_box.activated.connect(self.apply_profile)
        self.cb_autocal = QCheckBox("Calibrage automatique avant la numérisation (aperçu et analyse, puis vous validez ou corrigez)"); self.cb_autocal.setChecked(str(settings.value("scan_autocal", "true")).lower() == "true")
        f1.addRow(self.cb_autocal)
        self.fill_profiles()
        f1.addRow(label("300 dpi suffit aux documents et à l'OCR ; 400 à 600 dpi pour les vieux scans ou les petits caractères. « Texte » donne des noirs plus francs, « Photo » respecte les nuances.", "muted"))
        tabs.addTab(t1, "Numérisation")
        # --- onglet 2 : image et zone
        t2 = QWidget(); f2 = QFormLayout(t2)
        self.sl_bright = self.slider(-100, 100, self.int_setting("scan_bright", 0)); self.sl_contrast = self.slider(-100, 100, self.int_setting("scan_contrast", 0))
        self.sl_thresh = self.slider(0, 100, self.int_setting("scan_thresh", 50))
        f2.addRow("Luminosité", self.sl_bright[0]); f2.addRow("Contraste", self.sl_contrast[0]); f2.addRow("Seuil du noir (noir et blanc)", self.sl_thresh[0])
        f2.addRow(label("Zone personnalisée (format « Personnalisé ») en millimètres :", "muted"))
        self.mm = {}
        for key, txt, default in (("w", "Largeur", 210), ("h", "Hauteur", 297), ("x", "Décalage gauche", 0), ("y", "Décalage haut", 0)):
            sp = QSpinBox(); sp.setRange(0, 600); sp.setValue(self.int_setting("scan_mm_" + key, default)); sp.setSuffix(" mm"); self.mm[key] = sp; f2.addRow(txt, sp)
        self.area_lbl = label("Zone tracée sur l'aperçu : aucune (page entière).", "muted"); f2.addRow(self.area_lbl)
        b_clear = QPushButton("Effacer la zone tracée"); b_clear.setObjectName("secondary"); b_clear.clicked.connect(self.clear_area); f2.addRow(b_clear)
        f2.addRow(label("Luminosité, contraste et seuil dépendent du scanner : s'ils n'ont pas d'effet, utilisez l'atelier scan après la numérisation.", "muted"))
        tabs.addTab(t2, "Image et zone")
        # --- onglet 3 : traitement et OCR
        t3 = QWidget(); f3 = QFormLayout(t3)
        self.preset_box = QComboBox(); self.preset_box.addItem("Aucune retouche automatique", None)
        for k, v in core.RETOUCH_PRESETS.items(): self.preset_box.addItem(k, dict(v))
        for k, v in core.load_user_presets().items(): self.preset_box.addItem("★ " + k, dict(v))
        self.load_preset()
        self.cb_blank = QCheckBox("Supprimer les pages blanches (versos vides)"); self.cb_blank.setChecked(str(settings.value("scan_blank", "true")).lower() == "true")
        self.sl_quality = self.slider(60, 95, self.int_setting("scan_quality", 85))
        self.ocr_box = QComboBox()
        for k, v in (("auto", "Automatique : IA si disponible, sinon Tesseract"), ("ai", "IA (RapidOCR)"), ("tesseract", "Tesseract"), ("none", "Aucun : lire plus tard, à l'import")): self.ocr_box.addItem(v, k)
        self.prec_box = QComboBox()
        for k, v in (("standard", "Standard (rapide)"), ("precise", "Précise (détection serveur)"), ("max", "Maximale (modèles les plus puissants disponibles)")): self.prec_box.addItem(v, k)
        self.load_opt(self.ocr_box, "scan_ocr", "auto"); self.prec_box.setCurrentIndex(max(0, self.prec_box.findData(core.AI_PRECISION)))
        self.name_edit = QLineEdit(str(settings.value("scan_name", "Scan"))); self.cb_retouch = QCheckBox("Ouvrir l'atelier scan avant l'import")
        self.cb_retouch.setChecked(str(settings.value("scan_retouch", "false")).lower() == "true")
        self.cb_split = QCheckBox("Découper le lot en documents (intercalaires Archiveo, pages blanches) avant l'import"); self.cb_split.setChecked(str(settings.value("scan_split", "false")).lower() == "true")
        f3.addRow("Retouche automatique", self.preset_box); f3.addRow(self.cb_blank); f3.addRow(self.cb_split); f3.addRow("Qualité JPEG du PDF", self.sl_quality[0])
        f3.addRow("OCR", self.ocr_box); f3.addRow("Précision de l'IA", self.prec_box); f3.addRow("Nom du document", self.name_edit); f3.addRow(self.cb_retouch)
        f3.addRow(label("Le PDF brut est toujours conservé comme original. L'IA lit le texte imprimé (pas le manuscrit) ; « Maximale » télécharge de plus gros modèles et est plus lente.", "muted"))
        tabs.addTab(t3, "Traitement et OCR")
        self.btn_auto = QPushButton("✨ Aperçu + calibrage automatique"); self.btn_auto.clicked.connect(lambda: self.do_calibrate(False)); left.addWidget(self.btn_auto)
        self.advice = label("", "muted"); self.advice.setWordWrap(True); left.addWidget(self.advice)
        self.btn_undo = QPushButton("↩ Annuler les réglages automatiques"); self.btn_undo.setObjectName("secondary"); self.btn_undo.setVisible(False); self.btn_undo.clicked.connect(self.undo_calibration); left.addWidget(self.btn_undo)
        self.preset_box.activated.connect(lambda *_: setattr(self, "_preset_manual", True))
        bt0 = QHBoxLayout()
        self.btn_prev = QPushButton("🔎 Aperçu"); self.btn_prev.setObjectName("secondary"); self.btn_prev.clicked.connect(self.do_preview)
        self.btn_scan = QPushButton("▶ Numériser"); self.btn_scan.clicked.connect(self.scan_one)
        self.btn_native = QPushButton("Fenêtre du pilote"); self.btn_native.setObjectName("secondary"); self.btn_native.clicked.connect(self.native)
        for b in (self.btn_prev, self.btn_scan, self.btn_native): bt0.addWidget(b)
        left.addLayout(bt0)
        self.status = label("", "muted"); left.addWidget(self.status)
        self.bar = QProgressBar(); self.bar.setRange(0, 0); self.bar.setVisible(False); left.addWidget(self.bar)
        bt = QHBoxLayout(); self.b_ok = QPushButton("✔ Terminer et importer"); self.b_ok.clicked.connect(self.finish); b_no = QPushButton("Annuler"); b_no.setObjectName("secondary"); b_no.clicked.connect(self.reject)
        bt.addWidget(self.b_ok); bt.addWidget(b_no); left.addLayout(bt)
        outer.addLayout(left, 4)
        # --- droite : apercu / pages
        rt = QTabWidget(); outer.addWidget(rt, 5)
        pv = QWidget(); pl = QVBoxLayout(pv)
        self.pscene = QGraphicsScene(); self.pview = ZoneView(self.pscene); self.pview.drawn.connect(self.on_area_drawn); pl.addWidget(self.pview, 1)
        pl.addWidget(label("Cliquez sur « Aperçu » (vitre), puis tracez à la souris le cadre à numériser. Le format papier doit être précisé (A4, A5...).", "muted"))
        rt.addTab(pv, "Aperçu et zone")
        pg = QWidget(); gl = QVBoxLayout(pg)
        self.list = QListWidget(); self.list.setIconSize(QSize(96, 128)); self.list.setMaximumHeight(190); self.list.currentRowChanged.connect(self.show_page); gl.addWidget(self.list)
        rb = QHBoxLayout()
        for txt, fn in (("🗑 Supprimer", self.del_page), ("↑", lambda: self.move(-1)), ("↓", lambda: self.move(1)), ("Tout effacer", self.clear_all)):
            b = QPushButton(txt); b.setObjectName("secondary"); b.clicked.connect(fn); rb.addWidget(b)
        rb.addStretch(); gl.addLayout(rb)
        self.cmp_info = label("Sélectionnez une page : le scan brut (avant) et le résultat de la retouche automatique choisie (après) s'affichent côte à côte.", "muted"); gl.addWidget(self.cmp_info)
        self.cmp = CompareView("Avant (scan brut)", "Après (retouche automatique)"); gl.addWidget(self.cmp, 1)
        self.preset_box.currentIndexChanged.connect(lambda *_: self.show_page(self.list.currentRow()))
        self.cb_blank.toggled.connect(lambda *_: self.show_page(self.list.currentRow()))
        rt.addTab(pg, "Pages numérisées (avant / après)"); self.right_tabs = rt
        QTimer.singleShot(200, self.load_devices)
        if preset: self.apply_settings_dict({"color": preset.get("color"), "dpi": preset.get("dpi"), "bright": preset.get("brightness"), "contrast": preset.get("contrast"), "intent": preset.get("intent")}); self.advice.setText("Réglages conseillés appliqués d'après l'analyse du scan précédent (modifiables).")

    # ----- profils de numérisation (réglages mémorisés par type de document)
    PROFILE_KEYS = ("source", "color", "intent", "paper", "dpi", "bright", "contrast", "thresh", "blank", "retouch", "quality", "split", "preset_name")

    def profiles(self):
        try: return dict(json.loads(str(self.settings.value("scan_profiles", "{}"))))
        except Exception: return {}

    def fill_profiles(self):
        self.profile_box.blockSignals(True); self.profile_box.clear(); self.profile_box.addItem("(aucun profil)", None)
        for n_ in sorted(self.profiles()): self.profile_box.addItem("★ " + n_, n_)
        self.profile_box.blockSignals(False)

    def current_profile(self):
        return {"source": self.source_box.currentData(), "color": self.color_box.currentData(), "intent": self.intent_box.currentData(), "paper": self.paper_box.currentData(), "dpi": self.dpi_spin.value(),
                "bright": self.sl_bright[1].value(), "contrast": self.sl_contrast[1].value(), "thresh": self.sl_thresh[1].value(), "blank": self.cb_blank.isChecked(), "retouch": self.cb_retouch.isChecked(),
                "quality": self.sl_quality[1].value(), "split": self.cb_split.isChecked(), "preset_name": self.preset_box.currentText()}

    def apply_settings_dict(self, p):
        for box, key in ((self.source_box, "source"), (self.color_box, "color"), (self.intent_box, "intent"), (self.paper_box, "paper")):
            if p.get(key) is not None: box.setCurrentIndex(max(0, box.findData(p[key])))
        if p.get("dpi"): self.dpi_spin.setValue(int(p["dpi"]))
        if p.get("bright") is not None: self.sl_bright[1].setValue(int(p["bright"]))
        if p.get("contrast") is not None: self.sl_contrast[1].setValue(int(p["contrast"]))
        if p.get("thresh") is not None: self.sl_thresh[1].setValue(int(p["thresh"]))
        if p.get("quality") is not None: self.sl_quality[1].setValue(int(p["quality"]))
        for cb, key in ((self.cb_blank, "blank"), (self.cb_retouch, "retouch"), (self.cb_split, "split")):
            if p.get(key) is not None: cb.setChecked(bool(p[key]))
        if p.get("preset_name"):
            i = self.preset_box.findText(p["preset_name"])
            if i >= 0: self.preset_box.setCurrentIndex(i); self._preset_manual = True

    def save_profile(self):
        name, ok = QInputDialog.getText(self, "Profil de numérisation", "Nom du profil (ex. Factures, Vieux courriers, Tickets) :")
        name = name.strip()
        if not ok or not name: return
        pr = self.profiles(); pr[name] = self.current_profile(); self.settings.setValue("scan_profiles", json.dumps(pr, ensure_ascii=False))
        self.fill_profiles(); self.profile_box.setCurrentIndex(max(0, self.profile_box.findData(name))); self.status.setText(f"✔ Profil « {name} » enregistré.")

    def apply_profile(self, *_):
        n_ = self.profile_box.currentData()
        if n_ and n_ in self.profiles():
            self.apply_settings_dict(self.profiles()[n_]); self._cal_done = True; self.status.setText(f"✔ Profil « {n_} » appliqué (modifiable). Le calibrage automatique ne sera pas relancé pour ce scan.")

    def delete_profile(self):
        n_ = self.profile_box.currentData()
        if not n_: return
        pr = self.profiles(); pr.pop(n_, None); self.settings.setValue("scan_profiles", json.dumps(pr, ensure_ascii=False)); self.fill_profiles()

    # ----- aides
    def int_setting(self, key, default):
        try: return int(self.settings.value(key, default))
        except (TypeError, ValueError): return default

    def load_opt(self, box, key, default):
        box.setCurrentIndex(max(0, box.findData(self.settings.value(key, default))))

    def load_preset(self):
        name = str(self.settings.value("scan_preset", ""))
        for i in range(self.preset_box.count()):
            if self.preset_box.itemText(i) == name: self.preset_box.setCurrentIndex(i)

    def slider(self, lo, hi, val):
        w = QWidget(); l = QHBoxLayout(w); l.setContentsMargins(0, 0, 0, 0)
        s = QSlider(Qt.Horizontal); s.setRange(lo, hi); s.setValue(int(val)); v = QLabel(str(int(val))); v.setMinimumWidth(36)
        s.valueChanged.connect(lambda x: v.setText(str(x))); l.addWidget(s, 1); l.addWidget(v)
        return w, s

    def custom_mm(self):
        return (self.mm["x"].value(), self.mm["y"].value(), self.mm["w"].value(), self.mm["h"].value())

    def opts(self):
        paper = self.paper_box.currentData(); color = self.color_box.currentData()
        return {"brightness": self.sl_bright[1].value(), "contrast": self.sl_contrast[1].value(),
                "threshold": self.sl_thresh[1].value() if color == "bw" else None,
                "intent": scanner.INTENTS[self.intent_box.currentData()][1], "max_pages": self.pages_spin.value() or None,
                "region": scanner.compute_region(paper, self.custom_mm(), self.area)}

    def save_settings(self):
        s = self.settings
        for key, v in (("scan_source", self.source_box.currentData()), ("scan_color", self.color_box.currentData()), ("scan_intent", self.intent_box.currentData()),
                       ("scan_paper", self.paper_box.currentData()), ("scan_dpi", self.dpi_spin.value()), ("scan_maxpages", self.pages_spin.value()),
                       ("scan_bright", self.sl_bright[1].value()), ("scan_contrast", self.sl_contrast[1].value()), ("scan_thresh", self.sl_thresh[1].value()),
                       ("scan_quality", self.sl_quality[1].value()), ("scan_ocr", self.ocr_box.currentData()), ("scan_preset", self.preset_box.currentText()),
                       ("scan_name", self.name_edit.text().strip() or "Scan"), ("scan_blank", "true" if self.cb_blank.isChecked() else "false"),
                       ("scan_retouch", "true" if self.cb_retouch.isChecked() else "false"), ("scan_autocal", "true" if self.cb_autocal.isChecked() else "false"), ("scan_split", "true" if self.cb_split.isChecked() else "false")):
            s.setValue(key, v)
        for k, sp in self.mm.items(): s.setValue("scan_mm_" + k, sp.value())

    # ----- scanners
    def extra_urls(self):
        try: return list(json.loads(str(self.settings.value("escl_urls", "[]"))))
        except Exception: return []

    def load_devices(self):
        self.b_find.setEnabled(False); self.btn_scan.setEnabled(False); self.btn_prev.setEnabled(False); self.dev_info.setText("Recherche des scanners (USB, réseau)..."); self.bar.setVisible(True)
        self.dw = DiscoverWorker(self.extra_urls()); self.dw.done.connect(self.devices_found); self.dw.start()

    def devices_found(self, devs):
        self.bar.setVisible(False); self.b_find.setEnabled(True); self.btn_scan.setEnabled(True); self.btn_prev.setEnabled(True)
        self.devices = devs; self.dev_box.clear()
        for d in devs:
            if d["kind"] == "wia": txt = f"{d['name']}  (USB / pilote Windows)"
            else: txt = f"{d['name']}  (réseau : {d['url'].split('//')[-1].split('/')[0]})"
            self.dev_box.addItem(txt, d)
        last = str(self.settings.value("scan_last", ""))
        for i, d in enumerate(devs):
            if (d.get("id") or d.get("url")) == last: self.dev_box.setCurrentIndex(i)
        if devs: self.dev_info.setText(f"{len(devs)} scanner(s) trouvé(s).")
        else: self.dev_info.setText("Aucun scanner détecté. Vérifiez que l'imprimante est allumée et connectée (USB ou même réseau) avec son pilote Windows installé, ou utilisez « + Adresse réseau » avec son adresse IP.")

    def add_network(self):
        t, ok = QInputDialog.getText(self, "Scanner réseau", "Adresse IP ou nom de l'imprimante (ex. 192.168.1.20) :")
        if not ok or not t.strip(): return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            base = scanner.normalize_escl_base(t); caps = scanner.escl_capabilities(base)
        except Exception as e:
            QApplication.restoreOverrideCursor(); QMessageBox.warning(self, "Scanner réseau", str(e)); return
        QApplication.restoreOverrideCursor()
        urls = self.extra_urls()
        if base not in urls: urls.append(base)
        self.settings.setValue("escl_urls", json.dumps(urls))
        d = {"kind": "escl", "name": caps["name"], "url": base}; self.devices.append(d)
        self.dev_box.addItem(f"{caps['name']}  (réseau : {base.split('//')[-1].split('/')[0]})", d); self.dev_box.setCurrentIndex(self.dev_box.count() - 1)
        self.dev_info.setText(f"{caps['name']} : vitre {'oui' if caps['platen'] else 'non'}, chargeur {'oui' if caps['adf'] else 'non'}, recto-verso {'oui' if caps['duplex'] else 'non'}, résolutions {caps['resolutions'] or 'non indiquées'}.")

    # ----- apercu et zone
    def do_preview(self):
        dev = self.dev_box.currentData()
        if not dev: QMessageBox.information(self, "Scanner", "Aucun scanner sélectionné."); return
        if scanner.PAPERS.get(self.paper_box.currentData()) is None:
            QMessageBox.information(self, "Aperçu", "Choisissez un format précis (A4, A5, A3, Lettre ou Légal) pour tracer une zone sur l'aperçu."); return
        self._preview_mode = True; self.run_worker(dev, preview=True)

    def show_preview(self, img):
        self.preview_img = img; self.pscene.clear(); self._area_item = None
        pm = QPixmap.fromImage(pil_to_qimage(img)); self.pscene.addPixmap(pm); self.pscene.setSceneRect(0, 0, pm.width(), pm.height())
        self.pview.fitInView(self.pscene.sceneRect(), Qt.KeepAspectRatio); self.right_tabs.setCurrentIndex(0)
        if self.area: self.draw_area()

    def on_area_drawn(self, r):
        if self.preview_img is None: return
        W, H = self.pscene.sceneRect().width(), self.pscene.sceneRect().height()
        self.area = (max(0.0, r.left() / W), max(0.0, r.top() / H), min(1.0, r.right() / W), min(1.0, r.bottom() / H)); self.draw_area()

    def draw_area(self):
        if self._area_item is not None: self.pscene.removeItem(self._area_item)
        W, H = self.pscene.sceneRect().width(), self.pscene.sceneRect().height(); x0, y0, x1, y1 = self.area
        it = QGraphicsRectItem(QRectF(x0 * W, y0 * H, (x1 - x0) * W, (y1 - y0) * H)); it.setPen(QPen(QColor("#e11d48"), 3)); it.setBrush(QBrush(QColor(225, 29, 72, 40)))
        self.pscene.addItem(it); self._area_item = it
        size = scanner.PAPERS.get(self.paper_box.currentData())
        if size: self.area_lbl.setText(f"Zone tracée : {(x1 - x0) * size[0] * 25.4:.0f} × {(y1 - y0) * size[1] * 25.4:.0f} mm (décalage {x0 * size[0] * 25.4:.0f} / {y0 * size[1] * 25.4:.0f} mm).")

    def clear_area(self):
        self.area = None
        if self._area_item is not None: self.pscene.removeItem(self._area_item); self._area_item = None
        self.area_lbl.setText("Zone tracée sur l'aperçu : aucune (page entière).")

    # ----- numerisation
    def busy(self, on):
        for w in (self.btn_scan, self.btn_native, self.b_find, self.btn_prev, self.b_ok, self.btn_auto): w.setEnabled(not on)
        self.bar.setRange(0, 0); self.bar.setVisible(on)

    def run_worker(self, dev, preview=False):
        self.save_settings(); self.settings.setValue("scan_last", dev.get("id") or dev.get("url"))
        self.busy(True); self.status.setText("Connexion au scanner...")
        cal = preview and self._calibrate
        self.sw = ScannerWorker(dev, self.source_box.currentData(), "color" if cal else self.color_box.currentData(), (150 if cal else 100) if preview else self.dpi_spin.value(), self.paper_box.currentData(),
                                {"calibrate": True} if cal else (None if preview else self.opts()), preview)
        self.sw.page.connect(self.on_worker_page); self.sw.status.connect(self.status.setText); self.sw.done.connect(self.scan_done); self.sw.start()

    def scan_one(self, skip_cal=False):
        dev = self.dev_box.currentData()
        if not dev:
            QMessageBox.information(self, "Scanner", "Aucun scanner sélectionné. Cliquez sur « Rechercher » ou « + Adresse réseau »."); return
        if skip_cal is not True and self.cb_autocal.isChecked() and not self._cal_done and self.source_box.currentData() == "flatbed" and core.np is not None:
            self.do_calibrate(True); return          # aperçu + analyse d'abord ; la numérisation suit après validation
        self._preview_mode = False; self.run_worker(dev)

    # ----- calibrage automatique : aperçu -> analyse -> réglages proposés (modifiables) -> numérisation
    def snapshot_settings(self):
        return {"color": self.color_box.currentData(), "dpi": self.dpi_spin.value(), "bright": self.sl_bright[1].value(), "contrast": self.sl_contrast[1].value(),
                "intent": self.intent_box.currentData(), "area": self.area, "preset": self.preset_box.currentIndex(), "retouch": self.cb_retouch.isChecked(), "auto_preset": self._auto_preset}

    def do_calibrate(self, then_scan=False):
        dev = self.dev_box.currentData()
        if not dev: QMessageBox.information(self, "Scanner", "Aucun scanner sélectionné."); return
        src = self.source_box.currentData()
        if core.np is None: QMessageBox.information(self, "Calibrage", "NumPy est absent : le calibrage automatique est indisponible. Réglez à la main ou utilisez l'atelier scan."); return
        if src != "flatbed" and QMessageBox.question(self, "Page d'essai", "Avec le chargeur, la première page est numérisée une fois (150 dpi) pour calibrer, puis éjectée.\nRemettez-la ensuite en tête de pile avant la numérisation finale.\n\nContinuer ?") != QMessageBox.Yes: return
        if src == "flatbed" and scanner.PAPERS.get(self.paper_box.currentData()) is None:
            self.paper_box.setCurrentIndex(max(0, self.paper_box.findData("A4")))
        self._preview_mode, self._calibrate, self._then_scan = True, True, then_scan
        self.run_worker(dev, preview=True)

    def apply_calibration(self, im):
        res = scanner.analyze_scan(im, 150)
        if not res: self.advice.setText("Analyse impossible : NumPy est absent. Réglez à la main."); return
        self._undo = self.snapshot_settings(); self._cal_done = True
        self.color_box.setCurrentIndex(max(0, self.color_box.findData(res["color"]))); self.dpi_spin.setValue(int(res["dpi"]))
        self.sl_bright[1].setValue(int(res["brightness"])); self.sl_contrast[1].setValue(int(res["contrast"]))
        self.intent_box.setCurrentIndex(max(0, self.intent_box.findData(res["intent"])))
        if self.source_box.currentData() == "flatbed":
            if res["area"]: self.area = res["area"]; self.draw_area()
            else: self.clear_area()
        if not self._preset_manual:
            i = self.preset_box.findText(res["preset"])
            if i >= 0: self.preset_box.setCurrentIndex(i); self._auto_preset = res["preset"]
        if res["poor"]: self.cb_retouch.setChecked(True)
        self.advice.setText("Réglages proposés (modifiables) : " + scanner.describe_analysis(res) + ("\n• Document dégradé : l'atelier scan s'ouvrira avant l'import pour que vous puissiez corriger." if res["poor"] else ""))
        self.btn_undo.setVisible(True)

    def undo_calibration(self):
        u = self._undo
        if not u: return
        self.color_box.setCurrentIndex(max(0, self.color_box.findData(u["color"]))); self.dpi_spin.setValue(u["dpi"]); self.sl_bright[1].setValue(u["bright"]); self.sl_contrast[1].setValue(u["contrast"])
        self.intent_box.setCurrentIndex(max(0, self.intent_box.findData(u["intent"]))); self.preset_box.setCurrentIndex(u["preset"]); self.cb_retouch.setChecked(u["retouch"]); self._auto_preset = u["auto_preset"]
        if u["area"]: self.area = u["area"]; self.draw_area()
        else: self.clear_area()
        self.advice.setText("Réglages précédents rétablis."); self.btn_undo.setVisible(False); self._cal_done = False

    def confirm_then_scan(self):
        box = QMessageBox(self); box.setWindowTitle("Réglages proposés"); box.setIcon(QMessageBox.Question)
        box.setText("Réglages proposés d'après l'aperçu :\n\n" + self.advice.text().replace("Réglages proposés (modifiables) : ", "") + "\n\nNumériser avec ces réglages, ou les corriger d'abord ?")
        b_go = box.addButton("▶ Numériser avec ces réglages", QMessageBox.AcceptRole); box.addButton("✏ Corriger d'abord", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_go: self.scan_one(skip_cal=True)
        else: self.status.setText("Corrigez les réglages (onglets « Numérisation » et « Image et zone »), puis cliquez sur « Numériser ».")

    def post_scan_advice(self):
        """Analyse la page numérisée : état du papier, résolution suffisante ? retouche conseillée (modifiable)."""
        if not self.images or core.np is None: return
        res = scanner.analyze_scan(self.images[-1], self.dpi_spin.value())
        if not res: return
        lines = []
        if res["flags"]: lines.append("État de la page : " + ", ".join(res["flags"]) + (f" (inclinaison {res['skew']:+.1f}°)" if "penché" in res["flags"] else "") + ".")
        if res["dpi"] > self.dpi_spin.value() + 50: lines.append(f"Cette page a été numérisée à {self.dpi_spin.value()} dpi ; {res['dpi']} dpi lirait mieux les petits caractères (changez la résolution et renumérisez si la lecture est mauvaise).")
        if not self._preset_manual and (self.preset_box.currentData() is None or self.preset_box.currentText() == self._auto_preset):
            i = self.preset_box.findText(res["preset"])
            if i >= 0 and self.preset_box.currentIndex() != i: self.preset_box.setCurrentIndex(i); lines.append(f"Retouche choisie : « {res['preset']} » (modifiable dans l'onglet « Traitement et OCR »).")
            self._auto_preset = res["preset"]
        if res["poor"] and not self.cb_retouch.isChecked(): self.cb_retouch.setChecked(True); lines.append("Page dégradée : l'atelier scan s'ouvrira avant l'import pour vérifier et corriger.")
        if lines: self.advice.setText("Analyse de la page numérisée :\n• " + "\n• ".join(lines))

    def on_worker_page(self, im):
        if self._preview_mode:
            self.show_preview(im)
            if self._calibrate:
                try: self.apply_calibration(im)
                except Exception: log_exception("Calibrage automatique"); self.advice.setText("Analyse de l'aperçu impossible : réglez à la main.")
        else: self.add_page(im)

    def scan_done(self, ok, err):
        self.busy(False)
        if not ok:
            self._calibrate = self._then_scan = False
            self.status.setText("⚠ " + err); QMessageBox.warning(self, "Numérisation", err + "\n\nSi le problème persiste, essayez « Fenêtre du pilote » ou un autre format / une autre résolution."); return
        if self._preview_mode:
            if self._calibrate:
                self._calibrate = False; then, self._then_scan = self._then_scan, False
                self.status.setText("✔ Calibrage terminé : réglages proposés ci-dessus (modifiables).")
                if self.source_box.currentData() != "flatbed": QMessageBox.information(self, "Page d'essai", "Page d'essai analysée. Remettez-la en tête de pile dans le chargeur avant de numériser.")
                if then and self._cal_done: self.confirm_then_scan()
                return
            self.status.setText("✔ Aperçu prêt : tracez le cadre à numériser."); return
        self.status.setText(f"✔ {len(self.images)} page(s) numérisée(s).")
        try: self.post_scan_advice()
        except Exception: log_exception("Analyse de la page numerisee")
        if self.source_box.currentData() == "flatbed" and self.images:
            if QMessageBox.question(self, "Page suivante ?", f"Page {len(self.images)} numérisée.\n\nPoser une autre page sur la vitre et la numériser ?") == QMessageBox.Yes:
                self.scan_one()

    def native(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: imgs = scanner.scan_wia_dialog()
        except Exception as e:
            QApplication.restoreOverrideCursor(); QMessageBox.warning(self, "Scanner", str(e)); return
        QApplication.restoreOverrideCursor(); self._preview_mode = False
        for im in imgs: self.add_page(im)
        self.status.setText(f"✔ {len(self.images)} page(s) numérisée(s).")

    # ----- pages
    def add_page(self, im):
        self.images.append(im); self.right_tabs.setCurrentIndex(1); self.refill(select=len(self.images) - 1)

    def thumb(self, im, size):
        t = im.copy(); t.thumbnail(size); return QPixmap.fromImage(pil_to_qimage(t))

    def refill(self, select=None):
        self.list.blockSignals(True); self.list.clear()
        for i, im in enumerate(self.images):
            self.list.addItem(QListWidgetItem(QIcon(self.thumb(im, (96, 128))), f"Page {i + 1}"))
        self.list.blockSignals(False)
        if select is not None and self.images: self.list.setCurrentRow(select); self.show_page(select)
        elif not self.images: self.cmp_info.setText("Aucune page numérisée pour le moment.")

    def preview_after(self, im):
        preset = self.preset_box.currentData()
        if preset is None: return im.copy(), "Aucune retouche automatique sélectionnée : l'après est identique à l'avant."
        small = im.copy(); small.thumbnail((1500, 1500))
        try: return core.retouch_image(small, dict(core.RETOUCH_DEFAULT, **preset)), f"Retouche appliquée : {self.preset_box.currentText()} (aperçu réduit ; le PDF final est en pleine résolution)."
        except Exception:
            log_exception("Apercu de la retouche"); return small, "Aperçu de la retouche impossible."

    def show_page(self, i):
        if not (0 <= i < len(self.images)): return
        im = self.images[i]; before = im.copy(); before.thumbnail((1500, 1500))
        after, info = self.preview_after(im)
        if after.size == im.size and before.size != im.size: after.thumbnail((1500, 1500))
        if self.cb_blank.isChecked() and scanner.is_blank_image(im): info = "⚠ Page blanche : elle sera supprimée. " + info
        self.cmp.set_images(before, after); self.cmp_info.setText(info)

    def del_page(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.images): self.images.pop(i); self.refill(select=min(i, len(self.images) - 1))

    def move(self, d):
        i = self.list.currentRow(); j = i + d
        if 0 <= i < len(self.images) and 0 <= j < len(self.images):
            self.images[i], self.images[j] = self.images[j], self.images[i]; self.refill(select=j)

    def clear_all(self):
        self.images.clear(); self.refill(); self._cal_done = False

    # ----- fin
    def finish(self):
        if not self.images:
            QMessageBox.information(self, "Scanner", "Aucune page numérisée pour le moment."); return
        self.save_settings()
        name = safe_name(self.name_edit.text().strip() or "Scan", 60) + f"_{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}"
        eng = self.ocr_box.currentData()
        self.busy(True); self.bar.setRange(0, 100); self.bar.setValue(0); self.retouch = self.cb_retouch.isChecked()
        self.fw = FinishWorker(list(self.images), self.preset_box.currentData(), eng != "none", eng if eng != "none" else core.AI_MODE, self.prec_box.currentData(),
                               self.dpi_spin.value(), self.sl_quality[1].value(), name, self.cb_blank.isChecked())
        self.fw.progress.connect(lambda v, msg: (self.bar.setValue(v), self.status.setText(msg))); self.fw.done.connect(self.finished_pdf); self.fw.start()

    def finished_pdf(self, path, original, err):
        self.busy(False)
        if not path:
            self.status.setText("⚠ " + err); QMessageBox.warning(self, "Scanner", f"Impossible de créer le PDF : {err}"); return
        self.result_path, self.original_path = str(path), str(original or ""); self.split_requested = self.cb_split.isChecked()
        self.accept()


class StyleWizard(QDialog):
    STEPS = [("logo", "Où se trouve le LOGO ?", "Entourez le logo de l'entreprise en haut du document."),
             ("emetteur", "Où est écrit le nom de l'ÉMETTEUR ?", "Le nom de la société, de la banque ou de l'organisme."),
             ("type", "Où est indiqué le TYPE de document ?", "Le titre : Facture, Bulletin de paie, Relevé, Contrat..."),
             ("numero", "Où est le NUMÉRO du document ?", "Numéro de facture, de contrat, de relevé..."),
             ("date", "Où est la DATE EXACTE ?", "La date d'émission du document (jour, mois, année)."),
             ("periode", "Où est la PÉRIODE (mois / année) ?", "Utile pour fiches de paie et relevés. Ignorez si absent."),
             ("montant", "Où est la VALEUR FINALE ?", "Total TTC, net à payer, solde... la valeur qui compte en fin de document."),
             ("client", "Où est le CLIENT / DESTINATAIRE ?", "Optionnel : à qui est adressé le document.")]

    def __init__(self, parent, db, a, index, total):
        super().__init__(parent)
        self.db, self.a, self.template_id = db, a, None
        self.setWindowTitle(f"Nouveau style de document ({index}/{total}) - {a['original_name']}")
        fit_screen(self, 1360, 840)
        self.doc = fitz.open(a.get("work_path") or a["path"])
        self.canvas = PageCanvas(self.doc)
        self.canvas.view.drawn.connect(self.on_drawn)
        self.sugg = core.suggest_zones(self.doc)
        self.zones, self.items, self.sugg_item, self.i, self.zpage = {}, {}, None, 0, {}
        side = QVBoxLayout()
        side.addWidget(label("🆕 Style de document inconnu", "h2"))
        side.addWidget(label("C'est la première fois que je vois ce style. Aidez-moi à le reconnaître : je m'en souviendrai pour tous les prochains documents du même type." + (" (Page affichée : version nettoyée du scan.)" if a.get("work_path") else ""), "muted"))
        self.stack = QStackedWidget(); side.addWidget(self.stack, 1)
        p1 = QWidget(); l1 = QVBoxLayout(p1)
        self.progress_lbl = label("", "muted"); self.step_lbl = label("", "step"); self.hint_lbl = label("", "muted")
        l1.addWidget(self.progress_lbl); l1.addWidget(self.step_lbl); l1.addWidget(self.hint_lbl)
        l1.addWidget(label("Tracez un rectangle sur la page à la souris (Ctrl + molette = zoom). Document de plusieurs pages : utilisez « Page suivante » au-dessus du document, une zone peut se trouver sur n'importe quelle page (le total est souvent sur la dernière).", "muted"))
        self.b_accept = QPushButton("✔ Utiliser la zone suggérée (pointillés)"); self.b_accept.clicked.connect(self.accept_sugg)
        self.b_skip = QPushButton("Ignorer cette zone"); self.b_skip.setObjectName("secondary"); self.b_skip.clicked.connect(self.skip)
        self.b_prev = QPushButton("← Étape précédente"); self.b_prev.setObjectName("secondary"); self.b_prev.clicked.connect(self.prev)
        for b in (self.b_accept, self.b_skip, self.b_prev): l1.addWidget(b)
        l1.addStretch(); self.stack.addWidget(p1)
        p2 = QWidget(); l2 = QVBoxLayout(p2)
        l2.addWidget(label("Dernières questions", "step"))
        form = make_form()
        self.q_type = QComboBox(); self.q_type.setEditable(True)
        self.q_type.addItems(["Facture", "Fiche de paie", "Contrat", "Relevé bancaire", "Impôts", "Assurance", "Justificatif", "Devis", "Document"])
        self.q_issuer = QLineEdit()
        self.q_cat = QComboBox(); self.q_cat.addItems(db.categories())
        b_new = QPushButton("+"); b_new.setObjectName("secondary"); b_new.setFixedWidth(34); b_new.clicked.connect(self.new_cat)
        rc = QHBoxLayout(); rc.addWidget(self.q_cat, 1); rc.addWidget(b_new)
        self.q_datepref = QComboBox(); self.q_datepref.addItem("Date exacte du document", "date"); self.q_datepref.addItem("Période (mois / année)", "periode")
        self.q_anchors = QLineEdit(); self.q_anchors.setPlaceholderText("mots qui identifient ce style, séparés par des virgules")
        self.q_name = QLineEdit()
        form.addRow("Type de document", self.q_type); form.addRow("Nom de l'émetteur", self.q_issuer); form.addRow("Ranger dans", rc)
        form.addRow("Date de classement", self.q_datepref)
        form.addRow("Mots repères", self.q_anchors); form.addRow("Nom du style", self.q_name)
        l2.addLayout(form)
        self.result_lbl = label("", "muted"); l2.addWidget(self.result_lbl)
        b_back = QPushButton("← Revenir aux zones"); b_back.setObjectName("secondary"); b_back.clicked.connect(lambda: self.goto(len(self.STEPS)))
        b_save = QPushButton("💾 Enregistrer ce style et continuer"); b_save.clicked.connect(self.save)
        l2.addWidget(b_back); l2.addWidget(b_save); l2.addStretch(); self.stack.addWidget(p2)
        p3 = QWidget(); l3 = QVBoxLayout(p3)
        l3.addWidget(label("Zones libres (facultatif)", "step"))
        l3.addWidget(label("Ajoutez toute autre information à reconnaître sur ce type de document : n° de contrat, plaque, référence client, n° de sécurité sociale... Tapez son nom, choisissez son rôle, puis tracez la zone sur le document (changez de page avec la barre au-dessus si besoin). Vous pouvez en ajouter autant que vous voulez.", "muted"))
        ff = make_form(); self.free_name = QLineEdit(); self.free_name.setPlaceholderText("ex. N° de contrat")
        self.free_role = QComboBox(); self.free_role.addItem("Lire une information (champ personnalisé)", "field"); self.free_role.addItem("Aider à reconnaître ce style (mot repère)", "anchor")
        ff.addRow("Nom de la zone", self.free_name); ff.addRow("Rôle", self.free_role); l3.addLayout(ff)
        l3.addWidget(label("Puis tracez un rectangle sur le document : la zone est ajoutée à la liste.", "muted"))
        self.free_list = QListWidget(); l3.addWidget(self.free_list, 1)
        b_fdel = QPushButton("Supprimer la zone sélectionnée"); b_fdel.setObjectName("secondary"); b_fdel.clicked.connect(self.del_free)
        b_fback = QPushButton("← Étape précédente"); b_fback.setObjectName("secondary"); b_fback.clicked.connect(lambda: self.goto(len(self.STEPS) - 1))
        b_fnext = QPushButton("Continuer → dernières questions"); b_fnext.clicked.connect(lambda: self.goto(len(self.STEPS) + 1))
        for b in (b_fdel, b_fback, b_fnext): l3.addWidget(b)
        self.stack.addWidget(p3); self.free = []
        b_cancel = QPushButton("Passer (analyse générique, sans mémoriser)"); b_cancel.setObjectName("secondary"); b_cancel.clicked.connect(self.reject)
        b_later = QPushButton("⏳ Plus tard (mettre en attente, sans apprendre)"); b_later.setObjectName("secondary"); b_later.clicked.connect(self.defer)
        b_known = QPushButton("↪ C'est un style déjà connu..."); b_known.clicked.connect(self.pick_known); self.picked = None
        side.addWidget(b_known); side.addWidget(b_cancel); side.addWidget(b_later); self.later = False
        wrap = QWidget(); wrap.setLayout(side); wrap.setFixedWidth(400)
        self.nav = PageBar(len(self.doc)); self.nav.changed.connect(self.on_page)
        left = QVBoxLayout(); left.addWidget(self.nav); left.addWidget(self.canvas.view, 1)
        lay = QHBoxLayout(self); lay.addLayout(left, 1); lay.addWidget(wrap)
        self.goto(0)

    def showEvent(self, e):
        super().showEvent(e); self.canvas.fit()

    def defer(self):
        self.later = True; self.reject()

    def pick_known(self):
        if not self.db.templates(): QMessageBox.information(self, "Styles", "Aucun style n'est encore enregistré."); return
        pk = PickStyleDialog(self, self.db, self.a, allow_new=False, allow_later=False)
        if pk.exec() == QDialog.Accepted and pk.choice and pk.choice[0] == "tpl":
            self.picked = pk.choice[1]; self.reject()

    def on_page(self, i):
        self.canvas.show_page(i); self.items = {}; self.sugg_item = None
        for f, n in self.zones.items():
            if self.zone_page_index(f) == i: self.items[f] = self.canvas.add_rect(f, FIELDS[f], n)
        for z in self.free: z["item"] = self.canvas.add_rect("autre", z["label"], z["n"]) if self.free_page_index(z) == i else None
        self.canvas.fit()
        if self.stack.currentIndex() == 0: self.show_sugg()

    def zone_page_index(self, field):
        p = self.zpage.get(field, 0)
        return len(self.doc) - 1 if p == -1 else p

    def show_sugg(self):
        if self.sugg_item is not None:
            try: self.canvas.scene.removeItem(self.sugg_item)
            except Exception: pass
            self.sugg_item = None
        if self.i >= len(self.STEPS): return
        field = self.STEPS[self.i][0]
        has = field in self.sugg and self.nav.i == 0
        self.b_accept.setEnabled(has)
        if has and field not in self.zones: self.sugg_item = self.canvas.add_rect(field, "suggestion", self.sugg[field], dashed=True)

    def new_cat(self):
        n, ok = QInputDialog.getText(self, "Nouveau rangement", "Nom :")
        if ok and self.db.add_category(n): self.q_cat.addItem(n.strip()); self.q_cat.setCurrentText(n.strip())

    def goto(self, i):
        self.i = i
        if self.sugg_item is not None:
            try: self.canvas.scene.removeItem(self.sugg_item)
            except Exception: pass
            self.sugg_item = None
        if i == len(self.STEPS): self.stack.setCurrentIndex(2); self.fill_free(); self.free_name.setFocus(); return
        if i > len(self.STEPS): self.show_questions(); return
        self.stack.setCurrentIndex(0)
        field, title, hint = self.STEPS[i]
        self.progress_lbl.setText(f"Étape {i + 1} / {len(self.STEPS)}"); self.step_lbl.setText(title); self.hint_lbl.setText(hint)
        self.b_prev.setEnabled(i > 0)
        self.show_sugg()

    def set_zone(self, field, n):
        old = self.items.pop(field, None)
        if old is not None: self.canvas.scene.removeItem(old)
        self.zones[field] = n; self.zpage[field] = self.nav.page_value(); self.items[field] = self.canvas.add_rect(field, FIELDS[field], n)

    def on_drawn(self, r):
        if self.stack.currentIndex() == 2: self.add_free(r); return
        if self.stack.currentIndex() != 0 or self.i >= len(self.STEPS): return
        self.set_zone(self.STEPS[self.i][0], self.canvas.norm(r)); self.goto(self.i + 1)

    # ----- zones libres
    def add_free(self, r):
        name = self.free_name.text().strip()
        if not name: QMessageBox.information(self, "Zone libre", "Tapez d'abord le nom de la zone (ex. N° de contrat), puis tracez-la."); return
        n = self.canvas.norm(r); pg = self.nav.page_value(); role = self.free_role.currentData()
        self.free.append(dict(label=name, role=role, n=n, page=pg, item=self.canvas.add_rect("autre", name, n)))
        self.free_name.clear(); self.fill_free()

    def fill_free(self):
        self.free_list.clear()
        for z in self.free: self.free_list.addItem(f"{z['label']}  -  {page_caption(z['page'])}  -  " + ("champ" if z["role"] == "field" else "mot repère"))

    def del_free(self):
        i = self.free_list.currentRow()
        if 0 <= i < len(self.free):
            z = self.free.pop(i)
            if z.get("item") is not None:
                try: self.canvas.scene.removeItem(z["item"])
                except Exception: pass
            self.fill_free()

    def free_page_index(self, z):
        return len(self.doc) - 1 if z["page"] == -1 else z["page"]

    def free_text(self, z):
        page = self.doc[self.free_page_index(z)]
        d = dict(x0=z["n"][0], y0=z["n"][1], x1=z["n"][2], y1=z["n"][3])
        return core.zone_text(page, core.norm_rect(page, d))[0]

    def accept_sugg(self):
        field = self.STEPS[self.i][0]
        if field in self.sugg and self.nav.i == 0:
            if self.nav.n > 1: self.nav.cb_last.setChecked(False)
            self.set_zone(field, self.sugg[field]); self.goto(self.i + 1)

    def skip(self):
        field = self.STEPS[self.i][0]
        if field in self.zones:
            it = self.items.pop(field, None)
            if it is not None: self.canvas.scene.removeItem(it)
            self.zones.pop(field); self.zpage.pop(field, None)
        self.goto(self.i + 1)

    def prev(self):
        if self.i > 0: self.goto(self.i - 1)

    def zone_dicts(self):
        out = zones_to_dicts(self.doc, self.zones, pages=self.zpage)
        for z in self.free:
            if z["role"] == "field": out.append(dict(field="autre", label=z["label"], x0=z["n"][0], y0=z["n"][1], x1=z["n"][2], y1=z["n"][3], page=z["page"]))
        return out

    def free_anchor_words(self):
        words = []
        for z in self.free:
            if z["role"] == "anchor":
                try: t = self.free_text(z).strip()
                except Exception: t = ""
                if t and len(t) <= 40 and t.lower() not in words: words.append(t.lower())
        return words

    def show_questions(self):
        if not self.zones and not self.free:
            QMessageBox.information(self, "Style", "Aucune zone définie : tracez au moins une zone (idéalement le logo)."); self.goto(0); return
        self.stack.setCurrentIndex(1)
        tpl = {"zones": self.zone_dicts(), "anchors": ""}
        try: fields, _ = core.apply_template(self.doc, tpl)
        except Exception: fields = {}
        a = self.a
        issuer = fields.get("emetteur") or a["issuer"]
        tdt = core.heuristic(fields["type"])["doc_type"] if fields.get("type") else "Document"
        dt = tdt if tdt != "Document" else a["doc_type"]
        self.q_issuer.setText(issuer); self.q_type.setCurrentText(dt); self.q_cat.setCurrentText(a["category"])
        base_anchor = [issuer.lower()] if issuer and len(issuer) < 60 else []
        self.q_anchors.setText(", ".join(base_anchor + [w for w in self.free_anchor_words() if w not in base_anchor])); self.q_name.setText(f"{dt} - {issuer}"[:80])
        if "periode" in self.zones and "date" not in self.zones: self.q_datepref.setCurrentIndex(1)
        lines = [f"• {FIELDS[k]} : {v}" + (f"  ({page_caption(self.zpage[k])})" if self.zpage.get(k, 0) != 0 else "") for k, v in fields.items() if k in FIELDS and v] or ["(aucune valeur lue dans les zones)"]
        lines += [f"• {k} : {v}  ({page_caption(next((z['page'] for z in self.free if z['label'] == k), 0))})" for k, v in fields.items() if k not in FIELDS and v]
        self.result_lbl.setText("Valeurs lues dans vos zones :\n" + "\n".join(lines))

    def save(self):
        if not self.q_name.text().strip():
            QMessageBox.warning(self, "Nom requis", "Donnez un nom à ce style."); return
        self.template_id = self.db.save_template(
            self.q_name.text().strip(), self.q_type.currentText(), self.q_cat.currentText(), self.q_anchors.text(), self.zone_dicts(),
            layout=core.DEFAULT_LAYOUT, date_pref=self.q_datepref.currentData(), issuer_name=self.q_issuer.text().strip(),
            **style_signature_args(self.doc[0], self.doc))
        self.accept()


class TemplateEditor(QDialog):
    def __init__(self, parent, db, pdf_path):
        super().__init__(parent)
        self.db, self.zones = db, []
        self.setWindowTitle("Nouveau style manuel - dessinez les zones"); fit_screen(self, 1320, 820)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: self.doc = fitz.open(core.working_copy(pdf_path))
        finally: QApplication.restoreOverrideCursor()
        self.canvas = PageCanvas(self.doc); self.canvas.view.drawn.connect(self.on_drawn)
        self.nav = PageBar(len(self.doc)); self.nav.changed.connect(self.on_page)
        side = QVBoxLayout(); form = make_form()
        self.name = QLineEdit(Path(pdf_path).stem)
        self.doc_type = QComboBox(); self.doc_type.setEditable(True)
        self.doc_type.addItems(["Facture", "Fiche de paie", "Contrat", "Relevé bancaire", "Impôts", "Assurance", "Justificatif", "Document"])
        self.category = QComboBox(); self.category.addItems(db.categories())
        self.anchors = QLineEdit(); self.anchors.setPlaceholderText("mots repères optionnels, séparés par des virgules")
        for t, w in (("Nom du style", self.name), ("Type de document", self.doc_type), ("Rangement par défaut", self.category), ("Mots repères", self.anchors)):
            form.addRow(t, w)
        side.addLayout(form); side.addWidget(label("Zone à dessiner", "h2"))
        self.field = QComboBox()
        self.field.addItem("✚ Zone libre (je choisis le nom)", "autre")
        for k, v in FIELDS.items():
            if k != "autre": self.field.addItem(v, k)
        self.custom = QLineEdit(); self.custom.setPlaceholderText("Nom de la zone libre (ex. N° de contrat) : obligatoire pour « Zone libre »")
        self.free_role = QComboBox(); self.free_role.addItem("Zone libre : lire une information (champ personnalisé)", "field"); self.free_role.addItem("Zone libre : mot repère pour reconnaître le style", "anchor")
        side.addWidget(self.field); side.addWidget(self.custom); side.addWidget(self.free_role)
        self.zone_list = QListWidget(); side.addWidget(self.zone_list, 1)
        for txt, fn, sec in (("Supprimer la zone sélectionnée", self.delete_zone, True), ("Enregistrer le style", self.save, False)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            side.addWidget(b)
        wrap = QWidget(); wrap.setLayout(side); wrap.setFixedWidth(380)
        left = QVBoxLayout(); left.addWidget(self.nav); left.addWidget(self.canvas.view, 1)
        lay = QHBoxLayout(self); lay.addLayout(left, 1); lay.addWidget(wrap)

    def showEvent(self, e):
        super().showEvent(e); self.canvas.fit()

    def zone_real_page(self, z):
        return len(self.doc) - 1 if z["page"] == -1 else z["page"]

    def on_page(self, i):
        self.canvas.show_page(i)
        for z in self.zones:
            z["item"] = self.canvas.add_rect(z["field"], z["label"], (z["x0"], z["y0"], z["x1"], z["y1"])) if self.zone_real_page(z) == i else None
        self.canvas.fit()

    def on_drawn(self, r):
        key = self.field.currentData(); lab = self.custom.text().strip() if key == "autre" else FIELDS[key]
        if key == "autre" and not lab:
            QMessageBox.information(self, "Nom requis", "Saisissez le nom de la zone libre (ex. N° de contrat) dans le champ au-dessus de la liste."); return
        n = self.canvas.norm(r)
        pg = self.nav.page_value(); role = self.free_role.currentData() if key == "autre" else "field"
        self.zones.append(dict(field=key, label=lab, x0=n[0], y0=n[1], x1=n[2], y1=n[3], page=pg, role=role, item=self.canvas.add_rect(key, lab, n)))
        self.zone_list.addItem(f"{lab}  ({page_caption(pg)})" + ("  [mot repère]" if role == "anchor" else "") if self.nav.n > 1 or role == "anchor" else lab)

    def delete_zone(self):
        i = self.zone_list.currentRow()
        if i >= 0:
            if self.zones[i].get("item") is not None: self.canvas.scene.removeItem(self.zones[i]["item"])
            self.zones.pop(i); self.zone_list.takeItem(i)

    def save(self):
        if not self.zones or not self.name.text().strip():
            QMessageBox.warning(self, "Incomplet", "Donnez un nom et dessinez au moins une zone."); return
        page, out, words = self.doc[0], [], []
        for z in self.zones:
            d = {k: z[k] for k in ("field", "label", "x0", "y0", "x1", "y1", "page")}
            if z.get("role") == "anchor":
                zp = self.doc[self.zone_real_page(z)]
                try: t = core.zone_text(zp, core.norm_rect(zp, d))[0].strip()
                except Exception: t = ""
                if t and len(t) <= 40: words.append(t.lower())
                continue
            if d["field"] == "logo":
                zp = self.doc[self.zone_real_page(z)]; r = core.norm_rect(zp, d); d["logo_hash"], d["logo_png"] = core.logo_hash(zp, r), core.crop_png(zp, r)
            out.append(d)
        anchors = ", ".join([x for x in [self.anchors.text().strip()] if x] + [w for w in words if w not in self.anchors.text().lower()])
        if not out and not anchors:
            QMessageBox.warning(self, "Incomplet", "Aucune zone à enregistrer : le texte des zones « mot repère » n'a pas pu être lu."); return
        self.db.save_template(self.name.text().strip(), self.doc_type.currentText(), self.category.currentText(), anchors, out, **style_signature_args(page, self.doc))
        self.accept()


class ValidateDialog(QDialog):
    LATER = 2
    RETOUCH = 3
    RESCAN = 5

    def __init__(self, parent, db, a, index, total):
        super().__init__(parent); self.db, self.a = db, a; self.picked_zones = {}
        self.setWindowTitle(f"Où ranger ce document ? ({index}/{total})"); fit_screen(self, 1340, 900, 1000, 640)
        outer = QHBoxLayout(self)
        self.pdf_view = ComparePdfPreview(); load_doc_preview(self.pdf_view, a)
        self.pdf_view.setMinimumWidth(320)
        outer.addWidget(self.pdf_view, 4)
        rcol = QVBoxLayout(); outer.addLayout(rcol, 7)
        body = QWidget(); body.setMinimumWidth(430); lay = QVBoxLayout(body)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(body); sc.setFrameShape(QFrame.NoFrame); rcol.addWidget(sc, 1)
        lay.addWidget(label(a["original_name"], "h2"))
        if a["template_id"]:
            lay.addWidget(label(f"✔ Style reconnu : {a['template_name']} (confiance {a['template_score']:.0%}) - champs lus automatiquement", "muted"))
            if a.get("score_detail"):
                lay.addWidget(label("Détail : " + a["score_detail"], "muted"))
            if a.get("defaults_applied"):
                lay.addWidget(label("↺ Titre, rangement, organisation, type, client et règle de conservation repris de votre dernier classement pour ce style.", "muted"))
        else:
            lay.addWidget(label("Analyse générique (style non mémorisé). Vérifiez les champs.", "muted"))
        lay.addWidget(label(f"{a['pages']} page(s) - OCR : {'oui' if a['ocr'] else 'non'}", "muted"))
        if a.get("scan_info"):
            lay.addWidget(label("🧹 Mode vieux scans : " + a["scan_info"], "muted"))
        if a.get("low_conf"):
            lay.addWidget(label(f"⚠ Lecture peu fiable (qualité {a['ocr_score']:.0%}) : vérifiez chaque champ, ou choisissez « À vérifier plus tard ».", "warn"))
        q = a.get("scan_quality")
        self.rescan_settings = None
        if q and q.get("level") in ("faible", "moyen"):
            ql = label("📉 " + q["summary"], "warn"); ql.setWordWrap(True); lay.addWidget(ql)
            b_rs = QPushButton("🖨 Renumériser avec les réglages conseillés"); b_rs.setObjectName("secondary")
            b_rs.clicked.connect(lambda: (setattr(self, "rescan_settings", q["rescan"]), self.done(self.RESCAN))); lay.addWidget(b_rs)
        nd = a.get("near_dup")
        if nd:
            r_ = nd["row"]; why_ = " ; ".join(nd.get("reasons") or []) or "ressemblance du texte"; head_ = "⚠ Ce document est très probablement déjà archivé" if nd.get("level") == "tres_probable" else "ℹ Ce document ressemble à un document déjà archivé"
            nl_ = label(f"{head_} : « {r_['title']} » (importé le {(r_['imported_at'] or '')[:10]}). Raison : {why_}. S'il s'agit du même document, choisissez « Ignorer » ; sinon classez-le normalement.", "warn"); nl_.setWordWrap(True); lay.addWidget(nl_)
            b_nd = QPushButton("👁 Ouvrir le document déjà archivé"); b_nd.setObjectName("secondary"); b_nd.clicked.connect(lambda: open_path(r_["stored_path"])); lay.addWidget(b_nd)
        form = make_form()
        self.title = QLineEdit(a["title"]); self.category = QComboBox(); self.category.addItems(db.categories()); self.category.setCurrentText(a["category"])
        b_new = QPushButton("+"); b_new.setObjectName("secondary"); b_new.setFixedWidth(34); b_new.clicked.connect(self.new_cat)
        row = QHBoxLayout(); row.addWidget(self.category, 1); row.addWidget(b_new)
        self.doc_type = QLineEdit(a["doc_type"]); self.issuer = QLineEdit(a["issuer"]); self.number = QLineEdit(a["number"]); self.amount = QLineEdit(a["amount"])
        self.date = QLineEdit(a["date"]); self.date.setPlaceholderText("AAAA-MM-JJ"); self.year = QLineEdit(a["year"]); self.month = QLineEdit(a["month"])
        self.extra = {k: QLineEdit(v) for k, v in a["fields"].items()}
        form.addRow("Titre", self.title); form.addRow("Rangement", row); form.addRow("Type", self.doc_type)
        form.addRow("Émetteur", self.alt_row(self.issuer, [(x, x) for x in a.get("issuer_alts", [])], a["issuer"])); ncands = a.get("number_cands") or [{"value": x, "label": ""} for x in a.get("number_alts", [])]
        form.addRow("Numéro", self.alt_row(self.number, [((f"{x['value']}   ·   {x['label']}" if x.get("label") else x["value"]), x["value"]) for x in ncands], a["number"]))
        acands = a.get("amount_cands") or [{"value": x, "label": ""} for x in a.get("amount_alts", [])]
        amount_row = self.alt_row(self.amount, [((f"{x['value']}   ·   {x['label']}" if x.get("label") else x["value"]), x["value"]) for x in acands], a["amount"])
        b_pa = QPushButton("🎯 Sur le PDF"); b_pa.setObjectName("secondary"); b_pa.setToolTip("Sélectionner la valeur finale sur le PDF"); b_pa.clicked.connect(lambda: self.reselect_field("amount")); amount_row.layout().addWidget(b_pa)
        form.addRow("Valeur finale", amount_row)
        if a.get("amount_reason"):
            self.amount_note = label(a["amount_reason"], "warn" if a.get("amount_weak") else "muted"); self.amount_note.setWordWrap(True); form.addRow("", self.amount_note)
        dalts = [(((fr_date(d["iso"]) if d["iso"] else f"{d['month']}/{d['year']}") + (f"   ·   {d['ctx']}" if d.get("ctx") else "")), d) for d in a.get("date_alts", [])]
        date_row = self.alt_row(self.date, dalts, a["date"], self.pick_date)
        b_pick = QPushButton("🎯 Sur le PDF"); b_pick.setObjectName("secondary"); b_pick.setToolTip("Sélectionner la date sur le PDF"); b_pick.clicked.connect(self.reselect_date); date_row.layout().addWidget(b_pick)
        form.addRow("Date exacte", date_row)
        near_today = False
        try: near_today = bool(a.get("date")) and abs((datetime.date.fromisoformat(a["date"]) - datetime.date.today()).days) <= 2 and len(a.get("date_alts", [])) > 1
        except ValueError: pass
        reason = a.get("date_reason", "")
        if near_today: reason = "⚠ Date du jour : vérifiez qu'il ne s'agit pas de la date d'impression ou d'import. " + reason
        self.date_note = label(reason, "warn" if (near_today or a.get("date_weak")) else "muted"); self.date_note.setWordWrap(True)
        if reason: form.addRow("", self.date_note)
        form.addRow("Année", self.year); form.addRow("Mois", self.month)
        self.extra.setdefault("client", QLineEdit(""))
        client_row = self.alt_row(self.extra["client"], [(x, x) for x in a.get("client_alts", [])], self.extra["client"].text())
        b_pc = QPushButton("🎯 Sur le PDF"); b_pc.setObjectName("secondary"); b_pc.setToolTip("Sélectionner le client sur le PDF"); b_pc.clicked.connect(lambda: self.reselect_field("client")); client_row.layout().addWidget(b_pc)
        form.addRow("Client / destinataire", client_row)
        if a.get("client_reason") and self.extra["client"].text():
            self.client_note = label(a["client_reason"], "muted"); self.client_note.setWordWrap(True); form.addRow("", self.client_note)
        for k, w in self.extra.items():
            if k != "client": form.addRow(k, w)
        lay.addLayout(form); self.dest = label("", "muted"); lay.addWidget(self.dest)
        lay.addWidget(label("⚖ Durée de conservation légale (Service-Public.gouv.fr)", "h2"))
        f2 = make_form()
        self.rule_box = make_rule_box(a.get("rule_id", ""))
        self.event_edit = QLineEdit()
        rr = QHBoxLayout(); rr.addWidget(self.rule_box, 1)
        b_new_rule = QPushButton("＋"); b_new_rule.setObjectName("secondary"); b_new_rule.setFixedWidth(34); b_new_rule.setToolTip("Créer une règle personnelle (ex. licence de 1 an)")
        b_new_rule.clicked.connect(lambda: quick_new_rule(self, self.rule_box)); rr.addWidget(b_new_rule)
        f2.addRow("Règle", rr); f2.addRow("Date de l'événement", self.event_edit)
        lay.addLayout(f2); self.keep_lbl = label("", "muted"); lay.addWidget(self.keep_lbl)
        self.category.currentTextChanged.connect(self.preview); self.doc_type.textChanged.connect(self.preview); self.extra["client"].textChanged.connect(self.preview)
        for w in (self.date, self.year, self.month, self.issuer): w.textChanged.connect(self.preview)
        for w in (self.date, self.year, self.month, self.event_edit): w.textChanged.connect(self.keep_preview)
        self.rule_box.currentIndexChanged.connect(self.keep_preview)
        self.preview(); self.keep_preview()
        later_txt = "À vérifier plus tard" if a.get("low_conf") else "Classer plus tard"
        btns = QHBoxLayout()
        for txt, fn, sec in (("Retoucher le scan…", lambda: self.done(self.RETOUCH), True), ("Ignorer", self.reject, True), (later_txt, lambda: self.done(self.LATER), True), ("Classer ici", self.accept, False)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            btns.addWidget(b)
        rcol.addLayout(btns)

    def alt_row(self, edit, alts, current="", on_pick=None):
        """Champ + liste « autres propositions » trouvees dans le document (dates, emetteurs, numeros, valeurs)."""
        seen, items = {str(current)}, []
        for lab, val in alts:
            key = str(val if not isinstance(val, dict) else val.get("iso") or f"{val.get('month')}/{val.get('year')}")
            if key and key not in seen: seen.add(key); items.append((lab, val))
        box = QHBoxLayout(); box.setContentsMargins(0, 0, 0, 0); edit.setMinimumWidth(130); box.addWidget(edit, 1)
        if items:
            cb = QComboBox(); cb.setMinimumWidth(130); cb.setMinimumContentsLength(12); cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setToolTip("Autres propositions trouvées dans le document"); cb.addItem("Autres propositions…", None)
            for lab, val in items: cb.addItem(str(lab)[:60], val)
            cb.activated.connect(lambda i, cb=cb, edit=edit: (on_pick(cb.itemData(i)) if on_pick else edit.setText(str(cb.itemData(i)))) if cb.itemData(i) is not None else None)
            box.addWidget(cb)
        w = QWidget(); w.setLayout(box); return w

    def pick_date(self, d):
        self.date.setText(d["iso"] or ""); self.year.setText(d["year"]); self.month.setText(d["month"])

    def reselect_field(self, kind):
        """Resélection de la valeur finale ou du client : rectangle sur le PDF."""
        a = self.a
        path = a.get("work_path") if a.get("work_path") and Path(a["work_path"]).exists() else a["path"]
        dlg = PickDateDialog(self, path, a["original_name"], kind=kind)
        if dlg.exec() == QDialog.Accepted and dlg.result and dlg.result["value"]:
            (self.amount if kind == "amount" else self.extra["client"]).setText(dlg.result["value"])
            self.picked_zones["montant" if kind == "amount" else "client"] = (dlg.result["page"], dlg.result["n"])

    def reselect_date(self):
        """Resélection : on trace un rectangle autour de la bonne date sur le PDF ; Archiveo la lit et la met dans le champ."""
        a = self.a
        path = a.get("work_path") if a.get("work_path") and Path(a["work_path"]).exists() else a["path"]
        dlg = PickDateDialog(self, path, a["original_name"])
        if dlg.exec() == QDialog.Accepted and dlg.result:
            r = dlg.result
            self.date.setText(r["iso"] or ""); self.year.setText(r["year"]); self.month.setText(r["month"])
            self.picked_zones["date"] = (r["page"], r["n"]); self.date_note.setText("Date sélectionnée à la main sur le PDF : " + (fr_date(r["iso"]) if r["iso"] else f"{r['month']}/{r['year']}")); pass

    def new_cat(self):
        n, ok = QInputDialog.getText(self, "Nouveau rangement", "Nom :")
        if ok and self.db.add_category(n): self.category.addItem(n.strip()); self.category.setCurrentText(n.strip())

    def _ym(self):
        iso, y, mo = core.parse_date(self.date.text()) if self.date.text() else ("", "", "")
        year = self.year.text() or y; month = self.month.text() or mo
        return iso, year, (month.zfill(2) if month else "")

    def preview(self):
        _, y, m = self._ym()
        parts = [self.category.currentText()]
        if core.is_payslip(self.doc_type.text()): parts.append(core.recipient_dir_name(core.DIRS["lib"] / core.safe_name(self.category.currentText() or "Divers"), self.extra["client"].text()))
        parts.append(y if re.fullmatch(r"\d{4}", str(y or "")) else "Sans date")
        self.dest.setText("Destination : Bibliotheque / " + " / ".join(parts))

    def keep_preview(self):
        rule = core.get_rule(self.rule_box.currentData())
        iso, y, m = self._ym()
        self.event_edit.setEnabled(bool(rule) and rule["mode"] in ("years_event", "event_only"))
        self.event_edit.setPlaceholderText(f"AAAA-MM-JJ - {rule['evenement']}" if rule and rule.get("evenement") else "AAAA-MM-JJ (si la règle dépend d'un événement)")
        k = core.compute_keep(rule, iso or self.date.text(), y, m, self.event_edit.text())
        self.keep_lbl.setText(k["label"] + (f"\n{rule['precisions']}" if rule and rule.get("precisions") else ""))

    def values(self):
        iso, y, m = self._ym()
        return dict(title=self.title.text(), category=self.category.currentText(), doc_type=self.doc_type.text(), issuer=self.issuer.text(), number=self.number.text(),
                    amount=self.amount.text(), date=iso or self.date.text(), year=y, month=m, layout=core.DEFAULT_LAYOUT,
                    rule_id=self.rule_box.currentData() or "", event_date=self.event_edit.text().strip(),
                    fields={k: w.text() for k, w in self.extra.items()})


def make_rule_box(selected=""):
    box = QComboBox(); box.setMaxVisibleItems(22)
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); box.setMinimumContentsLength(46)
    box.addItem("(Aucune règle de conservation)", "")
    for r in core.rules(): box.addItem(f"{r['theme']} - {r['nom']}", r["id"])
    box.setCurrentIndex(max(0, box.findData(selected)))
    return box


def refill_rule_box(box, selected=""):
    box.blockSignals(True); box.clear(); box.addItem("(Aucune règle de conservation)", "")
    for r in core.rules():
        box.addItem(f"{r['theme']} - {r['nom']}", r["id"])
    box.setCurrentIndex(max(0, box.findData(selected))); box.blockSignals(False)


def quick_new_rule(parent, box):
    """Cree une regle personnelle (ex. « Licence : 1 an ») et la selectionne dans la liste."""
    dlg = RuleEditDialog(parent, None)
    if dlg.exec() != QDialog.Accepted:
        return None
    v = dlg.values()
    rid = core.custom_rule_save("", v["theme"], v["nom"], v["mots"], v["mode"], v["annees"], v["jours"], v["evenement"], v["rangement"])
    refill_rule_box(box, rid)
    return rid


class RuleEditDialog(QDialog):
    """Modification de la duree d'une regle de conservation (officielle : modifiable et retablissable ; personnelle : creation / edition)."""

    def __init__(self, parent, rule=None):
        super().__init__(parent); self.rule = rule; self.setWindowTitle("Règle de conservation" + (" personnelle" if (not rule or rule.get("custom")) else " (modification de la durée)")); self.setMinimumWidth(680)
        lay = QVBoxLayout(self); custom = (not rule) or rule.get("custom")
        if rule and not custom:
            off = rule.get("officiel") or {}
            lay.addWidget(label(f"Valeur officielle (Service-Public.gouv.fr) : {off.get('duree', '')}", "step"))
            if rule.get("precisions"): lay.addWidget(label(rule["precisions"], "muted"))
        f = make_form()
        self.theme = QLineEdit(rule["theme"] if rule else "Personnel"); self.nom = QLineEdit(rule["nom"] if rule else "")
        self.mode = QComboBox()
        for k, v in core.RULE_MODES.items(): self.mode.addItem(v, k)
        self.mode.setCurrentIndex(max(0, self.mode.findData(rule["mode"] if rule else "years_doc")))
        self.years = QSpinBox(); self.years.setRange(0, 99); self.years.setValue(int(rule.get("annees") or 0) if rule else 5)
        self.days = QSpinBox(); self.days.setRange(0, 400); self.days.setValue(int(rule.get("jours") or 0) if rule else 0)
        self.event = QLineEdit(rule.get("evenement") or "" if rule else ""); self.event.setPlaceholderText("ex. clôture du compte (pour les durées à partir d'un événement)")
        self.words = QLineEdit(", ".join(rule.get("mots", [])) if rule else ""); self.words.setPlaceholderText("mots qui identifient ce document, séparés par des virgules")
        self.cat = QComboBox(); self.cat.setEditable(True); self.cat.addItems(["Divers", "Banque", "Assurance", "Impôts", "Factures", "Contrats", "Fiches de paie"])
        if rule: self.cat.setCurrentText(rule.get("rangement", "Divers"))
        if custom: f.addRow("Thème", self.theme); f.addRow("Type de document", self.nom)
        else: f.addRow("Type de document", label(rule["nom"], "muted"))
        f.addRow("Mode de calcul", self.mode); f.addRow("Années", self.years); f.addRow("Jours en plus", self.days); f.addRow("Événement de départ", self.event); f.addRow("Mots-clés de détection", self.words)
        if custom: f.addRow("Rangement conseillé", self.cat)
        lay.addLayout(f); self.preview = label("", "step"); lay.addWidget(self.preview)
        for w in (self.mode,): w.currentIndexChanged.connect(self.update_preview)
        for w in (self.years, self.days): w.valueChanged.connect(self.update_preview)
        self.event.textChanged.connect(self.update_preview); self.update_preview()
        r = QHBoxLayout(); b1 = QPushButton("Enregistrer"); b1.clicked.connect(self.check); b2 = QPushButton("Annuler"); b2.setObjectName("secondary"); b2.clicked.connect(self.reject); r.addStretch(); r.addWidget(b2); r.addWidget(b1); lay.addLayout(r)

    def values(self):
        return dict(mode=self.mode.currentData(), annees=self.years.value(), jours=self.days.value(), evenement=self.event.text().strip(), mots=core.split_tags(self.words.text()),
                    theme=self.theme.text().strip(), nom=self.nom.text().strip(), rangement=self.cat.currentText().strip() or "Divers")

    def update_preview(self):
        v = self.values(); self.preview.setText("Durée appliquée : " + core.describe_duration(v))

    def check(self):
        if (not self.rule or self.rule.get("custom")) and not self.nom.text().strip(): QMessageBox.warning(self, "Règle", "Donnez un nom au type de document."); return
        if not core.split_tags(self.words.text()) and (not self.rule or self.rule.get("custom")): QMessageBox.warning(self, "Règle", "Indiquez au moins un mot-clé de détection."); return
        self.accept()


class ApplyCategoryRuleDialog(QDialog):
    def __init__(self, parent, category):
        super().__init__(parent); self.setWindowTitle(f"Règle de conservation - {category}"); self.setMinimumWidth(560)
        lay = QVBoxLayout(self); lay.addWidget(label(category, "h2"))
        lay.addWidget(label("La règle choisie s'applique à tous les documents de ce rangement. Les dates fixées à la main sont remplacées, sauf si vous cochez « seulement les documents sans règle ».", "muted"))
        f = make_form(); self.rule_box = make_rule_box(""); rr = QHBoxLayout(); rr.addWidget(self.rule_box, 1)
        b = QPushButton("＋"); b.setObjectName("secondary"); b.setFixedWidth(34); b.clicked.connect(lambda: quick_new_rule(self, self.rule_box)); rr.addWidget(b)
        self.event_edit = QLineEdit(); self.event_edit.setPlaceholderText("AAAA-MM-JJ (si la règle part d'un événement)")
        self.only_unset = QCheckBox("Seulement les documents qui n'ont pas encore de règle"); f.addRow("Règle", rr); f.addRow("Date de l'événement", self.event_edit); f.addRow("", self.only_unset); lay.addLayout(f)
        r = QHBoxLayout(); r.addStretch(); c_ = QPushButton("Annuler"); c_.setObjectName("secondary"); c_.clicked.connect(self.reject); ok = QPushButton("Appliquer au rangement"); ok.clicked.connect(self.accept); r.addWidget(c_); r.addWidget(ok); lay.addLayout(r)


_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
FIELD_FR = {"amount": "valeur finale", "client": "client", "number": "numéro", "issuer": "émetteur"}


class PickDateDialog(QDialog):
    """Resélection sur le PDF : on trace un rectangle autour de la bonne date (ou de la valeur finale, ou du client) ; Archiveo lit la zone (texte du PDF ou OCR)."""
    KINDS = {"date": ("la date", "la date du document (pas la date d'impression ni l'échéance)"), "amount": ("la valeur finale", "le montant final (total à payer, net à payer, nouveau solde...)"),
             "client": ("le client", "le nom du client ou du destinataire (sans l'adresse)"), "number": ("le numéro", "le numéro du document (facture, contrat, dossier...)"),
             "issuer": ("l'émetteur", "le nom de l'émetteur (société ou organisme)")}

    def __init__(self, parent, path, name="", kind="date"):
        super().__init__(parent); self.result = None; self.rect_n = None; self.kind = kind
        short, long_ = self.KINDS[kind]
        self.setWindowTitle(f"Sélectionner {short} sur le PDF - " + str(name)); fit_screen(self, 1280, 860, 900, 600)
        self.doc = fitz.open(str(path)); self.canvas = PageCanvas(self.doc); self.canvas.view.drawn.connect(self.on_drawn)
        self.nav = PageBar(len(self.doc)); self.nav.cb_last.setVisible(False); self.nav.changed.connect(self.on_page)
        left = QVBoxLayout(); left.addWidget(self.nav); left.addWidget(self.canvas.view, 1)
        side = QVBoxLayout(); side.addWidget(label(f"Tracez un rectangle autour de {short}", "h2"))
        side.addWidget(label(f"Avec la souris, entourez {long_}. Archiveo lit le texte de la zone et vous montre ce qu'il a compris. Vous pouvez recommencer autant de fois que nécessaire. Ctrl + molette pour zoomer.", "muted"))
        self.read_lbl = label("Aucune zone tracée.", "step"); self.read_lbl.setWordWrap(True); side.addWidget(self.read_lbl)
        side.addStretch()
        self.b_ok = QPushButton("✔ Utiliser cette valeur"); self.b_ok.setEnabled(False); self.b_ok.clicked.connect(self.accept)
        b_no = QPushButton("Annuler"); b_no.setObjectName("secondary"); b_no.clicked.connect(self.reject); side.addWidget(self.b_ok); side.addWidget(b_no)
        wrap = QWidget(); wrap.setLayout(side); wrap.setFixedWidth(380)
        lay = QHBoxLayout(self); lay.addLayout(left, 1); lay.addWidget(wrap)

    def showEvent(self, e):
        super().showEvent(e); self.canvas.fit()

    def on_page(self, i):
        self.canvas.show_page(i); self.result = None; self.b_ok.setEnabled(False); self.read_lbl.setText("Aucune zone tracée sur cette page.")

    def done(self, r):
        try: self.doc.close()
        except Exception: pass
        super().done(r)

    def on_drawn(self, r):
        n = self.canvas.norm(r); page = self.doc[self.canvas.page]
        rect = fitz.Rect(page.rect.x0 + n[0] * page.rect.width, page.rect.y0 + n[1] * page.rect.height, page.rect.x0 + n[2] * page.rect.width, page.rect.y0 + n[3] * page.rect.height)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: text, ocr = core.zone_text(page, rect)
        finally: QApplication.restoreOverrideCursor()
        self.canvas.show_page(self.canvas.page); self.canvas.add_rect({"date": "date", "amount": "montant", "client": "client", "number": "numero", "issuer": "emetteur"}[self.kind], "Zone", n)
        suffix = " (OCR)" if ocr else ""
        if self.kind == "date":
            iso, y, mo = core.best_date(core.normalize_ocr_numbers(text))
            if not y: iso, y, mo = core.parse_date(core.normalize_ocr_numbers(text))
            ok = bool(y); self.result = {"iso": iso, "year": y, "month": mo, "value": iso, "page": self.nav.i, "n": n, "text": text} if ok else None
            shown = (fr_date(iso) if iso else f"{mo}/{y}") if ok else ""
        elif self.kind == "amount":
            v = core.amount_from_text(text); ok = bool(v)
            self.result = {"value": v, "page": self.nav.i, "n": n, "text": text} if ok else None; shown = v
        elif self.kind == "number":
            v = core._clean_number((text or "").split()[-1] if (text or "").split() else ""); v = v or core._clean_number(re.sub(r"\s+", "", text or "")); ok = bool(v)
            self.result = {"value": v, "page": self.nav.i, "n": n, "text": text} if ok else None; shown = v
        elif self.kind == "issuer":
            v = re.sub(r"\s+", " ", text or "").strip(" :-.")[:60]; ok = len(v) >= 2 and not re.search(r"\d{4,}", v)
            self.result = {"value": v, "page": self.nav.i, "n": n, "text": text} if ok else None; shown = v
        else:
            v = core.client_from_text(text); ok = bool(v)
            self.result = {"value": v, "page": self.nav.i, "n": n, "text": text} if ok else None; shown = v
        self.b_ok.setEnabled(ok)
        if ok: self.read_lbl.setText(f"Texte lu : « {text[:80]} »{suffix}\nCompris : {shown}")
        else: self.read_lbl.setText(f"Texte lu : « {text[:80] or '(rien)'} »{suffix}\nRien d'exploitable dans cette zone : entourez uniquement {self.KINDS[self.kind][0]}, ou recommencez avec une zone un peu plus large.")


class FieldFixDialog(QDialog):
    """Corriger la valeur finale ou le client d'un document deja classe : choisir parmi les candidats lus dans le PDF, saisir, ou entourer sur le PDF."""
    NAMES = {"amount": ("la valeur finale", "Valeur finale", "ex. 1 234,56"), "client": ("le client", "Client / destinataire", "ex. Claire DUPONT"),
             "number": ("le numéro", "Numéro", "ex. FA-2025-004512"), "issuer": ("l'émetteur", "Émetteur", "ex. EDF SA")}

    def __init__(self, parent, db, doc, field):
        super().__init__(parent); self.db, self.doc, self.field, self.result_value, self.picked = db, doc, field, None, None
        short, title, example = self.NAMES[field]
        self.setWindowTitle(f"Corriger {short} - " + str(doc["title"] or "")); fit_screen(self, 1280, 820, 980, 600)
        cur = {"amount": doc["amount"], "number": doc["number"], "issuer": doc["issuer"]}.get(field) or (core.doc_client(doc) if field == "client" else "")
        outer = QHBoxLayout(self)
        self.preview = ComparePdfPreview(); orig = doc["original_path"] if doc["original_path"] and Path(doc["original_path"]).exists() else None; self.preview.load(doc["stored_path"], orig); outer.addWidget(self.preview, 5)
        side = QVBoxLayout(); side.addWidget(label(f"Quel est {short} ?", "h2"))
        side.addWidget(label(f"Valeur actuelle : {cur or '(aucune)'}.  Choisissez dans la liste, saisissez-la, ou entourez-la sur le PDF. Archiveo apprend le libellé qui la précède et écarte celui de la mauvaise valeur pour ce style / cet émetteur.", "muted"))
        self.lst = QListWidget(); side.addWidget(self.lst, 1)
        for d in db.doc_field_candidates(doc["id"], field):
            flag = "   [libellé appris]" if d.get("hint") else ("   [libellé écarté]" if d.get("anti") else "")
            it = QListWidgetItem(f"{d['value']}   ·   {d.get('label') or 'sans libellé'}{flag}"); it.setData(Qt.UserRole, d["value"]); self.lst.addItem(it)
        if not self.lst.count(): side.addWidget(label("Rien de lisible dans le texte de ce document : entourez-le sur le PDF ou saisissez-le.", "warn"))
        self.lst.itemDoubleClicked.connect(lambda *_: self.apply())
        b_sel = QPushButton("🎯 Sélectionner sur le PDF"); b_sel.setObjectName("secondary"); b_sel.clicked.connect(self.reselect); side.addWidget(b_sel)
        self.manual = QLineEdit(); self.manual.setPlaceholderText(f"ou saisissez : {example}"); side.addWidget(self.manual)
        b1 = QPushButton("✔ Appliquer"); b1.clicked.connect(self.apply); b2 = QPushButton("Annuler"); b2.setObjectName("secondary"); b2.clicked.connect(self.reject)
        side.addWidget(b1); side.addWidget(b2)
        wrap = QWidget(); wrap.setLayout(side); wrap.setFixedWidth(470); outer.addWidget(wrap)

    def reselect(self):
        if core.fitz is None: return
        dlg = PickDateDialog(self, self.doc["stored_path"], self.doc["title"], kind=self.field if self.field in ("amount", "client", "number", "issuer") else "client")
        if dlg.exec() == QDialog.Accepted and dlg.result and dlg.result["value"]:
            self.picked = (dlg.result["page"], dlg.result["n"]); self.manual.setText(dlg.result["value"])

    def apply(self):
        val = self.manual.text().strip()
        if not val:
            it = self.lst.currentItem(); val = it.data(Qt.UserRole) if it else ""
        if self.field == "amount" and val:
            v = core.amount_from_text(val)
            if not v: QMessageBox.warning(self, "Valeur", "Montant non reconnu : utilisez par exemple 1 234,56."); return
            val = v
        if not val: QMessageBox.information(self, "Correction", "Choisissez une valeur dans la liste, saisissez-la ou sélectionnez-la sur le PDF."); return
        self.result_value = val; self.accept()


class DateFixDialog(QDialog):
    """Corriger la date d'un document deja classe en choisissant la bonne date parmi celles lues dans le PDF, en la saisissant ou en la selectionnant sur le PDF."""

    def __init__(self, parent, db, doc):
        super().__init__(parent); self.db, self.doc, self.result_iso, self.picked = db, doc, None, None
        self.setWindowTitle("Corriger la date - " + str(doc["title"] or "")); fit_screen(self, 1280, 820, 980, 600)
        outer = QHBoxLayout(self)
        self.preview = ComparePdfPreview(); orig = doc["original_path"] if doc["original_path"] and Path(doc["original_path"]).exists() else None; self.preview.load(doc["stored_path"], orig); outer.addWidget(self.preview, 5)
        side = QVBoxLayout(); side.addWidget(label("Quelle est la bonne date du document ?", "h2"))
        side.addWidget(label(f"Date actuelle : {fr_date(doc['doc_date']) if doc['doc_date'] else '(aucune)'}.  Regardez le PDF à gauche, puis choisissez la date lue dans le texte, saisissez-la, ou entourez-la sur le PDF. Archiveo apprend le libellé qui précède la bonne date et écarte celui de la mauvaise pour ce style / cet émetteur.", "muted"))
        self.lst = QListWidget(); side.addWidget(self.lst, 1)
        for d in db.doc_date_candidates(doc["id"]):
            lab = fr_date(d["iso"]) if d["iso"] else f"{d['month']}/{d['year']}"
            flag = "   [libellé appris]" if d.get("hint") else ("   [libellé écarté]" if d.get("anti") else ("   [impression / import ?]" if d.get("recent") or d.get("stamp") else ""))
            it = QListWidgetItem(f"{lab}   ·   {d.get('ctx') or 'sans libellé'}{flag}"); it.setData(Qt.UserRole, d["iso"]); self.lst.addItem(it)
        if not self.lst.count(): side.addWidget(label("Aucune date lisible dans le texte de ce document : entourez-la sur le PDF ou saisissez-la.", "warn"))
        self.lst.itemDoubleClicked.connect(lambda *_: self.apply())
        b_sel = QPushButton("🎯 Sélectionner la date sur le PDF"); b_sel.setObjectName("secondary"); b_sel.clicked.connect(self.reselect); side.addWidget(b_sel)
        self.manual = QLineEdit(); self.manual.setPlaceholderText("ou saisissez la date : JJ/MM/AAAA"); side.addWidget(self.manual)
        b1 = QPushButton("✔ Appliquer cette date"); b1.clicked.connect(self.apply); b2 = QPushButton("Annuler"); b2.setObjectName("secondary"); b2.clicked.connect(self.reject)
        side.addWidget(b1); side.addWidget(b2)
        wrap = QWidget(); wrap.setLayout(side); wrap.setFixedWidth(470); outer.addWidget(wrap)

    def reselect(self):
        if core.fitz is None: return
        dlg = PickDateDialog(self, self.doc["stored_path"], self.doc["title"])
        if dlg.exec() == QDialog.Accepted and dlg.result and dlg.result["iso"]:
            self.picked = (dlg.result["page"], dlg.result["n"]); self.manual.setText(fr_date(dlg.result["iso"]))

    def apply(self):
        iso = parse_fr_date(self.manual.text()) if self.manual.text().strip() else None
        if self.manual.text().strip() and not iso: QMessageBox.warning(self, "Date", "Date non reconnue : utilisez le format JJ/MM/AAAA."); return
        if not iso:
            it = self.lst.currentItem()
            iso = it.data(Qt.UserRole) if it else None
        if not iso: QMessageBox.information(self, "Date", "Choisissez une date dans la liste, saisissez-la ou sélectionnez-la sur le PDF."); return
        self.result_iso = iso; self.accept()


class LearningDialog(QDialog):
    """Ce qu'Archiveo a appris sur les dates : taux de reussite, libelles appris, libelles ecartes (modifiables)."""

    def __init__(self, parent, db):
        super().__init__(parent); self.db = db; self.field = "date"; self.setWindowTitle("Apprentissage de la reconnaissance"); fit_screen(self, 900, 640)
        lay = QVBoxLayout(self)
        top = QHBoxLayout(); top.addWidget(label("Champ :", "h2")); self.field_box = QComboBox()
        for k_, v_ in (("date", "Date du document"), ("amount", "Valeur finale"), ("client", "Client / destinataire"), ("number", "Numéro de document"), ("issuer", "Émetteur (lectures refusées)")): self.field_box.addItem(v_, k_)
        self.field_box.currentIndexChanged.connect(self.on_field); top.addWidget(self.field_box); top.addStretch(); lay.addLayout(top)
        self.stats = label("", "step"); self.stats.setWordWrap(True); lay.addWidget(self.stats)
        lay.addWidget(label("Chaque valeur que vous confirmez ou corrigez fait évoluer la reconnaissance : le libellé de la bonne valeur (« Date de facture », « Solde restant dû », « Patient »...) est appris pour le style et pour l'émetteur ; le libellé d'une valeur refusée est écarté. Vous pouvez ajuster ces listes à la main.", "muted"))
        self.tabs = QTabWidget(); lay.addWidget(self.tabs, 1); self.tables = {}
        for key, title in (("hint", "Libellés appris (favorisés)"), ("anti", "Libellés écartés (déconseillés)")):
            w = QWidget(); v = QVBoxLayout(w); t = QTableWidget(0, 3); t.setHorizontalHeaderLabels(["Style / émetteur", "Libellé", "Confirmations"])
            t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setSelectionBehavior(QAbstractItemView.SelectRows); v.addWidget(t, 1)
            r = QHBoxLayout(); ba = QPushButton("＋ Ajouter un libellé..."); ba.clicked.connect(lambda _=False, k=key: self.add(k)); bd = QPushButton("Supprimer"); bd.setObjectName("secondary"); bd.clicked.connect(lambda _=False, k=key: self.delete(k))
            r.addWidget(ba); r.addWidget(bd); r.addStretch(); v.addLayout(r); self.tabs.addTab(w, title); self.tables[key] = t
        r = QHBoxLayout(); br = QPushButton("Tout réinitialiser"); br.setObjectName("danger"); br.clicked.connect(self.reset); bc = QPushButton("Fermer"); bc.clicked.connect(self.accept); r.addWidget(br); r.addStretch(); r.addWidget(bc); lay.addLayout(r)
        self.fill()

    def on_field(self):
        self.field = self.field_box.currentData(); self.fill()

    def fill(self):
        s = self.db.field_stats(self.field)
        self.stats.setText("Pas encore de retour : validez des documents pour que l'apprentissage démarre." if not s["total"] else
                           f"Sur les {s['total']} derniers documents suivis : {s['ok']} bonnes du premier coup, {s['corrected']} corrigées → réussite {s['rate']:.0%} (30 derniers : {s['recent_rate']:.0%}).   Libellés appris : {s['hints']}   ·   écartés : {s['anti']}")
        for key, anti in (("hint", False), ("anti", True)):
            t = self.tables[key]; t.setRowCount(0)
            for r in self.db.hint_rows(anti, self.field):
                i = t.rowCount(); t.insertRow(i)
                for j, v in enumerate((r["who"], r["hint"], str(r["n"]))):
                    it = QTableWidgetItem(v); it.setData(Qt.UserRole, (r["scope"], r["key"], r["hint"])); t.setItem(i, j, it)

    def add(self, key):
        opts = ["Émetteur : " + x for x in self.db.known_issuers()] + ["Style : " + t["name"] for t in self.db.templates()]
        if not opts: QMessageBox.information(self, "Libellé", "Aucun émetteur ni style connu pour le moment."); return
        who, ok = QInputDialog.getItem(self, "Libellé de date", "Pour quel émetteur ou style ?", opts, 0, False)
        if not ok: return
        txt, ok = QInputDialog.getText(self, "Libellé", {"date": "Texte qui précède la date (ex. « Date de facture ») :", "amount": "Texte qui précède la valeur finale (ex. « Solde restant dû ») :", "client": "Texte qui précède le client (ex. « Patient ») :", "number": "Texte qui précède le numéro (ex. « N° de police ») :", "issuer": "Lecture d'émetteur à refuser (nom tel que lu) :"}[self.field])
        if not ok or not txt.strip(): return
        if who.startswith("Style : "):
            tid = next((t["id"] for t in self.db.templates() if t["name"] == who[8:]), None); scope, k = "style", tid
        else: scope, k = "issuer", who[10:]
        if not self.db.hint_add(scope, k, txt, key == "anti", self.field): QMessageBox.warning(self, "Libellé", "Libellé trop court (4 lettres minimum)."); return
        self.fill()

    def delete(self, key):
        t = self.tables[key]; it = t.item(t.currentRow(), 0)
        if not it: return
        scope, k, hint = it.data(Qt.UserRole); self.db.hint_delete(scope, k, hint, key == "anti", self.field); self.fill()

    def reset(self):
        if QMessageBox.question(self, "Apprentissage", "Effacer tous les libellés appris et écartés, et l'historique des dates validées ?") != QMessageBox.Yes: return
        self.db.reset_date_learning(); self.fill()


class RetentionEditDialog(QDialog):
    def __init__(self, parent, doc):
        super().__init__(parent); self.doc = doc
        self.setWindowTitle("Conservation légale du document"); self.setMinimumWidth(620)
        lay = QVBoxLayout(self); lay.addWidget(label(doc["title"], "h2"))
        f = make_form(); self.rule_box = make_rule_box(doc["rule_id"] or ""); self.event_edit = QLineEdit(doc["event_date"] or "")
        rr = QHBoxLayout(); rr.addWidget(self.rule_box, 1)
        b_new_rule = QPushButton("＋"); b_new_rule.setObjectName("secondary"); b_new_rule.setFixedWidth(34); b_new_rule.setToolTip("Créer une règle personnelle (ex. licence de 1 an)")
        b_new_rule.clicked.connect(lambda: (quick_new_rule(self, self.rule_box), self.update_info())); rr.addWidget(b_new_rule)
        f.addRow("Règle", rr); f.addRow("Date de l'événement", self.event_edit)
        manual = bool(doc["keep_manual"]) if "keep_manual" in doc.keys() else False
        self.custom_cb = QCheckBox("Fixer moi-même la date de fin de conservation (ignore la règle et les recalculs)"); self.custom_cb.setChecked(manual)
        self.custom_edit = QLineEdit(fr_date(doc["keep_until"]) if manual and doc["keep_until"] else ""); self.custom_edit.setPlaceholderText("JJ/MM/AAAA")
        f.addRow(self.custom_cb); f.addRow("Conserver jusqu'au", self.custom_edit); lay.addLayout(f)
        self.custom_cb.toggled.connect(self.update_info); self.custom_edit.textChanged.connect(self.update_info)
        self.info = label("", "muted"); lay.addWidget(self.info)
        self.rule_box.currentIndexChanged.connect(self.update_info); self.event_edit.textChanged.connect(self.update_info); self.update_info()
        r = QHBoxLayout(); b1 = QPushButton("Enregistrer"); b1.clicked.connect(self.accept); b2 = QPushButton("Annuler"); b2.setObjectName("secondary"); b2.clicked.connect(self.reject)
        r.addWidget(b1); r.addWidget(b2); lay.addLayout(r)

    def update_info(self):
        rule = core.get_rule(self.rule_box.currentData())
        self.event_edit.setPlaceholderText(f"AAAA-MM-JJ - {rule['evenement']}" if rule and rule.get("evenement") else "AAAA-MM-JJ")
        k = core.compute_keep(rule, self.doc["doc_date"], self.doc["year"], self.doc["month"], self.event_edit.text())
        self.custom_edit.setEnabled(self.custom_cb.isChecked())
        if self.custom_cb.isChecked():
            iso = parse_fr_date(self.custom_edit.text())
            k = {"label": f"Date fixée à la main : {fr_date(iso)}" if iso else "Saisissez la date (JJ/MM/AAAA)."}
        self.info.setText(k["label"] + (f"\n{rule['precisions']}" if rule and rule.get("precisions") else ""))

    def custom_until(self):
        return parse_fr_date(self.custom_edit.text()) if self.custom_cb.isChecked() else None


class SettingsDialog(QDialog):
    def __init__(self, parent, settings, ocr_callback):
        super().__init__(parent); self.settings = settings
        self.setWindowTitle("Paramètres d'Archiveo"); self.setMinimumWidth(660)
        lay = QVBoxLayout(self)
        form = make_form()
        self.user = QLineEdit(str(settings.value("user", "")))
        self.strict = QComboBox()
        self.strict.addItem("Stricte : reconnaissance automatique à 90 % et plus (recommandé)", "0.90")
        self.strict.addItem("Standard : à partir de 80 %", "0.80")
        self.strict.addItem("Souple : à partir de 70 %", "0.70")
        self.strict.setCurrentIndex(max(0, self.strict.findData(str(settings.value("style_strict", "0.90")))))
        self.mode = QComboBox()
        self.mode.addItem("Automatique : nettoyer seulement les scans mal lus (recommandé)", "auto")
        self.mode.addItem("Toujours nettoyer les scans (plus lent, plus complet)", "always")
        self.mode.addItem("Jamais : lecture brute des scans", "never")
        self.mode.setCurrentIndex(max(0, self.mode.findData(str(settings.value("scan_mode", "auto")))))
        self.engine = QComboBox()
        self.engine.addItem("Automatique : IA si installée, sinon Tesseract (recommandé)", "auto")
        self.engine.addItem("IA uniquement (RapidOCR)", "ai")
        self.engine.addItem("Tesseract uniquement", "tesseract")
        self.engine.setCurrentIndex(max(0, self.engine.findData(str(settings.value("ocr_engine", "auto")))))
        self.prec = QComboBox()
        self.prec.addItem("Standard (rapide, modèles légers)", "standard"); self.prec.addItem("Précise (détection par modèle serveur)", "precise"); self.prec.addItem("Maximale (modèles les plus puissants disponibles, plus lents)", "max")
        self.prec.setCurrentIndex(max(0, self.prec.findData(str(settings.value("ai_precision", "standard")))))
        self.searchable = QCheckBox("Archiver la version nettoyée avec texte OCR (très joli scan, consultable) - l'original est conservé dans Data\\Originaux")
        self.searchable.setChecked(str(settings.value("archive_enhanced", "true")).lower() == "true")
        self.francs = QCheckBox("Convertir en euros les montants en francs détectés (1 € = 6,55957 F)")
        self.francs.setChecked(str(settings.value("convert_francs", "true")).lower() == "true")
        self.redirect = QCheckBox("Style inconnu : me proposer d'abord mes styles connus (le plus proche en premier) avant de créer un nouveau style")
        self.redirect.setChecked(str(settings.value("redirect_unknown", "true")).lower() == "true")
        self.theme_c = QComboBox(); self.theme_c.addItems(list(THEMES)); self.theme_c.setCurrentText(str(settings.value("theme", "Turquoise")))
        self.alert_c = QComboBox()
        for k_, v_ in (("toast", "Notification Windows"), ("window", "Fenêtre"), ("none", "Aucun")): self.alert_c.addItem(v_, k_)
        self.alert_c.setCurrentIndex(max(0, self.alert_c.findData(str(settings.value("alerts_mode", "toast")))))
        form.addRow("Votre prénom", self.user); form.addRow("Thème de couleurs", self.theme_c); form.addRow("Rappel des échéances au démarrage", self.alert_c); form.addRow("Exigence des styles", self.strict); form.addRow("Moteur OCR", self.engine); form.addRow("Précision de l'IA", self.prec); form.addRow("Mode vieux scans", self.mode)
        lay.addLayout(form); lay.addWidget(self.searchable); lay.addWidget(self.francs); lay.addWidget(self.redirect)
        lay.addWidget(label("Emplacement des données (base, documents, originaux, sauvegardes)", "h2"))
        self.data_lbl = label(str(core.DATA) + ("   (personnalisé)" if core.DATA_CUSTOM else "   (par défaut)"), "muted"); self.data_lbl.setWordWrap(True); self.data_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse); lay.addWidget(self.data_lbl)
        rowd = QHBoxLayout()
        for txt, fn in (("📁 Changer l'emplacement...", lambda: parent.change_data_folder()), ("Utiliser un dossier existant...", lambda: parent.use_existing_folder()), ("Ouvrir le dossier", lambda: open_path(core.DATA))):
            bd_ = QPushButton(txt); bd_.setObjectName("secondary"); bd_.clicked.connect(fn); rowd.addWidget(bd_)
        rowd.addStretch(); lay.addLayout(rowd)
        lay.addWidget(label("Exigence des styles : en dessous du seuil, Archiveo demande confirmation (jusqu'à 25 points plus bas) ou lance l'assistant d'apprentissage. Chaque confirmation « même style » rend le style plus précis : il atteint ensuite 90 % et plus tout seul.", "muted"))
        lay.addWidget(label("Le mode vieux scans redresse les pages, uniformise le fond, renforce le contraste et teste plusieurs lectures. L'original n'est jamais modifié.", "muted"))
        self.ai_lbl = label("", "muted"); lay.addWidget(self.ai_lbl); self.refresh_ai()
        r = QHBoxLayout()
        b_ai = QPushButton("Préparer l'IA"); b_ai.setObjectName("secondary"); b_ai.clicked.connect(self.prepare_ai)
        b_ocr = QPushButton("Installer / réparer l'OCR français"); b_ocr.setObjectName("secondary"); b_ocr.clicked.connect(ocr_callback)
        b_ok = QPushButton("Enregistrer"); b_ok.clicked.connect(self.save); b_no = QPushButton("Annuler"); b_no.setObjectName("secondary"); b_no.clicked.connect(self.reject)
        r.addWidget(b_ai); r.addWidget(b_ocr); r.addStretch(); r.addWidget(b_ok); r.addWidget(b_no); lay.addLayout(r)

    def refresh_ai(self):
        if not core.ai_installed(): self.ai_lbl.setText("IA : le module RapidOCR n'est pas installé (compilation sans l'IA) : Tesseract est utilisé.")
        elif core._AI["engine"] is not None: self.ai_lbl.setText(f"IA : prête - {core._AI['label']}.")
        elif core._AI["failed"]: self.ai_lbl.setText("IA : indisponible (" + (core._AI.get("error") or "voir le journal") + "). Vérifiez Internet puis cliquez sur « Préparer l'IA ».")
        else: self.ai_lbl.setText("IA : installée, chargée au premier usage. « Préparer l'IA » charge (et télécharge si besoin) les modèles maintenant.")

    def prepare_ai(self):
        self.ai_lbl.setText("IA : chargement des modèles..."); QApplication.setOverrideCursor(Qt.WaitCursor)
        try: core._AI["failed"] = False; core.get_ai_engine()
        finally: QApplication.restoreOverrideCursor()
        self.refresh_ai()

    def save(self):
        s = self.settings
        if self.user.text().strip(): s.setValue("user", self.user.text().strip())
        s.setValue("style_strict", self.strict.currentData())
        s.setValue("scan_mode", self.mode.currentData())
        s.setValue("archive_enhanced", "true" if self.searchable.isChecked() else "false"); s.setValue("ocr_engine", self.engine.currentData()); s.setValue("ai_precision", self.prec.currentData())
        s.setValue("convert_francs", "true" if self.francs.isChecked() else "false"); s.setValue("redirect_unknown", "true" if self.redirect.isChecked() else "false")
        s.setValue("alerts_mode", self.alert_c.currentData())
        par = self.parent()
        if par is not None and hasattr(par, "theme_box") and self.theme_c.currentText() != str(s.value("theme", "Turquoise")): par.theme_box.setCurrentText(self.theme_c.currentText())
        self.accept()


class ClientsDialog(QDialog):
    """Destinataires : regroupe les graphies differentes d'une meme personne (« Clair DUPONT », « DUPONT Claire », « Mme Claire Dupont »...)."""
    def __init__(self, parent, db):
        super().__init__(parent); self.db = db
        self.setWindowTitle("Destinataires"); fit_screen(self, 900, 640, 680, 460)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Destinataires", "h1"))
        intro = label("Une même personne peut être écrite de plusieurs façons (faute de lecture, ordre prénom / nom, majuscules). Sélectionnez les graphies identiques puis « Fusionner la sélection » : tous les documents reçoivent le nom choisi, les fiches de paie rejoignent le dossier de ce nom, et les anciennes graphies sont mémorisées pour les prochains documents. Une copie de la base est faite avant.", "muted"); intro.setWordWrap(True); lay.addWidget(intro)
        self.table = QTableWidget(0, 4); self.table.setHorizontalHeaderLabels(["Destinataire", "Documents", "Fiches de paie", "Regroupement suggéré"]); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setSelectionMode(QAbstractItemView.ExtendedSelection); lay.addWidget(self.table, 1)
        self.info = label("", "muted"); self.info.setWordWrap(True); lay.addWidget(self.info)
        r = QHBoxLayout()
        b1 = QPushButton("🔗 Fusionner la sélection..."); b1.clicked.connect(self.merge_selected)
        b2 = QPushButton("✨ Appliquer les suggestions..."); b2.setObjectName("secondary"); b2.clicked.connect(self.apply_suggestions)
        b3 = QPushButton("⟳ Actualiser"); b3.setObjectName("secondary"); b3.clicked.connect(self.refresh_table)
        b4 = QPushButton("Fermer"); b4.setObjectName("secondary"); b4.clicked.connect(self.accept)
        for b in (b1, b2, b3): r.addWidget(b)
        r.addStretch(); r.addWidget(b4); lay.addLayout(r)
        self.refresh_table()

    def refresh_table(self):
        stats = self.db.client_stats(); sugg = self.db.client_suggestions(); grp = {}
        for gi, g in enumerate(sugg, 1):
            for name, _ in g["names"]: grp[name] = f"#{gi} → {g['canonical']}"
        self.table.setRowCount(0)
        for s in stats:
            i = self.table.rowCount(); self.table.insertRow(i)
            for j, v in enumerate([s["value"], s["docs"], s["payslips"], grp.get(s["value"], "")]): self.table.setItem(i, j, QTableWidgetItem(str(v)))
        self.info.setText(f"{len(stats)} graphie(s) de destinataire ; {len(sugg)} regroupement(s) suggéré(s) (même nom à une faute de lecture près, ou ordre prénom / nom différent)." if stats else "Aucun destinataire enregistré pour l'instant.")

    def selected_names(self):
        rows = sorted({ix.row() for ix in self.table.selectedIndexes()})
        return [self.table.item(i, 0).text() for i in rows if self.table.item(i, 0)]

    def merge(self, names, title="Fusionner"):
        counts = {s["value"]: s["docs"] for s in self.db.client_stats()}
        ordered = sorted(set(names), key=lambda n: (-counts.get(n, 0), n))
        new, ok = QInputDialog.getItem(self, title, "Nom final (modifiable) :", ordered, 0, True)
        new = (new or "").strip()
        if not ok or not new: return None
        n = sum(counts.get(x, 0) for x in names)
        if QMessageBox.question(self, title, f"{n} document(s) auront pour destinataire « {new} » (anciennes graphies : {', '.join(sorted(set(names) - {new})) or 'aucune'}).\nLes fiches de paie seront déplacées dans le dossier de ce nom.\n\nContinuer ?") != QMessageBox.Yes: return None
        self.setCursor(Qt.WaitCursor)
        try: res = self.db.rename_client(names, new)
        except Exception as e: self.unsetCursor(); log_exception("Fusion de destinataires"); QMessageBox.warning(self, title, str(e)); return None
        self.unsetCursor(); return res

    def merge_selected(self):
        names = self.selected_names()
        if not names: QMessageBox.information(self, "Destinataires", "Sélectionnez une ou plusieurs lignes (Ctrl + clic pour en choisir plusieurs)."); return
        res = self.merge(names, "Fusionner / renommer")
        if res: QMessageBox.information(self, "Destinataires", f"{res['docs']} document(s) mis à jour, {res['moved']} fichier(s) déplacé(s)" + (f", {res['errors']} erreur(s) (voir le journal)." if res["errors"] else "."))
        self.refresh_table()

    def apply_suggestions(self):
        sugg = self.db.client_suggestions()
        if not sugg: QMessageBox.information(self, "Destinataires", "Aucun regroupement à suggérer."); return
        done = 0
        for k, g in enumerate(sugg, 1):
            names = [x for x, _ in g["names"]]
            if QMessageBox.question(self, f"Suggestion {k}/{len(sugg)}", "Ces graphies désignent-elles la même personne ?\n\n" + "\n".join(f"• {n}  ({c} document(s))" for n, c in g["names"]) + "\n\nOui : choisir le nom final.   Non : ignorer ce regroupement.") != QMessageBox.Yes: continue
            if self.merge(names, f"Suggestion {k}/{len(sugg)}"): done += 1
        QMessageBox.information(self, "Destinataires", f"{done} regroupement(s) appliqué(s)."); self.refresh_table()


class UpdateDialog(QDialog):
    def __init__(self, parent, settings, info=None):
        super().__init__(parent); self.settings, self.info = settings, info
        self.setWindowTitle("Mises à jour d'Archiveo"); self.setMinimumWidth(640)
        lay = QVBoxLayout(self)
        lay.addWidget(label(f"Version installée : {APP_VERSION}", "h2"))
        lay.addWidget(label("Les mises à jour publiées sur GitHub sont proposées automatiquement au démarrage. Vous pouvez aussi indiquer l'adresse d'un autre fichier update.json (https://... ou dossier local / réseau). Archiveo télécharge le paquet, vérifie son empreinte SHA-256, sauvegarde la version actuelle puis remplace les fichiers. Votre dossier Data (documents, base, réglages) n'est jamais touché.", "muted"))
        self.url = QLineEdit(str(settings.value("update_url", "")) or core.default_update_url()); self.url.setPlaceholderText("https://github.com/VOUS/Archiveo   ou   https://monsite.fr/archiveo/update.json   ou   D:\\Partage\\Archiveo\\update.json")
        lay.addWidget(self.url)
        self.auto = QCheckBox("Vérifier automatiquement à chaque démarrage")
        self.auto.setChecked(str(settings.value("auto_update", "true")).lower() == "true"); lay.addWidget(self.auto)
        self.status = label("", "muted"); lay.addWidget(self.status)
        self.last = label("Dernier contrôle au démarrage : " + (str(settings.value("last_update_result", "")) or "aucun pour l'instant"), "muted"); lay.addWidget(self.last)
        self.notes = QTextEdit(); self.notes.setReadOnly(True); self.notes.setMaximumHeight(140); lay.addWidget(self.notes)
        self.bar = QProgressBar(); self.bar.setVisible(False); lay.addWidget(self.bar)
        r = QHBoxLayout()
        self.b_check = QPushButton("Vérifier maintenant"); self.b_check.clicked.connect(self.check)
        self.b_install = QPushButton("Télécharger et installer"); self.b_install.setEnabled(False); self.b_install.clicked.connect(self.install)
        b_bak = QPushButton("Dossier des sauvegardes"); b_bak.setObjectName("secondary"); b_bak.clicked.connect(lambda: open_path(DIRS["backup"]))
        self.b_back = QPushButton("↩ Revenir à la version précédente"); self.b_back.setObjectName("secondary"); self.b_back.clicked.connect(self.rollback)
        self.b_back.setEnabled(bool(getattr(sys, "frozen", False)) and bool(core.list_app_backups()))
        b_close = QPushButton("Fermer"); b_close.setObjectName("secondary"); b_close.clicked.connect(self.close_save)
        b_diag = QPushButton("🩺 Diagnostic"); b_diag.setObjectName("secondary"); b_diag.clicked.connect(self.diagnose)
        b_rel = QPushButton("🌐 Page des versions"); b_rel.setObjectName("secondary"); b_rel.clicked.connect(self.open_releases)
        for b in (self.b_check, self.b_install, self.b_back, b_diag, b_rel, b_bak, b_close): r.addWidget(b)
        lay.addLayout(r)
        if info: self.show_info(info)

    def save(self):
        self.url.setText(core.normalize_update_url(self.url.text())); self.settings.setValue("update_url", self.url.text().strip()); self.settings.setValue("auto_update", "true" if self.auto.isChecked() else "false")

    def close_save(self):
        self.save(); self.accept()

    def show_info(self, info):
        self.info = info
        if info["available"]:
            self.status.setText(f"✅ Version {info['version']} disponible ({info.get('date', '')}).")
            self.notes.setPlainText(info.get("notes", "")); self.b_install.setEnabled(True)
        else:
            dv, iv = core.vtuple(info["version"]), core.vtuple(APP_VERSION)
            if dv < iv:
                self.status.setText(f"⚠ Version en ligne : {info['version']}" + (f" (du {info['date']})" if info.get("date") else "") + f". Votre version {APP_VERSION} est plus récente : elle n'est pas encore publiée en ligne.")
                self.notes.setPlainText(f"update.json en ligne annonce la version {info['version']}, plus ancienne que la version installée ({APP_VERSION}).\nPour publier la version {APP_VERSION} : lancez ARCHIVEO_TOUT_AUTOMATIQUE.bat (il publie la release depuis votre PC puis vérifie cette adresse).")
            else:
                self.status.setText(f"Vous êtes à jour : version installée {APP_VERSION}, version en ligne {info['version']}" + (f" (du {info['date']})." if info.get("date") else "."))
                self.notes.setPlainText("")
            self.b_install.setEnabled(False)

    def check(self):
        self.save(); self.status.setText("Vérification..."); self.b_check.setEnabled(False)
        self.cw = CheckWorker(self.url.text()); self.cw.done.connect(self.checked); self.cw.start()

    def checked(self, info, err):
        self.b_check.setEnabled(True)
        if info: self.show_info(info)
        else:
            self.status.setText(f"⚠ {friendly_update_error(err)}"); self.diagnose()

    def diagnose(self):
        self.save(); self.notes.setPlainText("Diagnostic en cours..."); self.dg = DiagWorker(core.normalize_update_url(self.url.text()) or core.default_update_url())
        self.dg.done.connect(lambda lines: self.notes.setPlainText("\n".join("• " + l for l in lines))); self.dg.start()

    def install(self):
        if not getattr(sys, "frozen", False):
            QMessageBox.information(self, "Mise à jour", "L'installation automatique fonctionne uniquement avec Archiveo.exe (version compilée)."); return
        if QMessageBox.question(self, "Installer la mise à jour", f"Archiveo va télécharger la version {self.info['version']}, se fermer, se mettre à jour puis redémarrer.\nVotre dossier Data est conservé et l'ancienne version est sauvegardée.\n\nContinuer ?") != QMessageBox.Yes:
            return
        self.bar.setVisible(True); self.bar.setValue(0); self.b_install.setEnabled(False); self.b_check.setEnabled(False); self.status.setText("Téléchargement...")
        self.dw = DownloadWorker(self.info); self.dw.progress.connect(self.bar.setValue); self.dw.done.connect(self.downloaded); self.dw.start()

    def rollback(self):
        if QMessageBox.question(self, "Version précédente", "Archiveo va se fermer, remettre la version qu'il avait avant la dernière mise à jour, puis redémarrer.\nVotre dossier Data (documents, base, réglages) n'est pas touché.\n\nContinuer ?") != QMessageBox.Yes: return
        try: ver = core.rollback_update()
        except Exception as e: log_exception("Retour a la version precedente"); QMessageBox.warning(self, "Version précédente", str(e)); return
        self.status.setText(f"Retour à la version {ver} lancé : fermeture d'Archiveo..."); QTimer.singleShot(800, self.quit_for_update)

    def quit_for_update(self):
        """Ferme Archiveo proprement pour que le script puisse remplacer les fichiers ; si le processus ne se termine pas (fil d'arriere-plan), sortie forcee apres 4 s."""
        log("Fermeture d'Archiveo pour la mise a jour")
        try: self.parent().db.conn.commit(); self.parent().db.conn.close()
        except Exception: pass
        t = threading.Timer(4.0, lambda: os._exit(0)); t.daemon = True; t.start()
        QApplication.instance().quit()

    def open_releases(self):
        mm = re.match(r"https://github\.com/([^/]+/[^/]+)/", core.normalize_update_url(self.url.text()) or core.default_update_url())
        if mm: open_path(f"https://github.com/{mm.group(1)}/releases/latest")
        else: QMessageBox.information(self, "Mises à jour", "Adresse hors GitHub : pas de page des versions.")

    def downloaded(self, path, err):
        if not path:
            self.status.setText(f"⚠ {err}"); self.b_check.setEnabled(True); self.bar.setVisible(False); return
        try:
            core.apply_update(path, self.info["version"])
        except Exception as e:
            log_exception("Application de la mise a jour"); self.status.setText(f"⚠ {e}"); self.b_check.setEnabled(True); return
        self.status.setText("Mise à jour lancée : fermeture d'Archiveo..."); QTimer.singleShot(800, self.quit_for_update)


def parse_fr_date(t):
    t = (t or "").strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
        try: return datetime.datetime.strptime(t, fmt).date().isoformat()
        except ValueError: pass
    return ""


class PhoneBridge(QObject):
    got = Signal(str)


class PhoneDialog(QDialog):
    """Recoit des photos / PDF envoyes depuis le telephone (meme reseau Wi-Fi) : serveur local, adresse secrete, arret a la fermeture."""
    def __init__(self, parent, dest_dir):
        super().__init__(parent); self.files = []
        self.setWindowTitle("Envoyer un document depuis mon téléphone"); self.setMinimumWidth(560)
        self.bridge = PhoneBridge(); self.bridge.got.connect(self.on_got)
        self.srv = phone.PhoneServer(dest_dir, on_file=lambda p: self.bridge.got.emit(p)).start()
        self.url_txt = self.srv.url()
        lay = QVBoxLayout(self)
        lay.addWidget(label("1. Branchez le téléphone sur le même Wi-Fi que cet ordinateur.\n2. Ouvrez cette adresse dans le navigateur du téléphone (ou scannez le code) :", "step"))
        e = QLineEdit(self.url_txt); e.setReadOnly(True); lay.addWidget(e)
        try:
            import qrcode
            img = qrcode.make(self.url_txt).convert("RGB").resize((220, 220)); ql = QLabel(); ql.setPixmap(QPixmap.fromImage(pil_to_qimage(img))); lay.addWidget(ql, alignment=Qt.AlignCenter)
        except Exception: pass
        lay.addWidget(label("3. Prenez la photo (ou choisissez un PDF) et touchez « Envoyer » : le document arrive ici. Plusieurs photos = un seul document à plusieurs pages.", "step"))
        lay.addWidget(label("Sécurité : l'adresse est secrète et ne fonctionne que tant que cette fenêtre est ouverte, sur votre réseau domestique uniquement. Si Windows demande d'autoriser Archiveo sur les réseaux privés, acceptez. Évitez les réseaux publics.", "muted"))
        self.lst = QListWidget(); self.lst.setMaximumHeight(110); lay.addWidget(self.lst)
        r = QHBoxLayout(); self.b_imp = QPushButton("Importer les documents reçus"); self.b_imp.setEnabled(False); self.b_imp.clicked.connect(self.accept)
        b_cp = QPushButton("Copier l'adresse"); b_cp.setObjectName("secondary"); b_cp.clicked.connect(lambda: QApplication.clipboard().setText(self.url_txt))
        b_no = QPushButton("Fermer"); b_no.setObjectName("secondary"); b_no.clicked.connect(self.reject)
        r.addWidget(self.b_imp); r.addWidget(b_cp); r.addStretch(); r.addWidget(b_no); lay.addLayout(r)

    def on_got(self, p):
        self.files.append(p); self.lst.addItem("📄 " + Path(p).name); self.b_imp.setEnabled(True)

    def done(self, r):
        try: self.srv.stop()
        except Exception: pass
        super().done(r)


class ReliabilityDialog(QDialog):
    NAMES = {"date": "Date", "amount": "Valeur finale", "number": "Numéro", "issuer": "Émetteur", "client": "Client"}

    def __init__(self, parent, report):
        super().__init__(parent); self.report = report
        self.setWindowTitle("Contrôle de fiabilité de la lecture"); self.setMinimumSize(760, 560)
        lay = QVBoxLayout(self)
        rates = [s["rate"] for s in report["fields"].values() if s["rate"] is not None]
        lay.addWidget(label(f"{report['docs']} document(s) classé(s) relus" + (f" : accord moyen {sum(rates) / len(rates):.0%} avec les valeurs que vous avez validées." if rates else "."), "h2"))
        lay.addWidget(label("Archiveo relit le texte de chaque document et compare avec ce que vous avez validé. Un écart signale soit une lecture à améliorer (corrigez ou « Relire un champ »), soit une ancienne valeur à vérifier.", "muted"))
        t = QTableWidget(0, 4); t.setHorizontalHeaderLabels(["Champ", "Comparés", "Identiques", "Accord"]); t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setMaximumHeight(190)
        for k, s in report["fields"].items():
            i = t.rowCount(); t.insertRow(i)
            for j, v in enumerate([self.NAMES.get(k, k), s["n"], s["ok"], "" if s["rate"] is None else f"{s['rate']:.0%}"]): t.setItem(i, j, QTableWidgetItem(str(v)))
        lay.addWidget(t)
        lay.addWidget(label(f"Écarts à examiner ({len(report['details'])})", "h2"))
        d = QTableWidget(0, 4); d.setHorizontalHeaderLabels(["Document", "Champ", "Valeur validée", "Relecture"]); d.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); d.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for x in report["details"]:
            i = d.rowCount(); d.insertRow(i)
            for j, v in enumerate([x["title"], self.NAMES.get(x["field"], x["field"]), x["stored"], x["reread"]]): d.setItem(i, j, QTableWidgetItem(str(v)))
        lay.addWidget(d, 1)
        r = QHBoxLayout(); b = QPushButton("Exporter en CSV..."); b.setObjectName("secondary"); b.clicked.connect(self.export); bc = QPushButton("Fermer"); bc.clicked.connect(self.accept); r.addWidget(b); r.addStretch(); r.addWidget(bc); lay.addLayout(r)

    def export(self):
        f, _ = QFileDialog.getSaveFileName(self, "Exporter le contrôle", str(Path.home() / f"Controle_fiabilite_{datetime.date.today():%Y-%m-%d}.csv"), "CSV (*.csv)")
        if f: core.reliability_csv(self.report, f); open_path(Path(f).parent)


class MailWorker(QThread):
    done = Signal(object, object, int, str)

    def __init__(self, cfg, password, seen):
        super().__init__(); self.cfg, self.password, self.seen = cfg, password, seen

    def run(self):
        try:
            files, keys, n = core.fetch_mail_pdfs(self.cfg["server"], self.cfg["port"], self.cfg["user"], self.password, self.cfg["folder"], DIRS["base"].parent / "Courriel", self.seen, self.cfg["ssl"], self.cfg["days"])
            self.done.emit(files, keys, n, "")
        except Exception as e:
            log_exception("Courriel"); self.done.emit([], [], 0, str(e))


class DocDetailsDialog(QDialog):
    """Fiche d'un document : etiquettes, champs personnalises, sujet, versions, historique."""

    def __init__(self, parent, db, doc):
        super().__init__(parent); self.db, self.doc = db, doc; self.setWindowTitle(f"Détails : {doc['title']}"); fit_screen(self, 760, 600)
        lay = QVBoxLayout(self); tabs = QTabWidget(); lay.addWidget(tabs, 1)
        self.have = set(db.doc_tag_names(doc["id"]))
        t = QWidget(); tl = QVBoxLayout(t); tl.addWidget(label("Cochez les étiquettes de ce document (plusieurs possibles).", "muted"))
        self.tag_list = QListWidget(); tl.addWidget(self.tag_list, 1)
        for r in db.tag_all(): self.add_tag_item(r["name"], r["name"] in self.have)
        row = QHBoxLayout(); self.new_tag = QLineEdit(); self.new_tag.setPlaceholderText("Nouvelle étiquette (séparer par des virgules pour en créer plusieurs)")
        b = QPushButton("Ajouter"); b.setObjectName("secondary"); b.clicked.connect(self.create_tags); row.addWidget(self.new_tag, 1); row.addWidget(b); tl.addLayout(row); tabs.addTab(t, "Étiquettes")
        f = QWidget(); fl = QFormLayout(f); self.field_edits = {}
        for r in db.field_values(doc["id"]):
            e = QLineEdit(r["value"]); e.setPlaceholderText({"nombre": "nombre", "date": "JJ/MM/AAAA"}.get(r["ftype"], "texte")); fl.addRow(r["name"], e); self.field_edits[r["id"]] = (e, r["ftype"])
        if not self.field_edits: fl.addRow(label("Aucun champ défini : créez-en dans « Étiquettes, sujets, règles » > Champs (ex. N° de contrat, plaque, n° de série).", "muted"))
        tabs.addTab(f, "Champs"); s = QWidget(); sl = QFormLayout(s)
        self.subject_box = QComboBox(); self.subject_box.addItem("(aucun)", 0)
        for r in db.subject_all(): self.subject_box.addItem(f"{r['name']}  [{r['kind']}]", r["id"])
        cur = doc["subject_id"] if "subject_id" in doc.keys() else 0; i = self.subject_box.findData(cur or 0); self.subject_box.setCurrentIndex(max(0, i))
        sl.addRow("Sujet (véhicule, logement, contrat...)", self.subject_box); tabs.addTab(s, "Sujet")
        v = QWidget(); vl = QVBoxLayout(v); vl.addWidget(label("Une version est conservée automatiquement avant chaque retouche ou restauration. L'original d'un scan reste toujours disponible séparément.", "muted"))
        self.ver_list = QListWidget(); vl.addWidget(self.ver_list, 1); vr = QHBoxLayout()
        for txt, fn in (("Restaurer cette version", self.restore), ("Ouvrir cette version", self.open_version)):
            b = QPushButton(txt); b.setObjectName("secondary"); b.clicked.connect(fn); vr.addWidget(b)
        vr.addStretch(); vl.addLayout(vr); tabs.addTab(v, "Versions"); self.fill_versions()
        h = QListWidget(); h.addItems([f"{r['ts'].replace('T', ' ')}  -  {r['action']}  -  {r['detail']}" for r in db.action_rows(doc["id"])] or ["Aucune action enregistrée."]); tabs.addTab(h, "Historique")
        row = QHBoxLayout(); row.addStretch(); ok = QPushButton("Enregistrer"); ok.clicked.connect(self.save); cl = QPushButton("Fermer"); cl.setObjectName("secondary"); cl.clicked.connect(self.reject)
        row.addWidget(cl); row.addWidget(ok); lay.addLayout(row)

    def add_tag_item(self, name, checked):
        it = QListWidgetItem(name); it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if checked else Qt.Unchecked); self.tag_list.addItem(it)

    def create_tags(self):
        existing = {self.tag_list.item(i).text().lower() for i in range(self.tag_list.count())}
        for n in core.split_tags(self.new_tag.text()):
            if n.lower() not in existing: self.add_tag_item(n, True); existing.add(n.lower())
        self.new_tag.clear()

    def fill_versions(self):
        self.ver_list.clear()
        for r in self.db.version_all(self.doc["id"]):
            it = QListWidgetItem(f"{r['created_at'].replace('T', ' ')}  -  {r['note'] or 'version'}"); it.setData(Qt.UserRole, r["id"]); it.setData(Qt.UserRole + 1, r["path"]); self.ver_list.addItem(it)
        if not self.ver_list.count(): self.ver_list.addItem("Aucune version antérieure.")

    def restore(self):
        it = self.ver_list.currentItem()
        if not it or it.data(Qt.UserRole) is None: return
        if QMessageBox.question(self, "Restaurer", "Remplacer le PDF actuel par cette version ?\nLe PDF actuel est conservé comme nouvelle version.") != QMessageBox.Yes: return
        try: self.db.version_restore(it.data(Qt.UserRole))
        except Exception as e: log_exception("Restauration de version"); QMessageBox.warning(self, "Versions", str(e)); return
        self.fill_versions(); QMessageBox.information(self, "Versions", "Version restaurée.")

    def open_version(self):
        it = self.ver_list.currentItem()
        if it and it.data(Qt.UserRole + 1): open_path(it.data(Qt.UserRole + 1))

    def save(self):
        self.create_tags()
        want = {self.tag_list.item(i).text() for i in range(self.tag_list.count()) if self.tag_list.item(i).checkState() == Qt.Checked}
        self.db.tag_apply([self.doc["id"]], add=sorted(want - self.have), remove=sorted(self.have - want))
        for fid, (e, ft) in self.field_edits.items():
            val = e.text().strip()
            if val and ft == "date" and parse_fr_date(val): val = parse_fr_date(val)
            self.db.field_set(self.doc["id"], fid, val)
        self.db.subject_set([self.doc["id"]], self.subject_box.currentData() or None); self.db.auto_events(self.doc["id"])
        self.db.log_action("détails", self.doc["id"], "Étiquettes, champs ou sujet modifiés"); self.accept()


class BulkDialog(QDialog):
    def __init__(self, parent, db, n):
        super().__init__(parent); self.setWindowTitle(f"Modifier {n} document(s)"); fit_screen(self, 520, 360); f = QFormLayout(self)
        self.add_tags = QLineEdit(); self.add_tags.setPlaceholderText("étiquette1, étiquette2")
        self.rem_tags = QLineEdit(); self.rem_tags.setPlaceholderText("étiquettes à retirer")
        self.subject = QComboBox(); self.subject.addItem("(inchangé)", -2); self.subject.addItem("(aucun sujet)", 0)
        for r in db.subject_all(): self.subject.addItem(r["name"], r["id"])
        self.category = QComboBox(); self.category.addItem("(inchangé)"); self.category.addItems(db.categories())
        self.field = QComboBox(); self.field.addItem("(aucun)", 0)
        for r in db.field_all(): self.field.addItem(r["name"], r["id"])
        self.fvalue = QLineEdit(); self.fvalue.setPlaceholderText("valeur du champ")
        f.addRow("Ajouter des étiquettes", self.add_tags); f.addRow("Retirer des étiquettes", self.rem_tags); f.addRow("Sujet", self.subject); f.addRow("Rangement", self.category)
        f.addRow("Champ à renseigner", self.field); f.addRow("Valeur", self.fvalue)
        row = QHBoxLayout(); ok = QPushButton("Appliquer"); ok.clicked.connect(self.accept); cl = QPushButton("Annuler"); cl.setObjectName("secondary"); cl.clicked.connect(self.reject); row.addStretch(); row.addWidget(cl); row.addWidget(ok); f.addRow(row)

    def values(self):
        return {"add": core.split_tags(self.add_tags.text()), "remove": core.split_tags(self.rem_tags.text()), "subject": self.subject.currentData(),
                "category": self.category.currentText() if self.category.currentIndex() > 0 else "", "field": self.field.currentData() or 0, "fvalue": self.fvalue.text().strip()}


class RuleDialog(QDialog):
    def __init__(self, parent, db, rule=None):
        super().__init__(parent); self.setWindowTitle("Règle d'import"); fit_screen(self, 560, 460); f = QFormLayout(self)
        act = {}
        if rule:
            try: act = json.loads(rule["actions"] or "{}")
            except ValueError: act = {}
        self.name = QLineEdit(rule["name"] if rule else ""); self.field = QComboBox(); self.op = QComboBox(); self.value = QLineEdit(rule["value"] if rule else "")
        for k, v in core.RULE_FIELDS.items(): self.field.addItem(v, k)
        self.op.addItems(core.RULE_OPS)
        if rule: self.field.setCurrentIndex(max(0, self.field.findData(rule["field"]))); self.op.setCurrentText(rule["op"])
        self.tags = QLineEdit(", ".join(act.get("add_tags", []))); self.subject = QComboBox(); self.subject.setEditable(True); self.subject.addItem(""); self.subject.addItems([r["name"] for r in db.subject_all()]); self.subject.setCurrentText(act.get("subject", ""))
        self.category = QComboBox(); self.category.addItem(""); self.category.addItems(db.categories()); self.category.setCurrentText(act.get("category", ""))
        fl = list((act.get("fields") or {}).items()); self.fname = QComboBox(); self.fname.setEditable(True); self.fname.addItem(""); self.fname.addItems([r["name"] for r in db.field_all()]); self.fname.setCurrentText(fl[0][0] if fl else "")
        self.fval = QLineEdit(fl[0][1] if fl else "")
        f.addRow("Nom de la règle", self.name); f.addRow("Si le champ", self.field); f.addRow("", self.op); f.addRow("la valeur", self.value)
        f.addRow(label("Alors :", "h2")); f.addRow("Ajouter les étiquettes", self.tags); f.addRow("Affecter au sujet", self.subject); f.addRow("Rangement (si vide à l'import)", self.category); f.addRow("Renseigner le champ", self.fname); f.addRow("avec la valeur", self.fval)
        row = QHBoxLayout(); ok = QPushButton("Enregistrer"); ok.clicked.connect(self.check); cl = QPushButton("Annuler"); cl.setObjectName("secondary"); cl.clicked.connect(self.reject); row.addStretch(); row.addWidget(cl); row.addWidget(ok); f.addRow(row)

    def check(self):
        if not self.value.text().strip(): QMessageBox.warning(self, "Règle", "Indiquez la valeur à rechercher."); return
        self.accept()

    def result(self):
        act = {}
        if core.split_tags(self.tags.text()): act["add_tags"] = core.split_tags(self.tags.text())
        if self.subject.currentText().strip(): act["subject"] = self.subject.currentText().strip()
        if self.category.currentText().strip(): act["category"] = self.category.currentText().strip()
        if self.fname.currentText().strip() and self.fval.text().strip(): act["fields"] = {self.fname.currentText().strip(): self.fval.text().strip()}
        name = self.name.text().strip() or f"{self.field.currentText()} {self.op.currentText()} {self.value.text().strip()}"
        return name, self.field.currentData(), self.op.currentText(), self.value.text().strip(), act


def load_doc_preview(view, a):
    """Charge dans un ComparePdfPreview le document d'un import (version nettoyee / originale selon le cas)."""
    if a.get("original_path"): view.load(a["path"], a["original_path"])
    elif a.get("work_path") and Path(a["work_path"]).exists(): view.load(a["work_path"], a["path"])
    else: view.load(a["path"])


class PickStyleDialog(QDialog):
    """Rattacher un document a un style deja connu (les plus proches en premier). choice = ('tpl', id) | ('new',) | ('later',) | None."""

    def __init__(self, parent, db, a, index=0, total=0, allow_new=True, allow_later=True):
        super().__init__(parent); self.choice = None; self.db = db
        self.setWindowTitle("Rattacher à un style connu" + (f" ({index}/{total})" if total else "") + f" - {a['original_name']}"); fit_screen(self, 1280, 860, 980, 620)
        outer = QHBoxLayout(self)
        self.preview = ComparePdfPreview(); load_doc_preview(self.preview, a); outer.addWidget(self.preview, 5)
        side = QVBoxLayout(); side.addWidget(label("Ce document ressemble-t-il à un style connu ?", "h2")); side.addWidget(label(a["original_name"], "muted"))
        side.addWidget(label("Les styles sont classés du plus proche au plus éloigné (mise en page, étiquettes, logo et texte habituel du style). Si le document est un scan décalé ou mal cadré, choisissez simplement son style : Archiveo l'apprend et le reconnaîtra mieux la prochaine fois.", "muted"))
        self.lst = QListWidget(); side.addWidget(self.lst, 1)
        cands = {x["id"]: x for x in a.get("candidates", [])}
        tpls = db.templates()
        rows = sorted([t for t in tpls if t["id"] != a.get("declined")], key=lambda t: -cands.get(t["id"], {}).get("score", 0.0))
        for t in rows:
            cd = cands.get(t["id"], {}); sc = cd.get("score", 0.0)
            it = QListWidgetItem(f"{sc:.0%}   {t['name']}\n      {t.get('doc_type') or ''}  →  {t.get('category') or ''}" + (f"   |   {t['issuer_name']}" if t.get("issuer_name") else "")); it.setData(Qt.UserRole, t["id"])
            it.setToolTip(cd.get("detail", "")); self.lst.addItem(it)
        if self.lst.count(): self.lst.setCurrentRow(0)
        self.detail = label("", "muted"); self.detail.setWordWrap(True); side.addWidget(self.detail)
        self.lst.currentItemChanged.connect(lambda *_: self.detail.setText("Détail : " + (cands.get(self.lst.currentItem().data(Qt.UserRole), {}).get("detail") or "aucun calcul") if self.lst.currentItem() else ""))
        self.lst.itemDoubleClicked.connect(lambda *_: self.pick())
        if self.lst.currentItem(): self.detail.setText("Détail : " + (cands.get(self.lst.currentItem().data(Qt.UserRole), {}).get("detail") or "aucun calcul"))
        b1 = QPushButton("✔ Rattacher à ce style"); b1.clicked.connect(self.pick); side.addWidget(b1)
        if allow_new:
            b2 = QPushButton("✖ Aucun : c'est un nouveau style"); b2.setObjectName("secondary"); b2.clicked.connect(lambda: (setattr(self, "choice", ("new",)), self.reject())); side.addWidget(b2)
        if allow_later:
            b3 = QPushButton("⏳ Plus tard (mettre en attente)"); b3.setObjectName("secondary"); b3.clicked.connect(lambda: (setattr(self, "choice", ("later",)), self.reject())); side.addWidget(b3)
        if not allow_new:
            b4 = QPushButton("Annuler"); b4.setObjectName("secondary"); b4.clicked.connect(self.reject); side.addWidget(b4)
        wrap = QWidget(); wrap.setLayout(side); wrap.setFixedWidth(430); outer.addWidget(wrap)

    def pick(self):
        it = self.lst.currentItem()
        if not it: return
        self.choice = ("tpl", it.data(Qt.UserRole)); self.accept()


class SameStyleDialog(QDialog):
    """« Est-ce le meme style ? » avec l'apercu du document (toutes les pages) a cote du style memorise."""

    def __init__(self, parent, db, a, index=0, total=0):
        super().__init__(parent); self.setWindowTitle("Style proche" + (f" ({index}/{total})" if total else "") + f" - {a['original_name']}"); fit_screen(self, 1280, 860, 980, 620)
        outer = QHBoxLayout(self)
        self.preview = ComparePdfPreview(); load_doc_preview(self.preview, a); outer.addWidget(self.preview, 5)
        side = QVBoxLayout(); side.addWidget(label("Quel est ce document ?", "h2")); side.addWidget(label(a["original_name"], "muted"))
        tpl = next((t for t in db.templates() if t["id"] == a.get("cand_id")), None) or {}
        side.addWidget(label(f"Il ressemble au style « {a['cand_name']} » à {a['cand_score']:.0%}.", "step"))
        side.addWidget(label(f"Reconnaissance automatique à partir de {core.KNOWN_THRESHOLD:.0%} ; confirmation demandée à partir de {core.SIMILAR_THRESHOLD:.0%}.", "muted"))
        info = [x for x in (("Type : " + tpl["doc_type"]) if tpl.get("doc_type") else "", ("Émetteur : " + tpl["issuer_name"]) if tpl.get("issuer_name") else "",
                            ("Rangement : " + tpl["category"]) if tpl.get("category") else "", f"{int(tpl.get('sig_samples') or 0)} confirmation(s)" if tpl else "") if x]
        if info: side.addWidget(label("Style mémorisé :\n• " + "\n• ".join(info), "muted"))
        logo = next((z for z in tpl.get("zones", []) if z.get("field") == "logo" and z.get("logo_png")), None)
        if logo:
            pm = QPixmap(); pm.loadFromData(logo["logo_png"]); lg = QLabel(); lg.setPixmap(pm.scaledToWidth(260) if pm.width() > 260 else pm); side.addWidget(label("Logo mémorisé pour ce style :", "muted")); side.addWidget(lg)
        if a.get("score_detail"): side.addWidget(label("Détail du calcul : " + a["score_detail"], "muted"))
        side.addWidget(label("Comparez avec l'aperçu à gauche (faites défiler les pages). Si vous répondez « Oui », Archiveo affine ce style : les prochains documents identiques seront reconnus automatiquement.", "muted"))
        side.addStretch()
        yes = QPushButton("✔ Oui, même style"); yes.clicked.connect(self.accept); no = QPushButton("✖ Non, c'est un nouveau style"); no.setObjectName("secondary"); no.clicked.connect(self.reject)
        later = QPushButton("⏳ Plus tard (mettre en attente)"); later.setObjectName("secondary"); later.clicked.connect(self.defer)
        side.addWidget(yes); side.addWidget(no); side.addWidget(later); self.later = False
        wrap = QWidget(); wrap.setLayout(side); wrap.setFixedWidth(360); outer.addWidget(wrap)

    def defer(self):
        self.later = True; self.reject()


class SplitDialog(QDialog):
    """Decoupe d'une pile de pages (plusieurs documents numerises d'un coup) en documents separes."""

    def __init__(self, parent, db, path):
        super().__init__(parent); self.path = path; self.setWindowTitle(f"Découper un lot - {Path(path).name}"); fit_screen(self, 900, 760)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.doc = fitz.open(core.working_copy(path)); self.rows = core.propose_splits(self.doc, db.templates())
        finally: QApplication.restoreOverrideCursor()
        lay = QVBoxLayout(self)
        lay.addWidget(label("Cochez « Début » sur la première page de chaque document. Les pages blanches sont proposées comme séparateurs : cochez « Ignorer » pour ne pas les garder. Archiveo propose aussi un début quand une page ressemble à la première page d'un style connu : corrigez si besoin.", "muted"))
        self.table = QTableWidget(len(self.rows), 4); self.table.setHorizontalHeaderLabels(["Page", "Début de document", "Ignorer cette page", "Indication"]); self.table.setIconSize(QSize(54, 76))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for i, r in enumerate(self.rows):
            try:
                pix = self.doc[i].get_pixmap(dpi=24); img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
                it = QTableWidgetItem(QIcon(QPixmap.fromImage(img)), f"Page {i + 1}")
            except Exception: it = QTableWidgetItem(f"Page {i + 1}")
            self.table.setItem(i, 0, it); self.table.setRowHeight(i, 82)
            for col, on in ((1, r["start"]), (2, r["blank"])):
                c_ = QTableWidgetItem(""); c_.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled); c_.setCheckState(Qt.Checked if on else Qt.Unchecked); self.table.setItem(i, col, c_)
            self.table.setItem(i, 3, QTableWidgetItem(r["reason"]))
        self.table.itemChanged.connect(lambda *_: self.update_summary()); lay.addWidget(self.table, 1)
        self.summary = label("", "step"); lay.addWidget(self.summary)
        row = QHBoxLayout(); row.addStretch(); cl = QPushButton("Annuler"); cl.setObjectName("secondary"); cl.clicked.connect(self.reject)
        self.ok = QPushButton("✂ Découper et importer"); self.ok.clicked.connect(self.accept); row.addWidget(cl); row.addWidget(self.ok); lay.addLayout(row); self.update_summary()

    def plan(self):
        starts = [self.table.item(i, 1).checkState() == Qt.Checked for i in range(len(self.rows))]
        skips = [self.table.item(i, 2).checkState() == Qt.Checked for i in range(len(self.rows))]
        return starts, skips

    def update_summary(self):
        s, k = self.plan(); n = len(core.plan_groups(s, k)); kept = sum(len(g) for g in core.plan_groups(s, k))
        self.summary.setText(f"{n} document(s) obtenu(s), {kept} page(s) conservée(s) sur {len(self.rows)}.")
        self.ok.setEnabled(n > 0)

    def files(self):
        s, k = self.plan(); return core.split_pdf(self.path, s, k, DIRS["tmp"] / f"lot_{datetime.datetime.now():%Y%m%d_%H%M%S}")


class EmailDialog(QDialog):
    """Enregistrer un e-mail sans connecter la boite : fichier .eml / .msg, ou texte copie-colle."""

    def __init__(self, parent, with_att=True):
        super().__init__(parent); self.setWindowTitle("Enregistrer un e-mail"); fit_screen(self, 760, 760); self.files = []
        lay = QVBoxLayout(self)
        lay.addWidget(label("Aucune connexion à votre messagerie : vous donnez le message à Archiveo, qui en fait un PDF consultable (en-têtes, pièces jointes citées, texte), incorpore le fichier d'origine, et le range comme n'importe quel document (étiquette « E-mail »).", "muted"))
        lay.addWidget(label("Comment obtenir un fichier ? Gmail : ⋮ > Télécharger le message (.eml). Thunderbird : faites glisser le message sur le Bureau, ou Fichier > Enregistrer sous. Outlook : faites glisser le message sur le Bureau (.msg, demande « pip install extract-msg ») ou Imprimer > Microsoft Print to PDF puis importez le PDF. Autre webmail : copiez-collez ci-dessous.", "muted"))
        row = QHBoxLayout(); self.flist = QListWidget(); self.flist.setMaximumHeight(90); row.addWidget(self.flist, 1)
        col = QVBoxLayout(); b = QPushButton("Ajouter des fichiers .eml / .msg..."); b.clicked.connect(self.add_files); b2 = QPushButton("Vider la liste"); b2.setObjectName("secondary"); b2.clicked.connect(self.clear_files); col.addWidget(b); col.addWidget(b2); col.addStretch(); row.addLayout(col); lay.addLayout(row)
        lay.addWidget(label("… ou collez le message ici", "h2"))
        f = make_form(); self.p_from, self.p_to, self.p_date, self.p_subj = QLineEdit(), QLineEdit(), QLineEdit(datetime.datetime.now().strftime("%d/%m/%Y %H:%M")), QLineEdit()
        f.addRow("De", self.p_from); f.addRow("À", self.p_to); f.addRow("Date", self.p_date); f.addRow("Objet", self.p_subj); lay.addLayout(f)
        self.p_body = QTextEdit(); self.p_body.setPlaceholderText("Corps du message (copiez-le depuis votre messagerie)"); lay.addWidget(self.p_body, 1)
        self.att_cb = QCheckBox("Importer aussi les pièces jointes PDF et images comme documents séparés"); self.att_cb.setChecked(with_att); lay.addWidget(self.att_cb)
        r = QHBoxLayout(); r.addStretch(); cl = QPushButton("Annuler"); cl.setObjectName("secondary"); cl.clicked.connect(self.reject); ok = QPushButton("✉ Enregistrer dans Archiveo"); ok.clicked.connect(self.check); r.addWidget(cl); r.addWidget(ok); lay.addLayout(r)

    def add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "E-mails", "", "E-mails (*.eml *.msg)")
        for f in fs:
            if f not in self.files: self.files.append(f); self.flist.addItem(Path(f).name)

    def clear_files(self):
        self.files = []; self.flist.clear()

    def pasted(self):
        if not (self.p_subj.text().strip() or self.p_body.toPlainText().strip()): return None
        return {"from": self.p_from.text().strip(), "to": self.p_to.text().strip(), "cc": "", "date": self.p_date.text().strip(), "subject": self.p_subj.text().strip() or "(sans objet)",
                "body": self.p_body.toPlainText().strip(), "attachments": [], "raw": b"", "raw_name": ""}

    def check(self):
        if not self.files and not self.pasted(): QMessageBox.information(self, "E-mail", "Ajoutez un fichier .eml / .msg ou collez le message."); return
        self.accept()


class MoveDataDialog(QDialog):
    """Copie des donnees vers un nouvel emplacement (thread de travail, barre de progression)."""
    progress = Signal(int, str)

    def __init__(self, parent, new_root, move, backups):
        super().__init__(parent); self.setWindowTitle("Changement d'emplacement"); self.setModal(True); self.setMinimumWidth(560)
        self.result, self.error = None, ""
        lay = QVBoxLayout(self); lay.addWidget(label("Copie des données en cours : ne fermez pas Archiveo.", "h2"))
        self.txt = label("Préparation...", "muted"); self.bar = QProgressBar(); self.bar.setRange(0, 100); lay.addWidget(self.txt); lay.addWidget(self.bar)
        self.progress.connect(lambda p, t: (self.bar.setValue(p), self.txt.setText(t)))
        self.th = threading.Thread(target=self._run, args=(new_root, move, backups), daemon=True)
        self.poll = QTimer(self); self.poll.setInterval(200); self.poll.timeout.connect(self._check); self._done = False

    def _run(self, new_root, move, backups):
        try: self.result = core.relocate_data(new_root, move, backups, lambda p, t: self.progress.emit(p, t))
        except Exception as e:
            log_exception("Deplacement des donnees"); self.error = str(e)
        self._done = True

    def _check(self):
        if self._done: self.poll.stop(); self.accept()

    def showEvent(self, e):
        super().showEvent(e)
        if not self.th.is_alive() and not self._done: self.th.start(); self.poll.start()

    def reject(self):
        pass   # pas d'annulation en cours de copie


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self._t_start = time.time()
        self.db = Database(); self.update_info = None; self.new_styles = 0; self.restoring = False
        try: core.purge_undeletable()
        except Exception: pass
        self.settings = QSettings(str(DIRS["config"] / "archiveo.ini"), QSettings.IniFormat)
        self.apply_core_settings()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}"); self.setWindowIcon(QIcon(resource_path("assets/icon.ico"))); fit_screen(self, 1380, 820)
        if not self.settings.value("user"):
            n, ok = QInputDialog.getText(self, "Bienvenue", "Votre prénom :")
            self.settings.setValue("user", n.strip() if ok and n.strip() else "vous")
        self.status_filter = ""
        root = QWidget(); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        h.addWidget(self.build_sidebar())
        right = QVBoxLayout(); right.setContentsMargins(0, 0, 0, 0); right.addWidget(self.build_topbar())
        self.stack = QStackedWidget()
        for p in (self.page_dashboard(), self.page_documents(), self.page_models(), self.page_categories(), self.page_logs(), self.page_retention(), self.page_backup(), self.page_tools(), self.page_organisation()): self.stack.addWidget(p)
        right.addWidget(self.stack, 1)
        self.progress = QProgressBar(); self.progress.setVisible(False); right.addWidget(self.progress)
        w = QWidget(); w.setLayout(right); h.addWidget(w, 1)
        self.apply_theme(self.settings.value("theme", "Turquoise")); self.goto(0)
        if core.fitz is None: QMessageBox.critical(self, APP_NAME, f"PyMuPDF n'a pas pu être chargé : l'import PDF est désactivé.\nVoir {LOG_FILE}")
        elif not core.OCR_READY and not core.ai_installed(): QTimer.singleShot(600, self.offer_ocr)
        QTimer.singleShot(800, self.startup_data_checks); QTimer.singleShot(1500, self.post_update_notice); QTimer.singleShot(4200, self.offer_year_layout); QTimer.singleShot(2500, self.auto_check_update); QTimer.singleShot(4500, self.auto_backup_check); QTimer.singleShot(7000, self.alerts_check); QTimer.singleShot(9500, self.retention_fix_prompt)
        self.watch_seen = set(json.loads(str(self.settings.value("watch_seen", "[]")) or "[]"))
        self.watch_timer = QTimer(self); self.watch_timer.setInterval(30000); self.watch_timer.timeout.connect(self.watch_tick); self.watch_timer.start()
        log(f"Fenetre principale prete en {time.time() - self._t_start:.1f} s ({self.db.stats()['total']} document(s))")

    def apply_core_settings(self):
        core.SCAN_MODE = str(self.settings.value("scan_mode", "auto"))
        core.ARCHIVE_ENHANCED = str(self.settings.value("archive_enhanced", "true")).lower() == "true"
        core.AI_MODE = str(self.settings.value("ocr_engine", "auto"))
        prec = str(self.settings.value("ai_precision", "standard"))
        if prec != core.AI_PRECISION: core.AI_PRECISION = prec; core.reset_ai()
        core.LEARN_TAGS = str(self.settings.value("learn_tags", "true")).lower() == "true"
        core.CONVERT_FRANCS = str(self.settings.value("convert_francs", "true")).lower() == "true"
        try: core.set_strictness(float(self.settings.value("style_strict", "0.90")))
        except ValueError: core.set_strictness(0.90)
        log(f"Parametres : styles reconnus a {core.KNOWN_THRESHOLD:.0%}+ (confirmation des {core.SIMILAR_THRESHOLD:.0%}), mode scans={core.SCAN_MODE}, moteur={core.AI_MODE}, precision_ia={core.AI_PRECISION}, archivage_embelli={core.ARCHIVE_ENHANCED}, francs={core.CONVERT_FRANCS}")

    def open_settings(self):
        if SettingsDialog(self, self.settings, self.install_ocr).exec():
            self.apply_core_settings(); self.refresh()

    def offer_ocr(self):
        r = QMessageBox.question(self, "OCR - lecture des PDF scannés",
                                 "Le fichier de langue française de l'OCR est absent : les PDF scannés (images) ne pourront pas être lus.\nLes PDF contenant du texte fonctionnent normalement.\n\nLe télécharger maintenant ? (environ 4 Mo, une seule fois, installation automatique)")
        if r == QMessageBox.Yes: self.install_ocr()

    def install_ocr(self):
        self.progress.setVisible(True); self.progress.setValue(0); self.statusBar().showMessage("Téléchargement du français pour l'OCR...")
        self.ocrw = OcrWorker(); self.ocrw.progress.connect(self.progress.setValue); self.ocrw.done.connect(self.ocr_done); self.ocrw.start()

    def ocr_done(self, ok, err):
        self.progress.setVisible(False); self.statusBar().clearMessage()
        if ok: QMessageBox.information(self, "OCR", "OCR français installé : les PDF scannés sont maintenant lus.")
        else: QMessageBox.warning(self, "OCR", f"{err}\n\nVérifiez votre connexion Internet. Vous pouvez aussi copier manuellement fra.traineddata dans :\n{DIRS['ocr']}")
        self.refresh()

    def build_sidebar(self):
        s = QFrame(); s.setObjectName("side"); s.setFixedWidth(230)
        lay = QVBoxLayout(s); lay.setContentsMargins(12, 14, 12, 12)
        logo = QLabel(); logo.setPixmap(QPixmap(resource_path("assets/icon.png")).scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        lay.addWidget(logo, alignment=Qt.AlignCenter)
        t = QLabel(APP_NAME); t.setStyleSheet("font-size:20px;font-weight:700;"); lay.addWidget(t, alignment=Qt.AlignCenter); lay.addSpacing(10)
        self.nav = []
        def sec(txt): lay.addSpacing(6); lay.addWidget(label(txt, "section"))
        def btn(txt, idx, status=None, into=None):
            b = QPushButton(txt); b.setCheckable(True); b.clicked.connect(lambda: self.goto(idx, status)); (into or lay).addWidget(b); self.nav.append((b, idx, status)); return b
        btn("▦  Tableau de bord", 0)
        sec("DOCUMENTS"); btn("📁  Tous les documents", 1, ""); self.pending_btn = btn("⏳  À classer", 1, "en attente")
        self.review_btn = btn("🔎  À vérifier", 1, "à vérifier")
        self.views_lay = QVBoxLayout(); lay.addLayout(self.views_lay)
        sec("ORGANISATION"); btn("🗂  Rangements", 3); btn("🏷  Étiquettes, sujets, règles", 8); self.keep_btn = btn("⚖  Conservation", 5)
        lay.addSpacing(6)
        self.more_btn = QPushButton(""); self.more_btn.clicked.connect(self.toggle_more); lay.addWidget(self.more_btn)
        self.more_box = QWidget(); mb = QVBoxLayout(self.more_box); mb.setContentsMargins(10, 0, 0, 0); mb.setSpacing(4)
        btn("🎯  Styles connus", 2, into=mb); btn("💾  Sauvegarde", 6, into=mb); btn("📜  Journal", 4, into=mb); btn("🩺  Outils et diagnostic", 7, into=mb)
        lay.addWidget(self.more_box); self.set_more(str(self.settings.value("nav_more", "false")).lower() == "true")
        lay.addStretch(); lay.addWidget(label(f"Version {APP_VERSION}", "section"), alignment=Qt.AlignCenter)
        return s

    def set_more(self, on):
        self.more_box.setVisible(bool(on)); self.more_btn.setText("⋯  Moins" if on else "⋯  Plus (styles, sauvegarde, journal, outils)")
        self.settings.setValue("nav_more", "true" if on else "false")

    def toggle_more(self):
        self.set_more(not self.more_box.isVisible())

    def build_topbar(self):
        bar = card(); l = QHBoxLayout(bar)
        self.global_search = QLineEdit(); self.global_search.setPlaceholderText("🔍  Rechercher (titre, contenu, émetteur, numéro)...")
        self.global_search.returnPressed.connect(lambda: (self.doc_search.setText(self.global_search.text()), self.goto(1, "")))
        l.addWidget(self.global_search, 1)
        self.scan_btn = QPushButton("🖨 Scanner"); self.scan_btn.clicked.connect(self.scan_device); l.addWidget(self.scan_btn)
        self.update_btn = QPushButton("⬆ Mises à jour"); self.update_btn.setObjectName("secondary"); self.update_btn.clicked.connect(self.open_updates); l.addWidget(self.update_btn)
        # theme et prenom : dans Parametres (objets conserves, non affiches)
        self.theme_box = QComboBox(); self.theme_box.addItems(list(THEMES)); self.theme_box.setCurrentText(self.settings.value("theme", "Turquoise"))
        self.theme_box.currentTextChanged.connect(self.apply_theme)
        self.user_lbl = label(f"👤 {self.settings.value('user')}", "h2")
        return bar

    def apply_theme(self, name):
        self.theme = THEMES.get(name, THEMES["Turquoise"]); self.settings.setValue("theme", name)
        self.setStyleSheet(make_style(self.theme)); self.refresh()

    def goto(self, idx, status=None):
        if idx in (2, 4, 6, 7) and hasattr(self, "more_box") and not self.more_box.isVisible(): self.set_more(True)
        self.stack.setCurrentIndex(idx)
        if idx == 1: self.status_filter = status or ""
        for b, i, s in self.nav: b.setChecked(i == idx and (idx != 1 or s == (status or "")))
        self.refresh()

    def open_updates(self):
        dlg = UpdateDialog(self, self.settings, self.update_info); dlg.exec()

    def auto_check_update(self):
        """A chaque demarrage : cherche une mise a jour (adresse GitHub integree ou saisie) et la propose ; dit toujours ce qui s'est passe (barre d'etat, journal, fenetre Mises a jour)."""
        if str(self.settings.value("auto_update", "true")).lower() != "true":
            log("Verification des mises a jour au demarrage : desactivee dans la fenetre Mises a jour"); return
        url = core.normalize_update_url(str(self.settings.value("update_url", ""))) or core.default_update_url()
        if not url:
            log("Verification des mises a jour au demarrage : aucune adresse configuree", "WARNING"); self.update_nudge(); return
        log(f"Verification des mises a jour au demarrage : {url}")
        self.statusBar().showMessage("Recherche de mise à jour...", 4000)
        self.cw = CheckWorker(url); self.cw.done.connect(self.auto_checked); self.cw.start()

    def offer_year_layout(self):
        """Une seule fois : propose de ranger la bibliotheque existante par annee."""
        if str(self.settings.value("layout_v2_done", "false")).lower() == "true": return
        try: n = self.db.misplaced_count()
        except Exception: log_exception("Controle du rangement"); return
        self.settings.setValue("layout_v2_done", "true")
        if n: self.reorganize_library(True, n)

    def reorganize_library(self, auto=False, n=None):
        try: n = self.db.misplaced_count() if n is None else n
        except Exception as e: log_exception("Controle du rangement"); QMessageBox.warning(self, "Rangement", str(e)); return
        if not n: QMessageBox.information(self, "Rangement par année", "Tous les documents sont déjà bien rangés."); return
        if QMessageBox.question(self, "Ranger par année", f"{n} document(s) ne sont pas rangés comme prévu (par année ; fiches de paie par destinataire puis année).\n\nArchiveo va les déplacer dans Bibliothèque / Rangement / Année (fiches de paie : Rangement / Destinataire / Année), lire le destinataire des fiches de paie qui n'en ont pas, supprimer les dossiers devenus vides et conserver un journal pour annuler.\nUne copie de la base est faite avant.\n\nFermez les PDF ouverts dans un autre programme, puis continuez." + ("\n\n(Cette proposition n'apparaît qu'une fois ; la commande reste disponible dans Plus > Outils.)" if auto else "")) != QMessageBox.Yes: return
        self.release_previews(); QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            def prog(v, msg): self.statusBar().showMessage(f"Rangement par année : {msg}", 2000); QApplication.processEvents()
            r = self.db.reorganize_by_year(prog)
        except Exception as e: QApplication.restoreOverrideCursor(); log_exception("Rangement par annee"); QMessageBox.warning(self, "Rangement par année", str(e)); return
        QApplication.restoreOverrideCursor(); self.refresh()
        QMessageBox.information(self, "Rangement par année", f"{r['moved']} document(s) déplacé(s), {r['already']} déjà bien rangé(s)" + (f", {r['clients_lus']} destinataire(s) de fiche de paie lu(s) dans le texte" if r.get("clients_lus") else "") + (f", {r['missing']} introuvable(s)" if r["missing"] else "") + (f", {r['errors']} erreur(s) (voir le journal d'Archiveo)" if r["errors"] else "") + f".\n{r['empty_dirs']} dossier(s) vide(s) supprimé(s)." + (f"\n\nJournal (pour annuler) : {r['journal']}" if r["journal"] else ""))

    def open_clients(self):
        self.release_previews(); ClientsDialog(self, self.db).exec(); self.refresh()

    def undo_reorganize_library(self):
        jp = core.last_reorganization_journal()
        if not jp: QMessageBox.information(self, "Annuler le rangement", "Aucun rangement par année à annuler."); return
        if QMessageBox.question(self, "Annuler le rangement", f"Remettre les fichiers à leur emplacement d'avant le rangement du {datetime.datetime.fromtimestamp(jp.stat().st_mtime):%d/%m/%Y %H:%M} ?") != QMessageBox.Yes: return
        self.release_previews(); QApplication.setOverrideCursor(Qt.WaitCursor)
        try: r = self.db.undo_reorganization(jp)
        except Exception as e: QApplication.restoreOverrideCursor(); log_exception("Annulation du rangement"); QMessageBox.warning(self, "Annuler le rangement", str(e)); return
        QApplication.restoreOverrideCursor(); self.refresh()
        QMessageBox.information(self, "Annuler le rangement", f"{r['restored']} document(s) remis à leur place" + (f", {r['missing']} introuvable(s)" if r["missing"] else "") + (f", {r['errors']} erreur(s)" if r["errors"] else "") + ".")

    def post_update_notice(self):
        """Apres une mise a jour (ou un retour arriere) : dit quelle version tourne maintenant, avec ses nouveautes ; signale une installation qui a echoue."""
        res_ = core.read_update_result()
        if res_ and res_[0] != "ok":
            jour_, _ = core.update_paths()
            QMessageBox.warning(self, "Mise à jour non terminée", f"{res_[1] or 'La mise à jour automatique a échoué.'}\n\nVotre version actuelle ({APP_VERSION}) est intacte et vos données n'ont pas été touchées.\nJournal détaillé : {jour_}\n\nVous pouvez réessayer, ou installer la nouvelle version avec l'installateur (bouton « Page des versions » de la fenêtre Mises à jour).")
        last = str(self.settings.value("last_run_version", "")); self.settings.setValue("last_run_version", APP_VERSION)
        if not last or last == APP_VERSION: return
        log(f"Version precedente {last} -> version actuelle {APP_VERSION}")
        notes = ""
        try:
            txt = Path(resource_path("assets/CHANGELOG.md")).read_text(encoding="utf-8")
            mm = re.search(r"^##\s+" + re.escape(APP_VERSION) + r"\b.*?\n(.*?)(?=^##\s|\Z)", txt, re.S | re.M)
            notes = mm.group(1).strip() if mm else ""
        except Exception: pass
        newer = core.vtuple(APP_VERSION) > core.vtuple(last)
        QMessageBox.information(self, f"{APP_NAME} " + ("mis à jour" if newer else "version modifiée"), f"{APP_NAME} fonctionne maintenant en version {APP_VERSION} (précédemment {last}).\nVos documents et réglages sont intacts." + (("\n\nNouveautés :\n" + notes[:1000]) if notes and newer else ""))

    def update_nudge(self):
        """Aucune adresse de mise a jour : le dit une fois, et propose de la saisir."""
        self.update_btn.setText("⬆ Mises à jour : à configurer")
        if str(self.settings.value("update_nudge", "")) == "off": return
        box = QMessageBox(self); box.setWindowTitle("Mises à jour"); box.setIcon(QMessageBox.Information)
        box.setText("Les mises à jour automatiques ne sont pas encore configurées sur ce poste.\n\nSaisissez l'adresse de votre dépôt GitHub (ex. https://github.com/VOUS/Archiveo) : Archiveo vérifiera alors les nouvelles versions à chaque démarrage et vous les proposera.")
        b_ok = box.addButton("Configurer maintenant", QMessageBox.AcceptRole); box.addButton("Plus tard", QMessageBox.RejectRole); b_off = box.addButton("Ne plus demander", QMessageBox.DestructiveRole)
        box.exec(); clicked = box.clickedButton()
        if clicked is b_off: self.settings.setValue("update_nudge", "off")
        elif clicked is b_ok: UpdateDialog(self, self.settings, None).exec()

    def auto_checked(self, info, err):
        stamp = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
        if not info:
            self.settings.setValue("last_update_result", f"{stamp} - vérification impossible ({err})"); self.statusBar().showMessage(f"Mises à jour : {friendly_update_error(err)[:110]}", 9000); return
        if not info["available"]:
            self.settings.setValue("last_update_result", f"{stamp} - à jour (version {APP_VERSION})"); self.statusBar().showMessage(f"{APP_NAME} est à jour (version {APP_VERSION}).", 6000); return
        self.settings.setValue("last_update_result", f"{stamp} - version {info['version']} disponible")
        self.update_info = info; self.update_btn.setText(f"⬆ Mise à jour {info['version']} disponible"); self.update_btn.setObjectName("alert")
        self.update_btn.setStyleSheet(""); self.setStyleSheet(make_style(self.theme)); log(f"Mise a jour disponible : {info['version']}")
        self.propose_update(info)

    def propose_update(self, info):
        if str(self.settings.value("update_skip", "")) == str(info["version"]): return
        notes = (info.get("notes") or "").strip()
        box = QMessageBox(self); box.setWindowTitle("Mise à jour disponible"); box.setIcon(QMessageBox.Information)
        box.setText(f"Archiveo {info['version']} est disponible (vous utilisez la version {APP_VERSION}).\n\n" + (("Nouveautés :\n" + notes[:900] + ("..." if len(notes) > 900 else "") + "\n\n") if notes else "") +
                    "L'installation sauvegarde la version actuelle, conserve votre dossier Data (documents, base, réglages) et redémarre Archiveo.")
        b_ok = box.addButton("⬇ Installer maintenant", QMessageBox.AcceptRole); box.addButton("Plus tard", QMessageBox.RejectRole); b_skip = box.addButton("Ignorer cette version", QMessageBox.DestructiveRole)
        box.exec(); clicked = box.clickedButton()
        if clicked is b_skip: self.settings.setValue("update_skip", str(info["version"])); return
        if clicked is b_ok:
            dlg = UpdateDialog(self, self.settings, info); QTimer.singleShot(0, dlg.install); dlg.exec()

    def page_dashboard(self):
        page = QWidget(); page.setObjectName("page")
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(page); sc.setFrameShape(QFrame.NoFrame)
        g = QVBoxLayout(page); g.setContentsMargins(18, 14, 18, 18)
        head = card(); hl = QHBoxLayout(head); left = QVBoxLayout(); self.welcome = label("", "h1"); left.addWidget(self.welcome)
        rr = QHBoxLayout()
        for txt, fn in (("⚙ Paramètres", self.open_settings), ("⟳ Actualiser", self.refresh)):
            b = QPushButton(txt); b.setObjectName("secondary"); b.clicked.connect(fn); rr.addWidget(b)
        rr.addStretch(); left.addLayout(rr); self.bk_info = label("", "muted"); left.addWidget(self.bk_info); hl.addLayout(left, 2)
        self.kpis = {}
        for key, txt in (("pending", "À classer"), ("review", "Scans à vérifier"), ("watch", "À surveiller (conservation)"), ("total", "Document(s) archivé(s)")):
            v = QVBoxLayout(); n = label("0", "kpi"); self.kpis[key] = n; v.addWidget(n); v.addWidget(label(txt, "muted")); hl.addLayout(v, 1)
        g.addWidget(head)
        qa = card(); ql = QVBoxLayout(qa); row = QHBoxLayout()
        b = QPushButton("🖨  Scanner"); b.setObjectName("quick"); b.clicked.connect(self.scan_device); row.addWidget(b)
        def menu_btn(txt, entries):
            bm = QPushButton(txt); bm.setObjectName("quick"); menu = QMenu(bm)
            for lab_, fn_ in entries: menu.addAction(lab_, fn_)
            bm.setMenu(menu); row.addWidget(bm)
        menu_btn("⬇  Importer", (("📄  Des PDF...", self.import_files), ("📁  Un dossier...", self.import_folder), ("✨  En lot, avec retouche...", self.import_retouch),
                                 ("📱  Depuis mon téléphone...", self.phone_capture), ("✉  Un e-mail...", self.email_dialog)))
        menu_btn("🧰  Plus d'outils", (("✂  Découper un lot", self.split_batch), ("🖨  Feuille intercalaire", self.print_separator), ("💾  Sauvegarder maintenant", self.do_backup),
                                       ("🧪  Contrôle de fiabilité de la lecture", self.reliability_check), ("＋  Ajouter un rappel...", self.upc_add), ("🔍  Détecter les rappels", self.upc_detect), ("📅  Exporter les échéances (.ics)", self.upc_export)))
        row.addStretch(); ql.addLayout(row); g.addWidget(qa)
        uc = card(); self.upc_card = uc; ul = QVBoxLayout(uc); uh = QHBoxLayout(); uh.addWidget(label("À surveiller", "h2")); uh.addStretch()
        bm = QPushButton("Actions"); bm.setObjectName("secondary"); menu = QMenu(bm)
        for txt, fn in (("✔  Fait", self.upc_done), ("✖  Ignorer", self.upc_dismiss), ("⏰  Reporter 7 jours", self.upc_snooze), ("📂  Ouvrir le document", self.upc_open)): menu.addAction(txt, fn)
        bm.setMenu(menu); uh.addWidget(bm); ul.addLayout(uh)
        self.upc_table = QTableWidget(0, 4); self.upc_table.setHorizontalHeaderLabels(["Quand", "Type", "Détail", "Document / sujet"]); self.upc_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.upc_table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.upc_table.setSelectionBehavior(QAbstractItemView.SelectRows); self.upc_table.setMinimumHeight(110); self.upc_table.setMaximumHeight(210)
        self.upc_table.itemDoubleClicked.connect(lambda *_: self.upc_open()); ul.addWidget(self.upc_table)
        self.upc_info = label("", "muted"); ul.addWidget(self.upc_info); g.addWidget(uc)
        grid = QHBoxLayout()
        c1 = card(); l1 = QVBoxLayout(c1); l1.addWidget(label("Documents par rangement", "h2")); self.chart = BarChart(); l1.addWidget(self.chart)
        c2 = card(); l2 = QVBoxLayout(c2); l2.addWidget(label("Documents récents", "h2")); self.recent = QListWidget(); l2.addWidget(self.recent)
        self.recent.itemDoubleClicked.connect(lambda it: open_path(it.data(Qt.UserRole)))
        c3 = card(); l3 = QVBoxLayout(c3); l3.addWidget(label("Ajouter des documents", "h2"))
        dz = DropZone(); dz.dropped.connect(self.import_dropped); dz.clicked.connect(self.import_files); l3.addWidget(dz); l3.addStretch()
        grid.addWidget(c1, 3); grid.addWidget(c2, 3); grid.addWidget(c3, 2); g.addLayout(grid, 1)
        return sc

    def page_documents(self):
        self._subj_ids = {}
        w = QWidget(); w.setObjectName("page"); l = QVBoxLayout(w); l.setContentsMargins(18, 14, 18, 18)
        f = QHBoxLayout(); self.doc_search = QLineEdit(); self.doc_search.setPlaceholderText("Recherche plein texte ou phrase : fiches de paie mars 2025, factures EDF supérieures à 100 €...")
        self.f_cat, self.f_type, self.f_year, self.f_month = QComboBox(), QComboBox(), QComboBox(), QComboBox()
        f.addWidget(self.doc_search, 3)
        for c in (self.f_cat, self.f_type, self.f_year, self.f_month): f.addWidget(c, 1)
        self.filters_btn = QPushButton("Filtres ▾"); self.filters_btn.setObjectName("secondary"); self.filters_btn.setCheckable(True); self.filters_btn.toggled.connect(lambda v: self.more_filters.setVisible(bool(v))); f.addWidget(self.filters_btn)
        l.addLayout(f)
        f2 = QHBoxLayout(); self.f_tag, self.f_subject, self.f_keep, self.f_view = QComboBox(), QComboBox(), QComboBox(), QComboBox()
        for c_ in (self.f_tag, self.f_subject, self.f_keep, self.f_view): f2.addWidget(c_, 1)
        for txt, fn in (("★ Enregistrer cette vue", self.save_view), ("Supprimer la vue", self.delete_view)):
            b = QPushButton(txt); b.setObjectName("secondary"); b.clicked.connect(fn); f2.addWidget(b)
        self.more_filters = QWidget(); self.more_filters.setLayout(f2); f2.setContentsMargins(0, 0, 0, 0); self.more_filters.setVisible(False); l.addWidget(self.more_filters)
        f3 = QHBoxLayout(); self.nl_cb = QCheckBox("🧠 Comprendre les phrases")
        self.nl_cb.setChecked(str(self.settings.value("nl_search", "true")).lower() == "true"); self.nl_cb.toggled.connect(lambda b: (self.settings.setValue("nl_search", "true" if b else "false"), self.refresh_docs()))
        self.nl_info = label("", "muted"); f3.addWidget(self.nl_cb); f3.addWidget(self.nl_info, 1); l.addLayout(f3); self._nl_notes = []
        self.table = QTableWidget(0, 12); self.table.setHorizontalHeaderLabels(["Titre", "Rangement", "Type", "Émetteur", "N°", "Valeur", "Date du document", "Conserver jusqu'au", "Qualité OCR", "Statut", "Étiquettes", "Sujet"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.itemDoubleClicked.connect(lambda *_: self.open_selected())
        split = QSplitter(Qt.Horizontal); split.addWidget(self.table); self.doc_preview = ComparePdfPreview(); split.addWidget(self.doc_preview); split.setSizes([760, 480]); l.addWidget(split, 1)
        self._prev_timer = QTimer(self); self._prev_timer.setSingleShot(True); self._prev_timer.setInterval(120); self._prev_timer.timeout.connect(self.show_doc_preview)
        self.table.currentCellChanged.connect(lambda *_: self._prev_timer.start())
        r = QHBoxLayout()
        for txt, fn, sec in (("Ouvrir le PDF", self.open_selected, False), ("Classer / déplacer...", self.reclassify, True), ("Détails / étiquettes...", self.open_details, True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            r.addWidget(b)
        bm = QPushButton("Plus d'actions"); bm.setObjectName("secondary"); menu = QMenu(bm)
        for lab_, fn_ in (("Voir l'original", self.open_original), ("Retoucher...", self.retouch_selected), ("Relire (OCR)", self.reprocess_selected), ("🎨  Appliquer un style...", self.apply_style_selected),
                          ("🧠  Apprentissage...", self.open_learning), ("Ouvrir le dossier", self.open_folder), ("Modifier en lot...", self.bulk_edit), ("▶  Reprendre le classement en attente", self.resume_pending)):
            menu.addAction(lab_, fn_)
        for title_, entries_ in (("📅  Relire un champ", (("Les dates...", self.fix_dates), ("Les valeurs finales...", lambda: self.fix_fields("amount")), ("Les clients...", lambda: self.fix_fields("client")), ("Les numéros...", lambda: self.fix_fields("number")),
                                                          ("Les émetteurs...", lambda: self.fix_fields("issuer")), ("Les rappels d'échéance...", self.upc_detect))),
                                 ("🧠  Corriger un champ", (("La date...", self.correct_date), ("La valeur finale...", lambda: self.correct_field("amount")), ("Le client...", lambda: self.correct_field("client")), ("Le numéro...", lambda: self.correct_field("number")), ("L'émetteur...", lambda: self.correct_field("issuer")))),
                                 ("📤  Exporter", (("La sélection...", self.export_selection), ("La liste (Excel)...", self.export_list)))):
            sub = menu.addMenu(title_)
            for lab_, fn_ in entries_: sub.addAction(lab_, fn_)
        bm.setMenu(menu); r.addWidget(bm)
        r.addStretch(); bd = QPushButton("🗑 Supprimer"); bd.setObjectName("danger"); bd.clicked.connect(self.delete_documents); r.addWidget(bd); l.addLayout(r)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._search_timer = QTimer(self); self._search_timer.setSingleShot(True); self._search_timer.setInterval(250); self._search_timer.timeout.connect(self.refresh_docs)
        self.doc_search.textChanged.connect(lambda *_: self._search_timer.start())
        for c in (self.f_cat, self.f_type, self.f_year, self.f_month, self.f_tag, self.f_subject, self.f_keep): c.currentTextChanged.connect(self.refresh_docs)
        self.f_view.activated.connect(lambda i: self.apply_view(self.f_view.itemData(i)) if self.f_view.itemData(i) else None)
        return w

    def page_models(self):
        w = QWidget(); w.setObjectName("page"); l = QVBoxLayout(w); l.setContentsMargins(18, 14, 18, 18)
        l.addWidget(label("Styles de documents connus", "h1"))
        l.addWidget(label("Chaque style appris (logo, étiquettes fixes et leur position, mise en page, zones) permet de lire automatiquement les prochains documents du même émetteur. Chaque confirmation « même style » le rend plus précis.", "muted"))
        self.tpl_list = QListWidget(); self.tpl_list.setIconSize(QSize(72, 48)); l.addWidget(self.tpl_list, 1); r = QHBoxLayout()
        b1 = QPushButton("＋ Apprendre un style depuis un PDF (manuel)"); b1.clicked.connect(self.new_template)
        b2 = QPushButton("Supprimer le style"); b2.setObjectName("danger"); b2.clicked.connect(self.delete_template)
        r.addWidget(b1); r.addWidget(b2); r.addStretch(); l.addLayout(r)
        return w

    def page_categories(self):
        w = QWidget(); w.setObjectName("page"); l = QVBoxLayout(w); l.setContentsMargins(18, 14, 18, 18)
        l.addWidget(label("Rangements", "h1"))
        l.addWidget(label("Un rangement est un dossier logique (Banque, Impôts, Licences...). Vous pouvez le renommer : les documents suivent. Vous pouvez aussi appliquer une même règle de conservation à tout un rangement.", "muted"))
        self.cat_list = QListWidget(); self.cat_list.itemDoubleClicked.connect(lambda *_: self.rename_category()); l.addWidget(self.cat_list, 1); r = QHBoxLayout()
        for txt, fn, sec in (("＋ Ajouter", self.add_category, False), ("✎ Renommer", self.rename_category, True), ("🗑 Supprimer (si vide)", self.del_category, True), ("⚖ Règle de conservation du rangement...", self.rule_category, True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            r.addWidget(b)
        r.addStretch(); l.addLayout(r)
        return w

    def page_logs(self):
        w = QWidget(); w.setObjectName("page"); l = QVBoxLayout(w); l.setContentsMargins(18, 14, 18, 18)
        l.addWidget(label(f"Journal d'activité - {LOG_FILE}", "h2")); self.log_view = QTextEdit(); self.log_view.setReadOnly(True); l.addWidget(self.log_view, 1)
        r = QHBoxLayout()
        for txt, fn in (("Ouvrir le dossier du logiciel", lambda: open_path(LOG_FILE.parent)), ("Ouvrir le dossier des données", lambda: open_path(core.DATA)),
                        ("Installer / réparer l'OCR français", self.install_ocr)):
            b = QPushButton(txt); b.setObjectName("secondary"); b.clicked.connect(lambda _=False, fn=fn: fn()); r.addWidget(b)
        r.addStretch(); l.addLayout(r)
        return w

    def page_retention(self):
        w = QWidget(); w.setObjectName("page"); l = QVBoxLayout(w); l.setContentsMargins(18, 14, 18, 18)
        l.addWidget(label("Durées de conservation légales", "h1"))
        meta = core.rules_meta()
        l.addWidget(label(f"Référentiel : {meta.get('source', 'Service-Public.gouv.fr')} - page vérifiée le {fr_date(meta.get('verifie_le', ''))}. Durées minimales indicatives pour les particuliers, ne couvrant pas tous les cas. Archiveo ne supprime jamais rien automatiquement.", "muted"))
        tabs = QTabWidget(); l.addWidget(tabs, 1)
        t1 = QWidget(); v1 = QVBoxLayout(t1)
        top = QHBoxLayout(); self.ret_filter = QComboBox(); self.ret_filter.addItems(["Tous les statuts", "Délai écoulé", "Expire bientôt", "À conserver", "À définir", "Permanent", "Variable"])
        self.ret_filter.currentTextChanged.connect(self.refresh_retention); top.addWidget(label("Statut", "muted")); top.addWidget(self.ret_filter); top.addStretch(); v1.addLayout(top)
        self.ret_table = QTableWidget(0, 7); self.ret_table.setHorizontalHeaderLabels(["Document", "Règle", "Conserver jusqu'au", "Statut", "Événement", "Précision", "Origine"])
        self.ret_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.ret_table.setSelectionBehavior(QAbstractItemView.SelectRows); self.ret_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.ret_table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.ret_table.itemDoubleClicked.connect(lambda *_: self.open_ret_doc())
        rsplit = QSplitter(Qt.Horizontal); rsplit.addWidget(self.ret_table); self.ret_preview = ComparePdfPreview(); rsplit.addWidget(self.ret_preview); rsplit.setSizes([760, 480]); v1.addWidget(rsplit, 1)
        self.ret_table.currentCellChanged.connect(lambda *_: self.show_ret_preview())
        r = QHBoxLayout()
        for txt, fn, sec in (("Ouvrir le PDF", self.open_ret_doc, False), ("Voir l'original", self.open_ret_original, True), ("Définir l'événement / changer la règle...", self.edit_retention, True), ("🗑 Supprimer la sélection", self.delete_ret_document, True), ("⟳ Recalculer toutes les durées...", self.recompute_retention, True), ("↶ Annuler le dernier recalcul", self.undo_recompute, True), ("Ouvrir le dossier", self.open_ret_folder, True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            r.addWidget(b)
        r.addStretch(); v1.addLayout(r); tabs.addTab(t1, "Mes documents")
        t2 = QWidget(); v2 = QVBoxLayout(t2)
        self.ref_search = QLineEdit(); self.ref_search.setPlaceholderText("Rechercher un document (ex. facture, bulletin, bail, impôt...)"); self.ref_search.textChanged.connect(self.fill_reference); v2.addWidget(self.ref_search)
        self.ref_table = QTableWidget(0, 6); self.ref_table.setHorizontalHeaderLabels(["Thème", "Type de document", "Durée appliquée", "Durée officielle", "Statut", "Documents"])
        self.ref_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.ref_table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.ref_table.setWordWrap(True); self.ref_table.setSelectionBehavior(QAbstractItemView.SelectRows); self.ref_table.itemDoubleClicked.connect(lambda *_: self.rule_edit_ret())
        v2.addWidget(label("Une durée vous semble fausse ? Double-cliquez sur la ligne (ou « Modifier la durée ») : la nouvelle durée s'applique aux prochains imports, et vous pouvez recalculer les documents déjà classés. « Rétablir » revient à la valeur officielle à tout moment.", "muted")); v2.addWidget(self.ref_table, 1)
        rb = QHBoxLayout()
        for txt, fn, sec in (("✎ Modifier la durée...", self.rule_edit_ret, False), ("↺ Rétablir la valeur officielle", self.rule_reset_ret, True), ("＋ Règle personnelle...", self.rule_add_ret, True), ("Supprimer la règle personnelle", self.rule_del_ret, True), ("Ouvrir la page officielle", lambda: QDesktopServices.openUrl(QUrl(SOURCE_URL)), True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            rb.addWidget(b)
        rb.addStretch(); v2.addLayout(rb); tabs.addTab(t2, "Règles (modifiables)"); self.fill_reference()
        return w

    # ------------------------------------------------------------------ sauvegarde
    def page_backup(self):
        w = QWidget(); w.setObjectName("page"); l = QVBoxLayout(w); l.setContentsMargins(18, 14, 18, 18)
        l.addWidget(label("Sauvegarde et restauration", "h1"))
        l.addWidget(label("Une sauvegarde est un seul fichier ZIP qui contient la base (documents, styles, rangements), vos réglages, tous les documents classés et les originaux des scans. Copiez-la ensuite sur un disque externe ou un espace cloud : une sauvegarde laissée sur le même disque ne protège pas d'une panne.", "muted"))
        c = card(); cl = QVBoxLayout(c)
        row = QHBoxLayout(); row.addWidget(label("Dossier des sauvegardes", "muted"))
        self.bk_dir = QLineEdit(str(self.settings.value("backup_dir", str(core.default_backup_dir())))); row.addWidget(self.bk_dir, 1)
        b = QPushButton("Parcourir..."); b.setObjectName("secondary"); b.clicked.connect(self.bk_browse); row.addWidget(b); cl.addLayout(row)
        row2 = QHBoxLayout()
        self.bk_auto = QCheckBox("Me proposer une sauvegarde au démarrage si la dernière date de plus de")
        self.bk_auto.setChecked(str(self.settings.value("bk_auto", "true")).lower() == "true")
        self.bk_days = QSpinBox(); self.bk_days.setRange(1, 90); self.bk_days.setValue(int(self.settings.value("bk_days", 7)))
        self.bk_keep = QSpinBox(); self.bk_keep.setRange(1, 50); self.bk_keep.setValue(int(self.settings.value("bk_keep", core.BACKUP_KEEP)))
        for w_ in (self.bk_auto, self.bk_days, label("jour(s)", "muted"), label("   Copies conservées", "muted"), self.bk_keep): row2.addWidget(w_)
        row2.addStretch(); cl.addLayout(row2)
        row3 = QHBoxLayout(); self.bk_enc = QCheckBox("🔒 Chiffrer la sauvegarde avec un mot de passe (AES-256) - demandé à chaque sauvegarde, jamais enregistré")
        self.bk_enc.setChecked(str(self.settings.value("bk_enc", "false")).lower() == "true"); row3.addWidget(self.bk_enc); cl.addLayout(row3)
        row4 = QHBoxLayout(); row4.addWidget(label("Copie automatique vers (disque externe, dossier OneDrive / Google Drive...)", "muted"))
        self.bk_mirror = QLineEdit(str(self.settings.value("bk_mirror", ""))); self.bk_mirror.setPlaceholderText("facultatif"); row4.addWidget(self.bk_mirror, 1)
        bm = QPushButton("Parcourir..."); bm.setObjectName("secondary"); bm.clicked.connect(self.bk_mirror_browse); row4.addWidget(bm); cl.addLayout(row4); l.addWidget(c)
        self.bk_enc.toggled.connect(self.bk_save_settings); self.bk_mirror.editingFinished.connect(self.bk_save_settings)
        for w_ in (self.bk_dir,): w_.editingFinished.connect(self.bk_save_settings)
        self.bk_auto.toggled.connect(self.bk_save_settings); self.bk_days.valueChanged.connect(self.bk_save_settings); self.bk_keep.valueChanged.connect(self.bk_save_settings)
        r = QHBoxLayout()
        for txt, fn, sec in (("💾 Sauvegarder maintenant", self.do_backup, False), ("♻ Restaurer la sélection", self.restore_selected, True),
                             ("Restaurer depuis un fichier...", self.restore_file, True), ("Ouvrir le dossier", lambda: open_path(self.bk_path()), True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            r.addWidget(b)
        r.addStretch(); l.addLayout(r)
        self.bk_table = QTableWidget(0, 3); self.bk_table.setHorizontalHeaderLabels(["Fichier", "Date", "Taille"])
        self.bk_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.bk_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.bk_table.setEditTriggers(QAbstractItemView.NoEditTriggers); l.addWidget(self.bk_table, 1)
        self.bk_status = label("", "muted"); l.addWidget(self.bk_status)
        return w

    def bk_path(self):
        return Path(self.bk_dir.text().strip() or str(core.default_backup_dir()))

    def bk_save_settings(self):
        s = self.settings
        s.setValue("backup_dir", str(self.bk_path())); s.setValue("bk_auto", "true" if self.bk_auto.isChecked() else "false")
        s.setValue("bk_days", self.bk_days.value()); s.setValue("bk_keep", self.bk_keep.value())
        s.setValue("bk_enc", "true" if self.bk_enc.isChecked() else "false"); s.setValue("bk_mirror", self.bk_mirror.text().strip()); self.refresh_backups()

    def bk_mirror_browse(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de copie automatique", self.bk_mirror.text() or str(Path.home()))
        if d: self.bk_mirror.setText(d); self.bk_save_settings()

    def bk_browse(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier des sauvegardes", str(self.bk_path()))
        if d: self.bk_dir.setText(d); self.bk_save_settings()

    def refresh_backups(self):
        if not hasattr(self, "bk_table"): return
        rows = core.list_backups(self.bk_path())
        self.bk_table.setRowCount(0)
        for b in rows:
            i = self.bk_table.rowCount(); self.bk_table.insertRow(i)
            for j, v in enumerate([b["name"], b["mtime"].strftime("%d/%m/%Y %H:%M"), f"{b['size'] / 1048576:.1f} Mo"]):
                it = QTableWidgetItem(v); it.setData(Qt.UserRole, b["path"]); self.bk_table.setItem(i, j, it)

    def do_backup(self):
        if getattr(self, "bkw", None) is not None and self.bkw.isRunning(): return
        self.bk_save_settings(); pw = None
        if self.bk_enc.isChecked():
            pw, ok = QInputDialog.getText(self, "Sauvegarde chiffrée", "Mot de passe de la sauvegarde (à ne pas perdre : sans lui, elle est irrécupérable) :", QLineEdit.Password)
            if not ok or not pw: return
            pw2, ok = QInputDialog.getText(self, "Sauvegarde chiffrée", "Confirmez le mot de passe :", QLineEdit.Password)
            if not ok or pw2 != pw: QMessageBox.warning(self, "Sauvegarde chiffrée", "Les deux mots de passe ne correspondent pas."); return
        self.progress.setVisible(True); self.progress.setValue(0); self.statusBar().showMessage("Sauvegarde en cours...")
        self.bkw = BackupWorker(self.bk_path(), self.bk_keep.value(), pw, self.bk_mirror.text().strip())
        self.bkw.progress.connect(lambda v, msg: (self.progress.setValue(v), self.statusBar().showMessage("Sauvegarde : " + msg))); self.bkw.done.connect(self.backup_done); self.bkw.start()

    def backup_done(self, path, err):
        self.progress.setVisible(False); self.statusBar().clearMessage()
        if path:
            self.settings.setValue("last_backup", datetime.datetime.now().isoformat(timespec="seconds"))
            path, _, mir_err = path.partition("\n")
            self.bk_status.setText(f"✔ Sauvegarde créée : {path}")
            extra = (f"\n\n⚠ Copie automatique impossible : {mir_err}" if mir_err else ("\n\nUne copie a été envoyée vers : " + self.bk_mirror.text().strip() if self.bk_mirror.text().strip() else "\n\nPensez à en copier un exemplaire sur un disque externe ou un cloud."))
            QMessageBox.information(self, "Sauvegarde", f"Sauvegarde terminée :\n{path}" + extra)
        else:
            self.bk_status.setText(f"⚠ {err}"); QMessageBox.warning(self, "Sauvegarde", f"La sauvegarde a échoué :\n{err}\n\nVoir {LOG_FILE}")
        self.refresh()

    def restore_selected(self):
        it = self.bk_table.item(self.bk_table.currentRow(), 0)
        if not it: QMessageBox.information(self, "Restauration", "Sélectionnez d'abord une sauvegarde dans la liste."); return
        self.restore_from(it.data(Qt.UserRole))

    def restore_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Restaurer une sauvegarde", str(self.bk_path()), "Sauvegarde Archiveo (*.zip *.enc)")
        if f: self.restore_from(f)

    def restore_from(self, path):
        self._restore_tmp = None
        if str(path).lower().endswith(".enc"):
            pw, ok = QInputDialog.getText(self, "Sauvegarde chiffrée", "Mot de passe de cette sauvegarde :", QLineEdit.Password)
            if not ok or not pw: return
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try: path = str(core.decrypt_backup(path, pw)); self._restore_tmp = path
            except Exception as e:
                QApplication.restoreOverrideCursor(); QMessageBox.warning(self, "Restauration", str(e)); return
            QApplication.restoreOverrideCursor()
        try: man = core.read_backup_manifest(path)
        except Exception as e: QMessageBox.warning(self, "Restauration", str(e)); return
        if QMessageBox.question(self, "Restaurer cette sauvegarde ?", f"Sauvegarde du {man.get('date', '?')[:16].replace('T', ' ')} (version {man.get('version', '?')}, {man.get('documents', '?')} document(s)).\n\nLa base et les réglages actuels seront remplacés par ceux de la sauvegarde ; les documents manquants seront remis en place. Une sauvegarde de sécurité de l'état actuel est créée avant (dossier Data\\Sauvegardes).\n\nArchiveo se fermera à la fin : relancez-le ensuite.\n\nContinuer ?") != QMessageBox.Yes:
            if getattr(self, "_restore_tmp", None): Path(self._restore_tmp).unlink(missing_ok=True)
            return
        self.restoring = True
        try: self.db.conn.close()
        except Exception: pass
        self.progress.setVisible(True); self.progress.setValue(0)
        self.rsw = RestoreWorker(path)
        self.rsw.progress.connect(lambda v, msg: (self.progress.setValue(v), self.statusBar().showMessage("Restauration : " + msg))); self.rsw.done.connect(self.restore_done); self.rsw.start()

    def restore_done(self, ok, err):
        self.progress.setVisible(False)
        if getattr(self, "_restore_tmp", None):
            try: Path(self._restore_tmp).unlink(missing_ok=True)
            except Exception: pass
        if ok: QMessageBox.information(self, "Restauration", "Restauration terminée. Archiveo va se fermer : relancez-le pour retrouver vos données.")
        else: QMessageBox.warning(self, "Restauration", f"Échec de la restauration :\n{err}\n\nUne sauvegarde de sécurité de l'état précédent est dans Data\\Sauvegardes.\nArchiveo va se fermer ; relancez-le.")
        QApplication.instance().quit()

    def auto_backup_check(self):
        if self.restoring or str(self.settings.value("bk_auto", "true")).lower() != "true": return
        if self.db.stats()["total"] == 0: return
        last = str(self.settings.value("last_backup", ""))
        try: age = (datetime.datetime.now() - datetime.datetime.fromisoformat(last)).days if last else 9999
        except ValueError: age = 9999
        if age >= int(self.settings.value("bk_days", 7)):
            txt = "Aucune sauvegarde n'a encore été faite." if not last else f"La dernière sauvegarde date de {age} jour(s)."
            if QMessageBox.question(self, "Sauvegarde", f"{txt}\n\nFaire une sauvegarde maintenant ?") == QMessageBox.Yes: self.do_backup()

    def fill_reference(self):
        q = core.fold(self.ref_search.text()).strip() if hasattr(self, "ref_search") else ""
        rows = [r for r in core.rules() if not q or q in core.fold(r["theme"] + " " + r["nom"] + " " + r["duree"] + " " + r["precisions"] + " " + " ".join(r["mots"]))]
        self.ref_table.setRowCount(0)
        use = self.db.rule_usage() if hasattr(self, "db") else {}
        for r in rows:
            i = self.ref_table.rowCount(); self.ref_table.insertRow(i)
            off = (r.get("officiel") or {}).get("duree", "") if not r.get("custom") else ""
            st = "Personnelle" if r.get("custom") else ("✎ Modifiée" if r.get("perso") else "Officielle")
            for j, v in enumerate([r["theme"], r["nom"], r["duree"], off, st, str(use.get(r["id"], 0))]):
                it = QTableWidgetItem(v); it.setData(Qt.UserRole, r["id"])
                if r.get("perso") and j == 4: it.setBackground(QColor("#fde68a")); it.setForeground(QColor("#111111"))
                self.ref_table.setItem(i, j, it)
        self.ref_table.resizeRowsToContents()

    def _ref_rule(self):
        it = self.ref_table.item(self.ref_table.currentRow(), 0)
        return core.get_rule(it.data(Qt.UserRole)) if it else None

    def _after_rule_change(self, rule_id):
        n = self.db.rule_usage().get(rule_id, 0)
        if n and QMessageBox.question(self, "Durées de conservation", f"{n} document(s) utilisent cette règle.\nRecalculer leur date « Conserver jusqu'au » avec la durée actuelle ?\n(Vous pourrez annuler ce recalcul. Les dates fixées à la main sont conservées.)") == QMessageBox.Yes:
            res = self.db.recompute_retention(False, only_rule=rule_id); self.db.log_action("conservation", None, f"Règle {rule_id} : {res['date_changee']} date(s) recalculée(s)")
            QMessageBox.information(self, "Durées de conservation", f"{res['date_changee']} date(s) modifiée(s) sur {res['documents']} document(s).")
        self.refresh()

    def rule_edit_ret(self):
        r = self._ref_rule()
        if not r: QMessageBox.information(self, "Règles", "Sélectionnez une règle."); return
        dlg = RuleEditDialog(self, r)
        if dlg.exec() != QDialog.Accepted: return
        v = dlg.values()
        if r.get("custom"): core.custom_rule_save(r["id"], v["theme"], v["nom"], v["mots"], v["mode"], v["annees"], v["jours"], v["evenement"], v["rangement"], r.get("precisions", ""))
        else: core.rule_override_save(r["id"], v["mode"], v["annees"], v["jours"], v["evenement"], v["mots"])
        self.db.log_action("conservation", None, f"Règle {r['id']} modifiée : {core.describe_duration(v)}"); self._after_rule_change(r["id"])

    def rule_reset_ret(self):
        r = self._ref_rule()
        if not r or r.get("custom") or not r.get("perso"): QMessageBox.information(self, "Règles", "Sélectionnez une règle officielle modifiée (statut « Modifiée »)."); return
        if QMessageBox.question(self, "Règles", f"Rétablir la durée officielle de « {r['nom']} » ?") != QMessageBox.Yes: return
        core.rule_override_reset(r["id"]); self.db.log_action("conservation", None, f"Règle {r['id']} rétablie à la valeur officielle"); self._after_rule_change(r["id"])

    def rule_add_ret(self):
        dlg = RuleEditDialog(self, None)
        if dlg.exec() != QDialog.Accepted: return
        v = dlg.values(); rid = core.custom_rule_save("", v["theme"], v["nom"], v["mots"], v["mode"], v["annees"], v["jours"], v["evenement"], v["rangement"])
        self.db.log_action("conservation", None, f"Règle personnelle créée : {v['nom']}"); self.fill_reference(); self.refresh()

    def rule_del_ret(self):
        r = self._ref_rule()
        if not r or not r.get("custom"): QMessageBox.information(self, "Règles", "Seules les règles personnelles peuvent être supprimées."); return
        if QMessageBox.question(self, "Règles", f"Supprimer la règle personnelle « {r['nom']} » ?\n(Les documents déjà classés gardent leur date.)") != QMessageBox.Yes: return
        core.rule_override_reset(r["id"]); self.refresh()

    def refresh_retention(self):
        flt = self.ret_filter.currentText()
        prev = self.selected_ret()
        prev_id = prev["id"] if prev else None
        self.ret_table.setRowCount(0)
        for r in self.db.retention_rows():
            st = core.retention_status(r["keep_mode"], r["keep_until"])
            if flt != "Tous les statuts" and st != flt: continue
            rule = core.get_rule(r["rule_id"])
            until = fr_date(r["keep_until"]) if r["keep_until"] else {"permanent": "Permanent", "variable": "Variable"}.get(r["keep_mode"], "À définir")
            origin = "Date fixée à la main" if r["keep_manual"] else ("Règle choisie" if r["rule_manual"] else "Automatique")
            vals = [r["title"], rule["nom"] if rule else r["rule_id"], until, st, fr_date(r["event_date"]) if r["event_date"] else "", r["keep_note"] or "", origin]
            i = self.ret_table.rowCount(); self.ret_table.insertRow(i)
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v)); it.setData(Qt.UserRole, r["id"])
                if j == 3: it.setBackground(QColor(STATUS_COLORS.get(st, "#94a3b8"))); it.setForeground(QColor("#111111"))
                self.ret_table.setItem(i, j, it)
        if self.ret_table.rowCount():
            row = 0
            if prev_id is not None:
                for i in range(self.ret_table.rowCount()):
                    it = self.ret_table.item(i, 0)
                    if it and it.data(Qt.UserRole) == prev_id: row = i; break
            self.ret_table.selectRow(row)
        self.show_ret_preview()

    def selected_ret(self):
        it = self.ret_table.item(self.ret_table.currentRow(), 0)
        return self.db.conn.execute("SELECT * FROM documents WHERE id=?", (it.data(Qt.UserRole),)).fetchone() if it else None

    def selected_ret_rows(self):
        rows = []
        try:
            rows = sorted({i.row() for i in self.ret_table.selectionModel().selectedRows()})
        except Exception:
            rows = []
        if not rows and self.ret_table.currentRow() >= 0:
            rows = [self.ret_table.currentRow()]
        out = []
        for r in rows:
            it = self.ret_table.item(r, 0)
            if it:
                d = self.db.conn.execute("SELECT * FROM documents WHERE id=?", (it.data(Qt.UserRole),)).fetchone()
                if d: out.append(d)
        return out

    def show_ret_preview(self):
        d = self.selected_ret()
        if not d:
            self.ret_preview.load(""); return
        orig = d["original_path"] if d["original_path"] and Path(d["original_path"]).exists() else None
        self.ret_preview.load(d["stored_path"], orig)

    def open_ret_doc(self):
        d = self.selected_ret()
        if not d:
            QMessageBox.information(self, "Document", "Sélectionnez un document dans la liste."); return
        p = Path(d["stored_path"] or "")
        if not p.exists():
            QMessageBox.warning(self, "Document", f"Fichier introuvable :\n{p}"); return
        open_path(p)

    def open_ret_original(self):
        d = self.selected_ret()
        if not d: return
        if d["original_path"] and Path(d["original_path"]).exists(): open_path(d["original_path"])
        else: QMessageBox.information(self, "Original", "Ce document n'a pas d'original séparé : le fichier archivé est le fichier d'origine.")

    def delete_ret_document(self):
        try: self.release_previews()
        except Exception: pass
        docs = self.selected_ret_rows()
        if not docs:
            QMessageBox.information(self, "Supprimer", "Sélectionnez un ou plusieurs documents (Ctrl ou Maj + clic)."); return
        today = datetime.date.today().isoformat()
        protected = [d for d in docs if d["keep_until"] and d["keep_until"] > today]
        names = "\n".join("• " + str(d["title"] or d["stored_path"])[:70] for d in docs[:6]) + (f"\n• ... et {len(docs) - 6} autre(s)" if len(docs) > 6 else "")
        box = QMessageBox(self); box.setIcon(QMessageBox.Warning); box.setWindowTitle("Supprimer")
        box.setText(f"Supprimer {len(docs)} document(s) ?\n\n{names}")
        info = "« Tout supprimer » efface aussi les PDF, originaux et versions sur le disque (action irréversible, pensez à vos sauvegardes). « Retirer de la liste » ne touche pas aux fichiers. Un instantané de la base est créé avant l'opération."
        if protected:
            info = f"⚠ {len(protected)} document(s) sont encore dans leur durée de conservation légale (par ex. « {str(protected[0]['title'])[:40]} » jusqu'au {fr_date(protected[0]['keep_until'])}).\n\n" + info
        box.setInformativeText(info)
        b_all = box.addButton("Tout supprimer", QMessageBox.DestructiveRole)
        b_list = box.addButton("Retirer de la liste seulement", QMessageBox.AcceptRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec(); cb = box.clickedButton()
        if cb not in (b_all, b_list): return
        try:
            n, files = self.db.delete_documents([d["id"] for d in docs], cb is b_all)
        except Exception as e:
            log_exception("Suppression depuis les durées de conservation"); QMessageBox.warning(self, "Supprimer", f"Suppression impossible :\n{e}"); return
        self.db.log_action("suppression", None, f"{n} document(s) supprimé(s) depuis les durées de conservation ({files} fichier(s))")
        self.refresh(); self.refresh_retention()
        QMessageBox.information(self, "Supprimer", f"{n} document(s) supprimé(s) ({files} fichier(s) effacé(s)).")

    def edit_retention(self):
        d = self.selected_ret()
        if not d: return
        dlg = RetentionEditDialog(self, d)
        if dlg.exec():
            cu = dlg.custom_until()
            if dlg.custom_cb.isChecked() and not cu: QMessageBox.warning(self, "Conservation", "Date non reconnue : utilisez le format JJ/MM/AAAA."); return
            self.db.update_retention(d["id"], dlg.rule_box.currentData() or "", dlg.event_edit.text().strip(), cu); self.db.log_action("conservation", d["id"], "Règle / date modifiée à la main"); self.refresh(); self.refresh_retention()

    def open_ret_folder(self):
        d = self.selected_ret()
        if d: open_path(Path(d["stored_path"]).parent)

    def refresh(self):
        if not hasattr(self, "theme") or self.restoring: return
        s = self.db.stats()
        lb = str(self.settings.value("last_backup", ""))
        self.bk_info.setText("💾 Dernière sauvegarde : " + (fr_date(lb[:10]) if lb else "aucune - pensez à sauvegarder (page Sauvegarde)"))
        self.welcome.setText(f"{'Bonjour' if datetime.datetime.now().hour < 18 else 'Bonsoir'}, {self.settings.value('user')} !")
        self.user_lbl.setText(f"👤 {self.settings.value('user')}")
        for k, lab in self.kpis.items(): lab.setText(str(s[k]))
        on_docs, cur = self.stack.currentIndex() == 1, getattr(self, "status_filter", "")
        self.pending_btn.setText(f"⏳  À classer  ({s['pending']})"); self.pending_btn.setVisible(s["pending"] > 0 or (on_docs and cur == "en attente"))
        self.review_btn.setText(f"🔎  À vérifier  ({s['review']})"); self.review_btn.setVisible(s["review"] > 0 or (on_docs and cur == "à vérifier"))
        self.keep_btn.setText("⚖  Conservation" + (f"  ({s['watch']})" if s["watch"] else ""))
        self.chart.set_data([(r[0], r[1]) for r in s["by_cat"]], self.theme["accent"])
        try: self.refresh_upcoming()
        except Exception: log_exception("Echeances du tableau de bord")
        self.recent.clear()
        for r in s["recent"]:
            it = QListWidgetItem(f"📄 {r['title']}   -   importé le {r['imported_at'][:16].replace('T', ' ')}"); it.setData(Qt.UserRole, r["stored_path"]); self.recent.addItem(it)
        self.cat_list.clear()
        counts = self.db.category_counts()
        for c_ in self.db.categories(): self.cat_list.addItem(f"{c_}  ({counts.get(c_, 0)} document(s))")
        self.tpl_list.clear()
        for t in self.db.templates():
            try: n_lab = len(json.loads(t.get("label_sig") or "[]"))
            except Exception: n_lab = 0
            it = QListWidgetItem(f"{t['name']}\n{t['doc_type']} → {t['category']}  |  {len(t['zones'])} zones  |  {n_lab} étiquettes fixes  |  {int(t.get('sig_samples') or 0)} confirmation(s)")
            it.setData(Qt.UserRole, t["id"])
            for z in t["zones"]:
                if z["field"] == "logo" and z.get("logo_png"):
                    pm = QPixmap(); pm.loadFromData(z["logo_png"]); it.setIcon(QIcon(pm)); break
            self.tpl_list.addItem(it)
        try: self.log_view.setPlainText("\n".join(LOG_FILE.read_text(encoding="utf-8").splitlines()[-400:]))
        except Exception: self.log_view.setPlainText("Journal indisponible.")
        c = self.db.conn
        def fill(box, first, values):
            cur = box.currentText(); box.blockSignals(True); box.clear(); box.addItem(first); box.addItems(values)
            if cur in values: box.setCurrentText(cur)
            box.blockSignals(False)
        fill(self.f_cat, "Tous les rangements", self.db.categories())
        fill(self.f_type, "Tous les types", [r[0] for r in c.execute("SELECT DISTINCT doc_type FROM documents WHERE doc_type<>'' ORDER BY 1")])
        fill(self.f_year, "Toutes les années", [r[0] for r in c.execute("SELECT DISTINCT year FROM documents WHERE year<>'' ORDER BY 1 DESC")])
        fill(self.f_month, "Tous les mois", [f"{i:02d}" for i in range(1, 13)])
        fill(self.f_tag, "Toutes les étiquettes", ["(sans étiquette)"] + [r["name"] for r in self.db.tag_all()])
        subs = self.db.subject_all(); self._subj_ids = {r["name"]: r["id"] for r in subs}
        fill(self.f_subject, "Tous les sujets", ["(sans sujet)"] + [r["name"] for r in subs])
        fill(self.f_keep, "Toute conservation", ["Délai écoulé", "Expire bientôt", "À conserver", "Permanent", "Variable", "À définir"])
        self.f_view.blockSignals(True); self.f_view.clear(); self.f_view.addItem("Vues enregistrées...", None)
        for v_ in self.db.view_all(): self.f_view.addItem("★ " + v_["name"], v_["id"])
        self.f_view.blockSignals(False); self.rebuild_view_buttons(); self.refresh_org(); self.refresh_stats()
        self.refresh_docs(); self.refresh_retention(); self.refresh_backups()

    def doc_filters(self):
        pick = lambda b: None if b.currentIndex() <= 0 else b.currentText()
        sub = -1 if self.f_subject.currentIndex() == 1 else (self._subj_ids.get(self.f_subject.currentText()) if self.f_subject.currentIndex() > 1 else None)
        f = {"q": self.doc_search.text(), "category": pick(self.f_cat), "doc_type": pick(self.f_type), "year": pick(self.f_year), "month": pick(self.f_month),
             "status": self.status_filter or None, "tag": pick(self.f_tag), "subject_id": sub, "keep": pick(self.f_keep)}
        self._nl_notes = []
        if getattr(self, "nl_cb", None) is not None and self.nl_cb.isChecked() and f["q"].strip():
            try:
                r = core.parse_query(f["q"], self.db.vocab())
                if r["filters"]:
                    for k, v in r["filters"].items():
                        if f.get(k) in (None, ""): f[k] = v
                    f["q"] = r["rest"]; self._nl_notes = r["notes"]
            except Exception: log_exception("Recherche par phrase")
        return f

    MAX_ROWS = 1500

    def refresh_docs(self):
        t0 = time.time()
        rows = self.current_rows(); total = len(rows)
        tot_amt, n_amt = core.sum_amounts(rows)
        if hasattr(self, "more_filters") and any(c.currentIndex() > 0 for c in (self.f_tag, self.f_subject, self.f_keep)) and not self.more_filters.isVisible(): self.more_filters.setVisible(True); self.filters_btn.setChecked(True)
        if total > self.MAX_ROWS: rows = rows[:self.MAX_ROWS]
        tmap = self.db.tags_map(); smap = {r["id"]: r["name"] for r in self.db.subject_all()}
        note = (("Compris : " + " · ".join(self._nl_notes)) if self._nl_notes else "")
        if total > self.MAX_ROWS: note = (note + "   " if note else "") + f"⚠ {total} résultats : affichage des {self.MAX_ROWS} premiers, affinez la recherche."
        if n_amt: note = (note + "   " if note else "") + f"Σ {core.fmt_eur(tot_amt)} € sur {n_amt} document(s) avec valeur"
        self.nl_info.setText(note)
        self.table.setUpdatesEnabled(False); self.table.blockSignals(True)
        try:
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                keep = fr_date(r["keep_until"]) if r["keep_until"] else {"permanent": "Permanent", "variable": "Variable", "event": "À définir"}.get(r["keep_mode"] or "", "")
                q = f"{r['ocr_score']:.0%}" if r["ocr"] and r["ocr_score"] is not None else ""
                vals = [r["title"], r["category"], r["doc_type"], r["issuer"], r["number"], r["amount"], r["doc_date"] or "/".join(x for x in (r["month"], r["year"]) if x), keep, q, r["status"],
                        ", ".join(tmap.get(r["id"], [])), smap.get(r["subject_id"], "")]
                for j, v in enumerate(vals):
                    it = QTableWidgetItem(str(v or "")); it.setData(Qt.UserRole, r["id"]); self.table.setItem(i, j, it)
        finally:
            self.table.blockSignals(False); self.table.setUpdatesEnabled(True)
        dt = time.time() - t0
        if dt > 0.4: log(f"Liste des documents : {len(rows)} ligne(s) en {dt:.2f} s")

    def selected(self):
        it = self.table.item(self.table.currentRow(), 0)
        return self.db.conn.execute("SELECT * FROM documents WHERE id=?", (it.data(Qt.UserRole),)).fetchone() if it else None

    # ----- 9.4 : exports
    def current_rows(self):
        return self.db.view_rows(self.doc_filters())

    def selected_rows(self):
        ids = sorted({self.table.item(ix.row(), 0).data(Qt.UserRole) for ix in self.table.selectedIndexes() if self.table.item(ix.row(), 0)})
        return [self.db.conn.execute("SELECT * FROM documents WHERE id=?", (i,)).fetchone() for i in ids]

    def export_selection(self):
        rows = [r for r in self.selected_rows() if r]
        if not rows: QMessageBox.information(self, "Exporter", "Sélectionnez d'abord un ou plusieurs documents (Ctrl ou Maj + clic)."); return
        box = QMessageBox(self); box.setWindowTitle("Dossier justificatif"); box.setIcon(QMessageBox.Question)
        box.setText(f"Exporter {len(rows)} document(s) :")
        b_pdf = box.addButton("Un seul PDF (avec signets)", QMessageBox.AcceptRole); b_zip = box.addButton("Un ZIP de fichiers + index", QMessageBox.AcceptRole); box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec(); cb = box.clickedButton()
        if cb not in (b_pdf, b_zip): return
        merge = cb is b_pdf
        stamp = datetime.date.today().strftime("%Y-%m-%d")
        dest, _ = QFileDialog.getSaveFileName(self, "Enregistrer le dossier", str(Path.home() / f"Dossier_{stamp}.{'pdf' if merge else 'zip'}"), "PDF (*.pdf)" if merge else "ZIP (*.zip)")
        if not dest: return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: done, skipped = core.export_dossier(rows, dest, merge)
        except Exception as e:
            QApplication.restoreOverrideCursor(); log_exception("Export dossier"); QMessageBox.warning(self, "Exporter", f"Export impossible :\n{e}"); return
        QApplication.restoreOverrideCursor()
        txt = f"{len(done)} document(s) exporté(s)." + (f"\n{len(skipped)} fichier(s) introuvable(s) ignoré(s) : " + ", ".join(map(str, skipped[:5])) if skipped else "")
        QMessageBox.information(self, "Exporter", txt)
        self.db.log_action("export", None, f"{len(done)} document(s) -> {dest}")
        if done: open_path(Path(dest).parent)

    def export_list(self):
        rows = self.current_rows()
        if not rows: QMessageBox.information(self, "Exporter", "Aucun document dans la liste affichée."); return
        dest, _ = QFileDialog.getSaveFileName(self, "Exporter la liste", str(Path.home() / f"Archiveo_liste_{datetime.date.today():%Y-%m-%d}.csv"), "CSV Excel (*.csv)")
        if not dest: return
        try:
            n = core.export_csv(rows, dest); tot = str(Path(dest).with_name(Path(dest).stem + "_totaux.csv")); k = core.export_totals_csv(rows, tot)
        except Exception as e:
            log_exception("Export liste"); QMessageBox.warning(self, "Exporter", f"Export impossible :\n{e}"); return
        QMessageBox.information(self, "Exporter", f"{n} document(s) exportés, plus un fichier de totaux ({k} ligne(s) émetteur/année) :\n{tot}\n\nOuvrez-les avec Excel.")

    # ----- 9.4 : dossier surveille, alertes, diagnostic
    def recompute_retention(self, auto=False):
        txt = ("Archiveo va relire chaque document archivé, redéterminer sa règle de conservation avec la table actuelle (en s'appuyant d'abord sur le titre et le haut du document), puis recalculer la date « Conserver jusqu'au ».\n\n"
               "Les règles que vous avez choisies vous-même avec « changer la règle » sont conservées ; seule leur date est recalculée. Aucun document n'est supprimé ni déplacé.\n\nLancer le recalcul ?")
        if QMessageBox.question(self, "Durées de conservation", txt) != QMessageBox.Yes: return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: res = self.db.recompute_retention(True)
        except Exception as e:
            QApplication.restoreOverrideCursor(); log_exception("Recalcul des durees"); QMessageBox.warning(self, "Durées de conservation", str(e)); return False
        QApplication.restoreOverrideCursor()
        lines = "\n".join(f"• {t[:50]} : {a[:28]} → {b[:28]}" + (f" ({fr_date(o)} → {fr_date(n)})" if o and n else "") for t, a, b, o, n in res["exemples"][:6])
        QMessageBox.information(self, "Durées de conservation", f"{res['documents']} document(s) examiné(s).\n• Règle corrigée : {res['regle_changee']}\n• Règle attribuée (document qui n'en avait pas) : {res['attribuees']}\n• Date modifiée : {res['date_changee']}" + (("\n\nExemples :\n" + lines) if lines else ""))
        self.refresh(); return True

    def undo_recompute(self):
        if QMessageBox.question(self, "Durées de conservation", "Annuler le dernier recalcul des durées ?\nLes règles et dates modifiées par ce recalcul retrouvent leur valeur d'avant.") != QMessageBox.Yes: return
        n = self.db.undo_last_recompute()
        QMessageBox.information(self, "Durées de conservation", f"{n} document(s) restauré(s)." if n else "Aucun recalcul à annuler."); self.refresh()

    def retention_fix_prompt(self):
        try:
            if str(self.settings.value("retention_fix_9_4_1", "")) == "done" or self.db.stats()["total"] == 0: return
            self.settings.setValue("retention_fix_9_4_1", "done")
            if QMessageBox.question(self, "Durées de conservation corrigées", "La détection de la règle de conservation a été corrigée : un relevé de compte qui cite, par exemple, une « taxe foncière » ou un « impôt sur le revenu » n'est plus classé par erreur dans cette catégorie (il est conservé 5 ans).\n\nRecalculer maintenant les dates de vos documents déjà archivés ?") == QMessageBox.Yes:
                self.recompute_retention_quiet()
        except Exception:
            log_exception("Proposition de recalcul")

    def recompute_retention_quiet(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: res = self.db.recompute_retention(True)
        finally: QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "Durées de conservation", f"{res['documents']} document(s) examiné(s) : {res['regle_changee']} règle(s) corrigée(s), {res['attribuees']} attribuée(s), {res['date_changee']} date(s) modifiée(s).")
        self.refresh()

    # ----- 9.5 : details, lot, vues
    def selected_ids(self):
        return sorted({self.table.item(ix.row(), 0).data(Qt.UserRole) for ix in self.table.selectedIndexes() if self.table.item(ix.row(), 0)})

    def delete_documents(self):
        self.release_previews()
        rows = [r for r in self.selected_rows() if r]
        if not rows:
            d = self.selected(); rows = [d] if d else []
        if not rows: QMessageBox.information(self, "Supprimer", "Sélectionnez un ou plusieurs documents (Ctrl ou Maj + clic)."); return
        today = datetime.date.today().isoformat()
        protected = [r for r in rows if r["keep_until"] and r["keep_until"] > today]
        names = "\n".join("• " + str(r["title"] or r["stored_path"])[:70] for r in rows[:6]) + (f"\n• ... et {len(rows) - 6} autre(s)" if len(rows) > 6 else "")
        box = QMessageBox(self); box.setIcon(QMessageBox.Warning); box.setWindowTitle("Supprimer")
        box.setText(f"Supprimer {len(rows)} document(s) ?\n\n{names}")
        info = "« Tout supprimer » efface aussi le PDF, l'original du scan et les versions sur le disque (action irréversible, pensez à vos sauvegardes). « Retirer de la liste » ne touche pas aux fichiers."
        if protected: info = f"⚠ {len(protected)} document(s) sont encore dans leur durée de conservation légale (par ex. « {str(protected[0]['title'])[:40]} » jusqu'au {fr_date(protected[0]['keep_until'])}).\n\n" + info
        box.setInformativeText(info)
        b_all = box.addButton("Tout supprimer", QMessageBox.DestructiveRole); b_list = box.addButton("Retirer de la liste seulement", QMessageBox.AcceptRole); box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec(); cb = box.clickedButton()
        if cb not in (b_all, b_list): return
        try: n, files = self.db.delete_documents([r["id"] for r in rows], cb is b_all)
        except Exception as e: log_exception("Suppression de documents"); QMessageBox.warning(self, "Supprimer", f"Suppression impossible :\n{e}"); return
        self.doc_preview.load("")
        self.statusBar().showMessage(f"{n} document(s) supprimé(s)" + (f", {files} fichier(s) effacé(s)." if cb is b_all else " de la liste."), 6000)
        self.refresh()

    def open_details(self):
        d = self.selected()
        if not d: QMessageBox.information(self, "Détails", "Sélectionnez un document."); return
        DocDetailsDialog(self, self.db, d).exec(); self.refresh()

    def bulk_edit(self):
        ids = self.selected_ids()
        if not ids: QMessageBox.information(self, "Modifier en lot", "Sélectionnez un ou plusieurs documents (Ctrl ou Maj + clic)."); return
        dlg = BulkDialog(self, self.db, len(ids))
        if dlg.exec() != QDialog.Accepted: return
        v = dlg.values(); self.db.snapshot("modification_en_lot")
        try:
            if v["add"] or v["remove"]: self.db.tag_apply(ids, add=v["add"], remove=v["remove"])
            if v["subject"] != -2: self.db.subject_set(ids, v["subject"] or None)
            if v["field"] and v["fvalue"]:
                for i in ids: self.db.field_set(i, v["field"], v["fvalue"])
            if v["category"]:
                for i in ids:
                    d = self.db.conn.execute("SELECT * FROM documents WHERE id=?", (i,)).fetchone()
                    if d and d["category"] != v["category"] and Path(d["stored_path"]).exists():
                        dest = core.build_destination(v["category"], d["year"], d["month"], Path(d["stored_path"]).name, d["issuer"], doc_type=d["doc_type"], client=core.doc_client(d)); shutil.move(d["stored_path"], dest)
                        self.db.update_document(i, category=v["category"], stored_path=str(dest))
            for i in ids: self.db.auto_events(i); self.db.log_action("lot", i, "Modification en lot")
        except Exception as e:
            log_exception("Modification en lot"); QMessageBox.warning(self, "Modifier en lot", str(e))
        self.refresh()

    def save_view(self):
        name, ok = QInputDialog.getText(self, "Vue enregistrée", "Nom de la vue (elle apparaîtra dans le menu à gauche) :")
        if not ok or not name.strip(): return
        self.db.view_save(name, self.doc_filters()); self.refresh()

    def delete_view(self):
        vid = self.f_view.currentData()
        if not vid: QMessageBox.information(self, "Vue", "Choisissez d'abord une vue dans la liste."); return
        if QMessageBox.question(self, "Vue", "Supprimer cette vue enregistrée ?") == QMessageBox.Yes: self.db.view_delete(vid); self.refresh()

    def apply_view(self, vid):
        r = next((x for x in self.db.view_all() if x["id"] == vid), None)
        if not r: return
        try: f = json.loads(r["filters"] or "{}")
        except ValueError: f = {}
        self.stack.setCurrentIndex(1); self.status_filter = f.get("status") or ""
        for b, i, s in self.nav: b.setChecked(False)
        self.doc_search.blockSignals(True); self.doc_search.setText(f.get("q", "")); self.doc_search.blockSignals(False)
        def setbox(box, val):
            box.blockSignals(True); box.setCurrentIndex(0)
            if val and box.findText(str(val)) >= 0: box.setCurrentText(str(val))
            box.blockSignals(False)
        setbox(self.f_cat, f.get("category")); setbox(self.f_type, f.get("doc_type")); setbox(self.f_year, f.get("year")); setbox(self.f_month, f.get("month")); setbox(self.f_tag, f.get("tag")); setbox(self.f_keep, f.get("keep"))
        sid = f.get("subject_id"); name = next((n for n, i in self._subj_ids.items() if i == sid), None)
        setbox(self.f_subject, "(sans sujet)" if sid == -1 else name)
        self.refresh_docs()

    def rebuild_view_buttons(self):
        while self.views_lay.count():
            w_ = self.views_lay.takeAt(0).widget()
            if w_: w_.deleteLater()
        for v_ in self.db.view_all():
            if not v_["pinned"]: continue
            b = QPushButton("★  " + v_["name"]); b.clicked.connect(lambda _=False, i=v_["id"]: self.apply_view(i)); self.views_lay.addWidget(b)

    def show_docs(self, **kw):
        self.goto(1, ""); box = {"tag": self.f_tag, "subject": self.f_subject}
        for k, v in kw.items():
            b = box[k]; b.blockSignals(True); b.setCurrentIndex(max(0, b.findText(v))); b.blockSignals(False)
        self.refresh_docs()

    # ----- 9.5 : page Organisation
    def page_organisation(self):
        w = QWidget(); w.setObjectName("page"); l = QVBoxLayout(w); l.setContentsMargins(18, 14, 18, 18)
        l.addWidget(label("Étiquettes, sujets, règles", "h1")); self.org_tabs = QTabWidget(); l.addWidget(self.org_tabs, 1)
        def btns(parent_lay, items):
            r = QHBoxLayout()
            for txt, fn, sec in items:
                b = QPushButton(txt); b.clicked.connect(fn)
                if sec: b.setObjectName("secondary")
                r.addWidget(b)
            r.addStretch(); parent_lay.addLayout(r)
        t = QWidget(); tl = QVBoxLayout(t); tl.addWidget(label("Les étiquettes se cumulent avec le rangement : un document peut en avoir plusieurs (« Impôts 2025 », « Voiture », « Travaux »).", "muted"))
        self.org_tags = QListWidget(); tl.addWidget(self.org_tags, 1)
        btns(tl, (("＋ Nouvelle étiquette", self.tag_new, False), ("Renommer", self.tag_rename, True), ("Supprimer", self.tag_del, True), ("Voir les documents", self.tag_show, True))); self.org_tabs.addTab(t, "Étiquettes")
        t = QWidget(); tl = QVBoxLayout(t); tl.addWidget(label("Champs personnalisés : des informations propres à vos documents (n° de contrat, plaque, n° de série, bailleur...), renseignées dans « Détails / étiquettes » ou par règle.", "muted"))
        self.org_fields = QListWidget(); tl.addWidget(self.org_fields, 1); btns(tl, (("＋ Nouveau champ", self.field_new, False), ("Supprimer", self.field_del, True))); self.org_tabs.addTab(t, "Champs")
        t = QWidget(); tl = QHBoxLayout(t); left = QVBoxLayout(); left.addWidget(label("Sujets (véhicule, logement, contrat...)", "h2")); self.org_subjects = QListWidget(); left.addWidget(self.org_subjects, 1)
        btns(left, (("＋ Nouveau sujet", self.subject_new, False), ("Supprimer", self.subject_del, True), ("Voir les documents", self.subject_show, True), ("📦 Exporter le dossier", self.subject_export, True))); tl.addLayout(left, 1)
        right = QVBoxLayout(); right.addWidget(label("Échéances du sujet (assurance, contrôle technique, garantie, bail...)", "h2"))
        self.org_events = QTableWidget(0, 3); self.org_events.setHorizontalHeaderLabels(["Échéance", "Date", "État"]); self.org_events.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.org_events.setEditTriggers(QAbstractItemView.NoEditTriggers); self.org_events.setSelectionBehavior(QAbstractItemView.SelectRows); right.addWidget(self.org_events, 1)
        btns(right, (("＋ Échéance", self.event_new, False), ("Fait / à faire", self.event_toggle, True), ("Supprimer", self.event_del, True))); tl.addLayout(right, 2)
        self.org_subjects.currentRowChanged.connect(lambda *_: self.refresh_events()); self.org_tabs.addTab(t, "Sujets et échéances")
        t = QWidget(); tl = QVBoxLayout(t); tl.addWidget(label("Règles d'import : à chaque document classé, si la condition est vraie, Archiveo ajoute les étiquettes, affecte le sujet et renseigne les champs (et propose le rangement s'il est vide).", "muted"))
        self.learn_cb = QCheckBox("Apprendre de mes étiquettes : si au moins 2 documents d'un émetteur ont la même étiquette (60 % ou plus), elle est ajoutée aux prochains documents de cet émetteur")
        self.learn_cb.setChecked(str(self.settings.value("learn_tags", "true")).lower() == "true"); self.learn_cb.toggled.connect(self.learn_toggle); tl.addWidget(self.learn_cb)
        self.org_rules = QTableWidget(0, 4); self.org_rules.setHorizontalHeaderLabels(["Règle", "Condition", "Actions", "Active"]); self.org_rules.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.org_rules.setEditTriggers(QAbstractItemView.NoEditTriggers); self.org_rules.setSelectionBehavior(QAbstractItemView.SelectRows); tl.addWidget(self.org_rules, 1)
        btns(tl, (("＋ Nouvelle règle", self.rule_new, False), ("Modifier", self.rule_edit, True), ("Activer / désactiver", self.rule_toggle, True), ("Supprimer", self.rule_del, True), ("Appliquer aux documents existants", self.rule_run, True))); self.org_tabs.addTab(t, "Règles d'import")
        t = QWidget(); tl = QVBoxLayout(t); tl.addWidget(label("Récupère les pièces jointes PDF d'une boîte mail (IMAP) et les envoie au classement. Les messages ne sont ni marqués lus ni supprimés. Le mot de passe n'est jamais enregistré : il est demandé à chaque récupération. Pour Gmail, Outlook.com, etc., créez un mot de passe d'application.", "muted"))
        form = make_form(); s = self.settings
        self.mail_server = QLineEdit(str(s.value("mail_server", ""))); self.mail_server.setPlaceholderText("imap.exemple.fr")
        self.mail_port = QSpinBox(); self.mail_port.setRange(1, 65535); self.mail_port.setValue(int(s.value("mail_port", 993)))
        self.mail_user = QLineEdit(str(s.value("mail_user", ""))); self.mail_folder = QLineEdit(str(s.value("mail_folder", "INBOX")))
        self.mail_ssl = QCheckBox("Connexion sécurisée (SSL)"); self.mail_ssl.setChecked(str(s.value("mail_ssl", "true")).lower() == "true")
        self.mail_days = QSpinBox(); self.mail_days.setRange(1, 365); self.mail_days.setValue(int(s.value("mail_days", 30)))
        for lab_, w_ in (("Serveur IMAP", self.mail_server), ("Port", self.mail_port), ("Identifiant", self.mail_user), ("Dossier de messagerie", self.mail_folder), ("Messages des derniers (jours)", self.mail_days)): form.addRow(lab_, w_)
        form.addRow("", self.mail_ssl); tl.addLayout(form); btns(tl, (("📥 Récupérer les PDF maintenant", self.mail_fetch, False),)); self.mail_info = label("", "muted"); tl.addWidget(self.mail_info); tl.addStretch(); self.org_tabs.addTab(t, "Courriel")
        t = QWidget(); tl = QVBoxLayout(t); tl.addWidget(label("Montants lus sur vos documents classés, par émetteur et par année (somme des valeurs finales : factures, relevés, avis...).", "muted"))
        top = QHBoxLayout(); self.st_year = QComboBox(); self.st_year.currentTextChanged.connect(lambda *_: self.refresh_stats()); top.addWidget(label("Année", "muted")); top.addWidget(self.st_year); top.addStretch(); tl.addLayout(top)
        self.st_chart = BarChart(); tl.addWidget(self.st_chart)
        self.st_table = QTableWidget(0, 4); self.st_table.setHorizontalHeaderLabels(["Émetteur", "Année", "Documents", "Total"]); self.st_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.st_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tl.addWidget(self.st_table, 1); btns(tl, (("⟳ Actualiser", self.refresh_stats, True),)); self.org_tabs.addTab(t, "Montants")
        t = QWidget(); tl = QVBoxLayout(t); tl.addWidget(label("Documents en double, par niveau : identique (même fichier ou même texte), très probable (même numéro, texte et nombres communs, même mise en page), possible (à vérifier). Rien n'est supprimé sans votre accord.", "muted"))
        self.dup_table = QTableWidget(0, 7); self.dup_table.setHorizontalHeaderLabels(["Groupe", "Titre", "Émetteur", "Date", "Valeur", "Importé le", "Fichier"]); self.dup_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.dup_table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.dup_table.setSelectionBehavior(QAbstractItemView.SelectRows); self.dup_table.setSelectionMode(QAbstractItemView.ExtendedSelection); tl.addWidget(self.dup_table, 1)
        btns(tl, (("🔎 Rechercher les doublons", self.refresh_dups, False), ("🧬 Recalculer les empreintes", self.recalc_fp, False), ("Sélectionner tous sauf le premier de chaque groupe", self.dup_select_newer, True), ("🗑 Supprimer la sélection", self.dup_delete, True))); self.dup_info = label("", "muted"); tl.addWidget(self.dup_info); self.org_tabs.addTab(t, "Doublons")
        t = QWidget(); tl = QVBoxLayout(t); tl.addWidget(label("Journal des actions : imports, déplacements, retouches, modifications, exports, restaurations.", "muted"))
        self.org_log = QTableWidget(0, 4); self.org_log.setHorizontalHeaderLabels(["Date", "Action", "Document", "Détail"]); self.org_log.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.org_log.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tl.addWidget(self.org_log, 1); btns(tl, (("⟳ Actualiser", self.refresh_org, True),)); self.org_tabs.addTab(t, "Historique")
        return w

    def learn_toggle(self, on):
        self.settings.setValue("learn_tags", "true" if on else "false"); core.LEARN_TAGS = bool(on)

    def refresh_org(self):
        if not hasattr(self, "org_tags"): return
        def keep(lst, fn):
            cur = lst.currentRow(); lst.clear(); fn(); lst.setCurrentRow(min(cur, lst.count() - 1) if cur >= 0 else -1)
        def f1():
            for r in self.db.tag_all(): it = QListWidgetItem(f"{r['name']}   ({r['n']} document(s))"); it.setData(Qt.UserRole, r["id"]); it.setData(Qt.UserRole + 1, r["name"]); self.org_tags.addItem(it)
        def f2():
            for r in self.db.field_all(): it = QListWidgetItem(f"{r['name']}   -   {r['ftype']}"); it.setData(Qt.UserRole, r["id"]); self.org_fields.addItem(it)
        def f3():
            for r in self.db.subject_all():
                it = QListWidgetItem(f"{r['name']}  [{r['kind']}]   -   {r['n']} document(s), {r['pending']} échéance(s) à venir"); it.setData(Qt.UserRole, r["id"]); it.setData(Qt.UserRole + 1, r["name"]); self.org_subjects.addItem(it)
        keep(self.org_tags, f1); keep(self.org_fields, f2); keep(self.org_subjects, f3); self.refresh_events()
        self.org_rules.setRowCount(0)
        for r in self.db.rule_all():
            try: act = json.loads(r["actions"] or "{}")
            except ValueError: act = {}
            parts = ([f"étiquettes : {', '.join(act['add_tags'])}"] if act.get("add_tags") else []) + ([f"sujet : {act['subject']}"] if act.get("subject") else []) + ([f"rangement : {act['category']}"] if act.get("category") else []) + [f"{k} = {v}" for k, v in (act.get("fields") or {}).items()]
            i = self.org_rules.rowCount(); self.org_rules.insertRow(i)
            for j, v in enumerate([r["name"], f"{core.RULE_FIELDS.get(r['field'], r['field'])} {r['op']} « {r['value']} »", " ; ".join(parts), "Oui" if r["active"] else "Non"]):
                it = QTableWidgetItem(v); it.setData(Qt.UserRole, r["id"]); self.org_rules.setItem(i, j, it)
        self.org_log.setRowCount(0)
        for r in self.db.action_rows(limit=300):
            i = self.org_log.rowCount(); self.org_log.insertRow(i)
            for j, v in enumerate([r["ts"].replace("T", " "), r["action"], r["title"] or "", r["detail"] or ""]): self.org_log.setItem(i, j, QTableWidgetItem(str(v)))

    def _cur(self, lst, role=Qt.UserRole):
        it = lst.currentItem(); return it.data(role) if it else None

    def tag_new(self):
        n, ok = QInputDialog.getText(self, "Étiquette", "Nom de l'étiquette :")
        if ok and n.strip(): self.db.tag_id(n); self.refresh_org()

    def tag_rename(self):
        tid = self._cur(self.org_tags)
        if tid is None: return
        n, ok = QInputDialog.getText(self, "Renommer", "Nouveau nom :", text=self._cur(self.org_tags, Qt.UserRole + 1))
        if ok and n.strip() and not self.db.tag_rename(tid, n): QMessageBox.warning(self, "Étiquette", "Ce nom existe déjà.")
        self.refresh()

    def tag_del(self):
        tid = self._cur(self.org_tags)
        if tid is not None and QMessageBox.question(self, "Étiquette", "Supprimer cette étiquette (les documents sont conservés) ?") == QMessageBox.Yes: self.db.tag_delete(tid); self.refresh()

    def tag_show(self):
        n = self._cur(self.org_tags, Qt.UserRole + 1)
        if n: self.show_docs(tag=n)

    def field_new(self):
        n, ok = QInputDialog.getText(self, "Champ", "Nom du champ (ex. N° de contrat) :")
        if not ok or not n.strip(): return
        t, ok = QInputDialog.getItem(self, "Champ", "Type :", list(core.FIELD_TYPES), 0, False)
        if ok: self.db.field_add(n, t); self.refresh_org()

    def field_del(self):
        fid = self._cur(self.org_fields)
        if fid is not None and QMessageBox.question(self, "Champ", "Supprimer ce champ et toutes ses valeurs ?") == QMessageBox.Yes: self.db.field_delete(fid); self.refresh_org()

    def subject_new(self):
        n, ok = QInputDialog.getText(self, "Sujet", "Nom du sujet (ex. Renault Clio, Appartement Lyon, Contrat EDF) :")
        if not ok or not n.strip(): return
        k, ok = QInputDialog.getItem(self, "Sujet", "Nature :", list(core.SUBJECT_KINDS), 0, False)
        if ok: self.db.subject_id_by_name(n, k); self.refresh_org()

    def subject_export(self):
        sid = self._cur(self.org_subjects); name = self._cur(self.org_subjects, Qt.UserRole + 1)
        if sid is None: QMessageBox.information(self, "Dossier", "Sélectionnez d'abord un sujet."); return
        dest, _ = QFileDialog.getSaveFileName(self, "Enregistrer le dossier du sujet", str(Path.home() / f"Dossier_{safe_name(str(name), 40)}.zip"), "ZIP (*.zip)")
        if not dest: return
        try: n, sk = core.export_subject_dossier(self.db, sid, dest)
        except Exception as e: log_exception("Dossier du sujet"); QMessageBox.warning(self, "Dossier", f"Export impossible :\n{e}"); return
        self.db.log_action("export", None, f"Dossier du sujet {name} : {n} document(s) -> {dest}")
        QMessageBox.information(self, "Dossier", f"{n} document(s) exportés" + (f", {sk} fichier(s) introuvable(s) ignoré(s)" if sk else "") + ", avec l'index et les échéances.\n\n" + str(dest)); open_path(Path(dest).parent)

    def refresh_stats(self):
        if not hasattr(self, "st_table"): return
        cur = self.st_year.currentText(); years = sorted({r["year"] for r in self.db.amount_stats()}, reverse=True)
        self.st_year.blockSignals(True); self.st_year.clear(); self.st_year.addItem("Toutes les années"); self.st_year.addItems(years)
        if cur in years: self.st_year.setCurrentText(cur)
        self.st_year.blockSignals(False)
        y = self.st_year.currentText() if self.st_year.currentIndex() > 0 else None
        rows = self.db.amount_stats(y); self.st_table.setRowCount(0)
        for r in rows:
            i = self.st_table.rowCount(); self.st_table.insertRow(i)
            for j, v in enumerate([r["issuer"], r["year"], str(r["n"]), f"{r['total']:,.2f} €".replace(",", " ").replace(".", ",")]): self.st_table.setItem(i, j, QTableWidgetItem(v))
        agg = {}
        for r in rows: agg[r["issuer"]] = agg.get(r["issuer"], 0) + r["total"]
        self.st_chart.set_data([(k[:12], round(v)) for k, v in sorted(agg.items(), key=lambda x: -x[1])[:8]], self.theme["accent"])

    def refresh_dups(self):
        if not hasattr(self, "dup_table"): return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: groups = self.db.duplicate_groups()
        except Exception as e: log_exception("Recherche des doublons"); groups = []; QMessageBox.warning(self, "Doublons", str(e))
        finally: QApplication.restoreOverrideCursor()
        self.dup_table.setRowCount(0)
        for gi, g in enumerate(groups, 1):
            lab = f"#{gi}  {core.LEVEL_LABELS[g['level']]}" + (f" : {g['reasons'][0]}" if g["reasons"] else "")
            for r in g["docs"]:
                i = self.dup_table.rowCount(); self.dup_table.insertRow(i)
                for j, v in enumerate([lab, r["title"], r["issuer"], r["doc_date"], r["amount"], (r["imported_at"] or "")[:16].replace("T", " "), Path(r["stored_path"] or "").name]):
                    it = QTableWidgetItem(str(v or "")); it.setData(Qt.UserRole, r["id"]); self.dup_table.setItem(i, j, it)
        n = {k: sum(1 for g in groups if g["level"] == k) for k in core.LEVELS}
        self.dup_info.setText((f"{n['identique']} groupe(s) identique(s), {n['tres_probable']} très probable(s), {n['possible']} possible(s). Le premier de chaque groupe (le meilleur scan) est conservé par « Sélectionner tous sauf le premier ». Vérifiez les « possibles » avant de supprimer.") if groups else "Aucun doublon trouvé.")

    def recalc_fp(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            def prog(v, msg): self.statusBar().showMessage(f"Empreintes : {msg}", 2000); QApplication.processEvents()
            n = self.db.ensure_fingerprints(with_pages=True, progress=prog)
        except Exception as e: QApplication.restoreOverrideCursor(); log_exception("Empreintes"); QMessageBox.warning(self, "Doublons", str(e)); return
        QApplication.restoreOverrideCursor(); self.statusBar().showMessage(f"Empreintes calculées pour {n} document(s).", 5000); self.refresh_dups()

    def dup_select_newer(self):
        seen, self_ids = set(), []
        self.dup_table.clearSelection()
        for i in range(self.dup_table.rowCount()):
            g = self.dup_table.item(i, 0).text()
            if g in seen: self.dup_table.selectRow(i)
            else: seen.add(g)
        self.dup_info.setText("Le premier de chaque groupe est conservé (le plus ancien pour les doublons, le meilleur scan pour les quasi-doublons) ; les autres sont sélectionnés.")

    def dup_delete(self):
        ids = sorted({self.dup_table.item(ix.row(), 0).data(Qt.UserRole) for ix in self.dup_table.selectedIndexes() if self.dup_table.item(ix.row(), 0)})
        if not ids: QMessageBox.information(self, "Doublons", "Sélectionnez les documents à supprimer."); return
        if QMessageBox.question(self, "Doublons", f"Supprimer {len(ids)} document(s) et leurs fichiers ?\nUn instantané de la base est créé avant (dossier Data\\Sauvegardes\\_Instantanes).") != QMessageBox.Yes: return
        try: self.db.delete_documents(ids, True)
        except Exception as e: log_exception("Suppression des doublons"); QMessageBox.warning(self, "Doublons", str(e)); return
        self.refresh()

    def subject_del(self):
        sid = self._cur(self.org_subjects)
        if sid is not None and QMessageBox.question(self, "Sujet", "Supprimer ce sujet et ses échéances (les documents sont conservés) ?") == QMessageBox.Yes: self.db.subject_delete(sid); self.refresh()

    def subject_show(self):
        n = self._cur(self.org_subjects, Qt.UserRole + 1)
        if n: self.show_docs(subject=n)

    def refresh_events(self):
        if not hasattr(self, "org_events"): return
        self.org_events.setRowCount(0); sid = self._cur(self.org_subjects)
        if sid is None: return
        today = datetime.date.today().isoformat()
        for r in self.db.event_all(sid):
            st = "✔ fait" if r["done"] else ("⚠ dépassée" if r["due_date"] and r["due_date"] < today else "à venir")
            i = self.org_events.rowCount(); self.org_events.insertRow(i)
            for j, v in enumerate([r["label"], fr_date(r["due_date"]) if r["due_date"] else "", st]):
                it = QTableWidgetItem(v); it.setData(Qt.UserRole, r["id"]); self.org_events.setItem(i, j, it)

    def event_new(self):
        sid = self._cur(self.org_subjects)
        if sid is None: QMessageBox.information(self, "Échéance", "Sélectionnez d'abord un sujet."); return
        lab_, ok = QInputDialog.getText(self, "Échéance", "Intitulé (ex. Contrôle technique, Renouvellement assurance) :")
        if not ok or not lab_.strip(): return
        d, ok = QInputDialog.getText(self, "Échéance", "Date (JJ/MM/AAAA) :")
        iso = parse_fr_date(d) if ok else ""
        if not iso: QMessageBox.warning(self, "Échéance", "Date non reconnue (format JJ/MM/AAAA)."); return
        self.db.event_add(sid, lab_, iso); self.refresh_org()

    def _event_id(self):
        it = self.org_events.item(self.org_events.currentRow(), 0); return it.data(Qt.UserRole) if it else None

    def event_toggle(self):
        eid = self._event_id()
        if eid is None: return
        r = self.db.conn.execute("SELECT done FROM subject_events WHERE id=?", (eid,)).fetchone(); self.db.event_set_done(eid, not r[0]); self.refresh_org()

    def event_del(self):
        eid = self._event_id()
        if eid is not None: self.db.event_delete(eid); self.refresh_org()

    def _rule_id(self):
        it = self.org_rules.item(self.org_rules.currentRow(), 0); return it.data(Qt.UserRole) if it else None

    def rule_new(self):
        dlg = RuleDialog(self, self.db)
        if dlg.exec() == QDialog.Accepted: n, f, o, v, a = dlg.result(); self.db.rule_save(None, n, f, o, v, a); self.refresh_org()

    def rule_edit(self):
        rid = self._rule_id()
        if rid is None: return
        r = self.db.conn.execute("SELECT * FROM import_rules WHERE id=?", (rid,)).fetchone(); dlg = RuleDialog(self, self.db, r)
        if dlg.exec() == QDialog.Accepted: n, f, o, v, a = dlg.result(); self.db.rule_save(rid, n, f, o, v, a, r["active"]); self.refresh_org()

    def rule_toggle(self):
        rid = self._rule_id()
        if rid is None: return
        r = self.db.conn.execute("SELECT * FROM import_rules WHERE id=?", (rid,)).fetchone(); self.db.rule_save(rid, r["name"], r["field"], r["op"], r["value"], json.loads(r["actions"] or "{}"), not r["active"]); self.refresh_org()

    def rule_del(self):
        rid = self._rule_id()
        if rid is not None: self.db.rule_delete(rid); self.refresh_org()

    def rule_run(self):
        if QMessageBox.question(self, "Règles", "Appliquer les règles actives (et les étiquettes apprises) à tous les documents déjà archivés ?\nLes étiquettes sont ajoutées ; un sujet ou un champ déjà renseigné n'est pas écrasé.") != QMessageBox.Yes: return
        n = self.db.rules_apply_existing(); self.db.log_action("règles", None, f"Règles appliquées aux documents existants : {n} document(s) traité(s)")
        QMessageBox.information(self, "Règles", f"{n} document(s) traité(s)."); self.refresh()

    def mail_fetch(self):
        s = self.settings
        for k, w_ in (("mail_server", self.mail_server.text().strip()), ("mail_port", self.mail_port.value()), ("mail_user", self.mail_user.text().strip()), ("mail_folder", self.mail_folder.text().strip() or "INBOX"),
                      ("mail_ssl", "true" if self.mail_ssl.isChecked() else "false"), ("mail_days", self.mail_days.value())): s.setValue(k, w_)
        if not self.mail_server.text().strip() or not self.mail_user.text().strip(): QMessageBox.information(self, "Courriel", "Renseignez le serveur IMAP et l'identifiant."); return
        pw, ok = QInputDialog.getText(self, "Courriel", f"Mot de passe de {self.mail_user.text().strip()} (non enregistré) :", QLineEdit.Password)
        if not ok or not pw: return
        cfg = {"server": self.mail_server.text().strip(), "port": self.mail_port.value(), "user": self.mail_user.text().strip(), "folder": self.mail_folder.text().strip() or "INBOX", "ssl": self.mail_ssl.isChecked(), "days": self.mail_days.value()}
        self.mail_seen = set(json.loads(str(s.value("mail_seen", "[]")) or "[]")); self.mail_info.setText("Connexion à la messagerie..."); QApplication.setOverrideCursor(Qt.WaitCursor)
        self.mailw = MailWorker(cfg, pw, self.mail_seen); self.mailw.done.connect(self.mail_done); self.mailw.start()

    def mail_done(self, files, keys, n, err):
        QApplication.restoreOverrideCursor()
        if err: self.mail_info.setText("⚠ " + err); QMessageBox.warning(self, "Courriel", f"Récupération impossible :\n{err}"); return
        self.mail_seen |= set(keys); self.settings.setValue("mail_seen", json.dumps(sorted(self.mail_seen)[-3000:]))
        self.mail_info.setText(f"{n} message(s) examiné(s), {len(files)} PDF récupéré(s).")
        self.db.log_action("courriel", None, f"{n} message(s), {len(files)} PDF récupéré(s)")
        if files: self.start_scan(files)
        else: QMessageBox.information(self, "Courriel", f"{n} message(s) examiné(s) : aucun nouveau PDF en pièce jointe.")

    def restart_app(self):
        try:
            try: self.db.conn.close()
            except Exception: pass
            args = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(Path(sys.argv[0]).resolve())]
            subprocess.Popen(args, close_fds=True)
        except Exception:
            log_exception("Redemarrage")
        QApplication.instance().quit()

    def change_data_folder(self):
        if self.worker_busy(): return
        size, nfiles = core.data_folders_size(core.DATA, True)
        bk, _ = core.data_folders_size(core.DATA, True)
        d = QFileDialog.getExistingDirectory(self, "Nouveau dossier pour les données d'Archiveo", str(Path(core.DATA).parent))
        if not d: return
        new_root = Path(d)
        try:
            if new_root.exists() and any(new_root.iterdir()): new_root = new_root / "Archiveo_Data"
        except OSError: pass
        ok, msg, warns = core.check_new_data_root(new_root, True)
        if not ok: QMessageBox.warning(self, "Emplacement", msg); return
        box = QMessageBox(self); box.setIcon(QMessageBox.Question); box.setWindowTitle("Changer l'emplacement des données")
        box.setText(f"Déplacer les données vers :\n{new_root}\n\nDe : {core.DATA}\n{nfiles} fichiers, {size / 1e6:.0f} Mo.")
        box.setInformativeText(("⚠ " + "\n⚠ ".join(warns) + "\n\n" if warns else "") + "« Déplacer » copie, vérifie, puis supprime l'ancien dossier au prochain démarrage. « Copier » garde l'ancien dossier intact. Archiveo redémarre ensuite.")
        cb_bk = QCheckBox("Inclure les sauvegardes déjà créées"); cb_bk.setChecked(True); box.setCheckBox(cb_bk)
        b_move = box.addButton("Déplacer", QMessageBox.AcceptRole); b_copy = box.addButton("Copier (garder l'ancien)", QMessageBox.AcceptRole); box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec(); cb = box.clickedButton()
        if cb not in (b_move, b_copy): return
        self.release_previews()
        dlg = MoveDataDialog(self, new_root, cb is b_move, cb_bk.isChecked()); dlg.exec()
        if dlg.error:
            QMessageBox.warning(self, "Emplacement", f"Le changement a échoué : l'ancien dossier est intact.\n\n{dlg.error}"); return
        r = dlg.result or {}
        self.db.log_action("emplacement", None, f"Données copiées vers {new_root} ({r.get('files', 0)} fichiers, {r.get('documents', 0)} documents)")
        QMessageBox.information(self, "Emplacement", f"{r.get('documents', 0)} document(s) et {r.get('files', 0)} fichier(s) copiés vers :\n{new_root}\n\nArchiveo va redémarrer pour utiliser ce nouvel emplacement." + ("\nL'ancien dossier sera supprimé au prochain démarrage, après vérification." if r.get("move") else "\nL'ancien dossier est conservé : vous pourrez le supprimer vous-même."))
        self.restart_app()

    def use_existing_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de données Archiveo existant (contenant Base, Bibliotheque...)", str(Path(core.DATA).parent))
        if not d: return
        try: core.use_existing_data(Path(d))
        except Exception as e: QMessageBox.warning(self, "Emplacement", str(e)); return
        QMessageBox.information(self, "Emplacement", f"Archiveo utilisera :\n{d}\n\nIl va redémarrer."); self.restart_app()

    def worker_busy(self):
        w = getattr(self, "worker", None)
        if w is not None and w.isRunning():
            QMessageBox.information(self, "Emplacement", "Un import est en cours : attendez qu'il se termine."); return True
        return False

    def startup_data_checks(self):
        try:
            if core.DATA_NOTICE: QMessageBox.warning(self, "Dossier de données inaccessible", core.DATA_NOTICE)
            gone = core.finish_pending_cleanup()
            if gone: QMessageBox.information(self, "Ancien dossier supprimé", f"L'ancien dossier de données a été supprimé après vérification :\n{gone}")
            n = self.db.relink_paths()
            if n: QMessageBox.information(self, "Chemins réparés", f"{n} document(s) retrouvés dans le dossier de données actuel.\n"); self.refresh()
        except Exception:
            log_exception("Controles de demarrage")

    def watch_tick(self):
        try:
            if str(self.settings.value("watch_on", "false")).lower() != "true" or core.fitz is None or self.restoring: return
            d = str(self.settings.value("watch_dir", "")).strip()
            if not d or not Path(d).is_dir(): return
            if QApplication.activeModalWidget() is not None: return
            if getattr(self, "worker", None) is not None and self.worker.isRunning(): return
            new = core.watch_candidates(d, self.watch_seen)
            if not new: return
            for _, k in new: self.watch_seen.add(k)
            self.settings.setValue("watch_seen", json.dumps(sorted(self.watch_seen)[-3000:]))
            log(f"Dossier surveille : {len(new)} nouveau(x) PDF")
            self.statusBar().showMessage(f"Dossier surveillé : import de {len(new)} PDF...", 5000)
            self.start_scan([p for p, _ in new])
        except Exception:
            log_exception("Dossier surveille")

    # ----- échéances : rappels de documents, sujets, fin de conservation
    ALERT_KINDS = ("Montant inhabituel", "Document manquant")

    def alerts_ignored(self):
        try: return list(json.loads(str(self.settings.value("alerts_ignored", "[]")) or "[]"))
        except Exception: return []

    def alerts_ignore(self, key):
        lst = self.alerts_ignored()
        if key not in lst: lst.append(key)
        self.settings.setValue("alerts_ignored", json.dumps(lst[-500:]))

    def refresh_upcoming(self):
        if not hasattr(self, "upc_table"): return
        today = datetime.date.today()
        try: alerts = [{"when": a["when"], "kind": a["kind"], "label": a["detail"], "subject": a["title"], "ref": a["key"], "doc_id": a["doc_id"]} for a in self.db.smart_alerts(ignored=self.alerts_ignored())]
        except Exception: log_exception("Alertes intelligentes"); alerts = []
        items = alerts + self.db.upcoming_all(90)
        self.upc_card.setVisible(bool(items))
        self.upc_table.setRowCount(len(items))
        for i, it in enumerate(items):
            alert = it["kind"] in self.ALERT_KINDS
            try: dd = (datetime.date.fromisoformat(it["when"]) - today).days
            except ValueError: dd = 0
            when = "À vérifier" if alert else (f"{fr_date(it['when'])}  (" + (f"en retard de {-dd} j" if dd < 0 else ("aujourd'hui" if dd == 0 else f"dans {dd} j")) + ")")
            vals = [when, it["kind"], it["label"], it["subject"] or ""]
            for j, v in enumerate(vals):
                cell = QTableWidgetItem(str(v)); cell.setData(Qt.UserRole, it)
                if dd < 0 and not alert: cell.setForeground(QBrush(QColor("#b91c1c")))
                self.upc_table.setItem(i, j, cell)
        late = sum(1 for it in items if it["kind"] not in self.ALERT_KINDS and it["when"] < today.isoformat())
        self.upc_info.setText((f"{len(alerts)} alerte(s), " if alerts else "") + f"{len(items) - len(alerts)} échéance(s) dans les 90 jours" + (f", dont {late} en retard." if late else "."))

    def upc_current(self):
        r = self.upc_table.currentRow(); it = self.upc_table.item(r, 0) if r >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def upc_done(self):
        it = self.upc_current()
        if not it: return
        if it["kind"] == "Rappel": self.db.reminder_done(it["ref"])
        elif it["kind"] == "Sujet": self.db.event_set_done(it["ref"], True)
        elif it["kind"] in self.ALERT_KINDS: self.alerts_ignore(it["ref"])
        else: QMessageBox.information(self, "Conservation", "La fin d'une durée de conservation se gère dans la page « Conservation » (supprimer le document ou conserver)."); return
        self.refresh()

    def upc_snooze(self):
        it = self.upc_current()
        if not it: return
        if it["kind"] != "Rappel": QMessageBox.information(self, "Reporter", "Seuls les rappels de documents peuvent être reportés."); return
        self.db.reminder_snooze(it["ref"], 7); self.refresh()

    def upc_dismiss(self):
        it = self.upc_current()
        if not it: return
        if it["kind"] == "Rappel": self.db.reminder_dismiss(it["ref"])
        elif it["kind"] == "Sujet": self.db.event_set_done(it["ref"], True)
        elif it["kind"] in self.ALERT_KINDS: self.alerts_ignore(it["ref"])
        else: QMessageBox.information(self, "Conservation", "Cette échéance de conservation ne peut pas être ignorée ici."); return
        self.refresh()

    def upc_open(self):
        it = self.upc_current()
        if not it or not it.get("doc_id"): return
        r = self.db.conn.execute("SELECT stored_path FROM documents WHERE id=?", (it["doc_id"],)).fetchone()
        if r and r["stored_path"] and Path(r["stored_path"]).exists(): open_path(r["stored_path"])

    def upc_add(self):
        txt, ok = QInputDialog.getText(self, "Nouveau rappel", "Intitulé (ex. Renouveler l'assurance auto) :")
        if not ok or not txt.strip(): return
        ds, ok = QInputDialog.getText(self, "Nouveau rappel", "Date (JJ/MM/AAAA) :")
        iso = parse_fr_date(ds) if ok else None
        if not iso: QMessageBox.warning(self, "Rappel", "Date non reconnue : utilisez le format JJ/MM/AAAA."); return
        d = self.selected() if hasattr(self, "table") else None
        self.db.reminder_add(d["id"] if d else None, txt.strip(), iso, "manuel"); self.refresh()

    def upc_detect(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: n = self.db.detect_reminders_all()
        finally: QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "Rappels", f"{n} nouveau(x) rappel(s) détecté(s) dans vos documents." if n else "Aucun nouveau rappel détecté."); self.refresh()

    def upc_export(self):
        f, _ = QFileDialog.getSaveFileName(self, "Exporter les échéances", "Archiveo_echeances.ics", "Calendrier (*.ics)")
        if not f: return
        try: n = self.db.export_ics(f)
        except Exception as e: log_exception("Export ICS"); QMessageBox.warning(self, "Calendrier", str(e)); return
        QMessageBox.information(self, "Calendrier", f"{n} échéance(s) exportée(s) (alarmes 7 jours et 1 jour avant).\nImportez ce fichier dans Outlook, Google Agenda ou le calendrier de votre téléphone.")

    def notify(self, title, text):
        """Notification Windows (zone de notification) ; False si indisponible."""
        try:
            if QSystemTrayIcon.isSystemTrayAvailable():
                if not hasattr(self, "tray"):
                    self.tray = QSystemTrayIcon(self.windowIcon(), self); self.tray.messageClicked.connect(lambda: self.goto(0))
                self.tray.show(); self.tray.showMessage(title, text, QSystemTrayIcon.Information, 12000); return True
        except Exception: log_exception("Notification Windows")
        return False

    def print_separator(self):
        n, ok = QInputDialog.getInt(self, "Feuille intercalaire", "Nombre de feuilles à préparer :", 5, 1, 50)
        if not ok: return
        f, _ = QFileDialog.getSaveFileName(self, "Enregistrer les feuilles intercalaires", "Intercalaires_Archiveo.pdf", "PDF (*.pdf)")
        if not f: return
        try: core.make_separator_pdf(f, n)
        except Exception as e: log_exception("Feuille intercalaire"); QMessageBox.warning(self, "Intercalaire", str(e)); return
        QMessageBox.information(self, "Feuille intercalaire", "Imprimez ce PDF, puis glissez une feuille entre chaque document dans le chargeur. À la numérisation, cochez « Découper le lot en documents » (onglet « Traitement et OCR ») : Archiveo reconnaît ces feuilles et sépare les documents.")
        open_path(f)

    def phone_capture(self):
        try: dlg = PhoneDialog(self, DIRS["tmp"] / "telephone")
        except Exception as e: log_exception("Capture depuis le telephone"); QMessageBox.warning(self, "Téléphone", f"Impossible de démarrer la réception :\n{e}"); return
        res = dlg.exec(); files = [f for f in dlg.files if Path(f).exists()]
        if files and (res == QDialog.Accepted or QMessageBox.question(self, "Téléphone", f"Importer les {len(files)} document(s) reçu(s) ?") == QMessageBox.Yes): self.start_scan(files)

    def reliability_check(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            def prog(v, msg): self.statusBar().showMessage(f"Contrôle de fiabilité : {msg}", 2000); QApplication.processEvents()
            rep = self.db.reliability_report(progress=prog)
        except Exception as e:
            QApplication.restoreOverrideCursor(); log_exception("Controle de fiabilite"); QMessageBox.warning(self, "Contrôle de fiabilité", str(e)); return
        QApplication.restoreOverrideCursor(); self.statusBar().clearMessage()
        if not rep["docs"]: QMessageBox.information(self, "Contrôle de fiabilité", "Aucun document classé avec du texte à relire pour l'instant."); return
        log("Controle de fiabilite : " + ", ".join(f"{k}={s['ok']}/{s['n']}" for k, s in rep["fields"].items()) + f" ; {len(rep['details'])} ecart(s)")
        ReliabilityDialog(self, rep).exec()

    def alerts_check(self):
        try:
            mode = str(self.settings.value("alerts_mode", "toast"))
            if str(self.settings.value("alerts_on", "true")).lower() != "true" or mode == "none": return
            today = datetime.date.today().isoformat()
            if self.settings.value("last_alert") == today: return
            cnt = {"Délai écoulé": 0, "Expire bientôt": 0}
            for r in self.db.retention_rows():
                st = core.retention_status(r["keep_mode"], r["keep_until"])
                if st in cnt: cnt[st] += 1
            ev = self.db.events_due(30)
            rem = [x for x in self.db.upcoming_all(30) if x["kind"] == "Rappel"]
            al = self.db.smart_alerts(ignored=self.alerts_ignored())
            if not any(cnt.values()) and not ev and not rem and not al: return
            self.settings.setValue("last_alert", today)
            if mode == "toast":
                lines = []
                if al: lines.append(f"{len(al)} alerte(s) : " + " ; ".join(f"{a['title']} ({a['kind'].lower()})" for a in al[:2]) + (" ..." if len(al) > 2 else ""))
                if rem: lines.append(f"{len(rem)} rappel(s) dans les 30 jours : " + " ; ".join(f"{fr_date(x['when'])} {x['label'][:40]}" for x in rem[:3]) + (" ..." if len(rem) > 3 else ""))
                if ev: lines.append(f"{len(ev)} échéance(s) de sujets")
                if any(cnt.values()): lines.append(f"Conservation : {cnt['Délai écoulé']} délai(s) écoulé(s), {cnt['Expire bientôt']} bientôt")
                if self.notify("Archiveo - échéances", "\n".join(lines)): return
            parts = []
            if al: parts.append("Alertes :\n" + "\n".join(f"• {a['title']} : {a['detail']}" for a in al[:8]))
            if rem: parts.append("Rappels (30 jours) :\n" + "\n".join(f"• {fr_date(x['when'])} : {x['label']}" for x in rem[:8]) + (f"\n• ... et {len(rem) - 8} autre(s)" if len(rem) > 8 else ""))
            if any(cnt.values()): parts.append(f"Durées de conservation :\n• {cnt['Délai écoulé']} document(s) dont le délai est écoulé\n• {cnt['Expire bientôt']} document(s) dont le délai expire dans les 6 mois")
            if ev: parts.append("Échéances de vos sujets (30 jours) :\n" + "\n".join(f"• {e['subject']} : {e['label']} le {fr_date(e['due_date'])}" for e in ev[:8]) + (f"\n• ... et {len(ev) - 8} autre(s)" if len(ev) > 8 else ""))
            if QMessageBox.question(self, "Échéances", "\n\n".join(parts) + "\n\nAfficher le détail ?") == QMessageBox.Yes: self.goto(0 if (rem or ev or al) else 5)
        except Exception:
            log_exception("Alertes d'echeances")

    def page_tools(self):
        w = QWidget(); w.setObjectName("page"); l = QVBoxLayout(w); l.setContentsMargins(18, 14, 18, 18)
        l.addWidget(label("Outils et diagnostic", "h1"))
        c0 = card(); v0 = QVBoxLayout(c0); v0.addWidget(label("À propos", "h2"))
        v0.addWidget(label(f"{APP_NAME}  -  version {APP_VERSION}", "step"))
        v0.addWidget(label(f"Compilation du {fr_date(core.BUILD_DATE)}  ·  Python {sys.version.split()[0]}  ·  PyMuPDF {getattr(core.fitz, 'VersionBind', '?') if core.fitz else 'absent'}\nDonnées : {core.data_root()}", "muted"))
        rv = QHBoxLayout(); bv = QPushButton("Historique des versions"); bv.setObjectName("secondary"); bv.clicked.connect(self.show_changelog); bc = QPushButton("Copier le numéro de version"); bc.setObjectName("secondary")
        bc.clicked.connect(lambda: (QApplication.clipboard().setText(f"{APP_NAME} {APP_VERSION} ({core.BUILD_DATE})"), self.statusBar().showMessage("Numéro de version copié.", 3000))); bf = QPushButton("🧪 Contrôle de fiabilité de la lecture"); bf.setObjectName("secondary"); bf.clicked.connect(self.reliability_check); rv.addWidget(bv); rv.addWidget(bc); rv.addWidget(bf); rv.addStretch(); v0.addLayout(rv); l.addWidget(c0)
        c5 = card(); v5 = QVBoxLayout(c5); v5.addWidget(label("Rangement des fichiers : par année (paie : par destinataire)", "h2"))
        v5.addWidget(label("Les documents sont rangés dans Bibliothèque / Rangement / Année (« Sans date » si la date est inconnue). Les fiches de paie sont rangées par destinataire : Rangement / Destinataire / Année (« Sans destinataire » si le nom n'est pas lu). Cette commande range d'un seul coup tous les documents déjà classés, supprime les dossiers devenus vides et crée un journal permettant d'annuler.", "muted"))
        r5 = QHBoxLayout(); b5 = QPushButton("📅 Ranger toute la bibliothèque"); b5.clicked.connect(lambda: self.reorganize_library(False)); b5u = QPushButton("↩ Annuler le dernier rangement"); b5u.setObjectName("secondary"); b5u.clicked.connect(self.undo_reorganize_library)
        r5.addWidget(b5); r5.addWidget(b5u); r5.addStretch(); v5.addLayout(r5); l.addWidget(c5)
        c6 = card(); v6 = QVBoxLayout(c6); v6.addWidget(label("Destinataires", "h2"))
        v6.addWidget(label("Regroupe les différentes écritures d'un même destinataire (par exemple « Clair DUPONT » et « DUPONT Claire »). Les fiches de paie sont déplacées dans le dossier du nom choisi.", "muted"))
        b6 = QPushButton("👥 Gérer les destinataires..."); b6.clicked.connect(self.open_clients); r6 = QHBoxLayout(); r6.addWidget(b6); r6.addStretch(); v6.addLayout(r6); l.addWidget(c6)
        c1 = card(); v = QVBoxLayout(c1); v.addWidget(label("Dossier surveillé", "h2"))
        v.addWidget(label("Déposez (ou faites enregistrer par votre scanner) des PDF dans ce dossier : Archiveo les importe et les classe tout seul, un fichier à la fois, toutes les 30 secondes quand aucune fenêtre n'est ouverte. Les fichiers ne sont ni déplacés ni supprimés.", "muted"))
        row = QHBoxLayout(); self.watch_dir = QLineEdit(str(self.settings.value("watch_dir", ""))); self.watch_dir.setPlaceholderText("Dossier à surveiller..."); row.addWidget(self.watch_dir, 1)
        bb = QPushButton("Parcourir..."); bb.setObjectName("secondary"); bb.clicked.connect(self.watch_browse); row.addWidget(bb); v.addLayout(row)
        self.watch_on = QCheckBox("Importer automatiquement les nouveaux PDF de ce dossier"); self.watch_on.setChecked(str(self.settings.value("watch_on", "false")).lower() == "true")
        self.watch_on.toggled.connect(self.watch_save); self.watch_dir.editingFinished.connect(self.watch_save); v.addWidget(self.watch_on); l.addWidget(c1)
        c2 = card(); v2 = QVBoxLayout(c2); v2.addWidget(label("Échéances", "h2"))
        self.alerts_on = QCheckBox("Au démarrage (une fois par jour), m'avertir des documents dont le délai de conservation est écoulé ou expire dans 6 mois")
        self.alerts_on.setChecked(str(self.settings.value("alerts_on", "true")).lower() == "true"); self.alerts_on.toggled.connect(lambda b: self.settings.setValue("alerts_on", "true" if b else "false")); v2.addWidget(self.alerts_on); l.addWidget(c2)
        c4 = card(); v4 = QVBoxLayout(c4); v4.addWidget(label("Verrouillage", "h2"))
        v4.addWidget(label("Demande un code à chaque démarrage d'Archiveo. Le code n'est jamais enregistré en clair. Si vous l'oubliez, fermez Archiveo et supprimez les lignes « lock_hash » et « lock_salt » du fichier Data\\Config\\archiveo.ini.", "muted"))
        self.lock_lbl = label("", "step"); v4.addWidget(self.lock_lbl); rl = QHBoxLayout()
        for txt, fn, sec in (("Définir / changer le code...", self.lock_set, False), ("Supprimer le code", self.lock_remove, True)):
            b = QPushButton(txt); b.clicked.connect(fn)
            if sec: b.setObjectName("secondary")
            rl.addWidget(b)
        rl.addStretch(); v4.addLayout(rl); l.addWidget(c4); self.lock_refresh()
        c3 = card(); v3 = QVBoxLayout(c3); v3.addWidget(label("Diagnostic", "h2"))
        r = QHBoxLayout(); b1 = QPushButton("Lancer le diagnostic"); b1.clicked.connect(self.run_diag); b0 = QPushButton("Test complet (PDF d'exemple)"); b0.clicked.connect(self.run_selftest); b2 = QPushButton("Copier le rapport d'erreur"); b2.setObjectName("secondary"); b2.clicked.connect(self.copy_diag)
        b3 = QPushButton("Ouvrir le journal"); b3.setObjectName("secondary"); b3.clicked.connect(lambda: open_path(LOG_FILE)); b4 = QPushButton("Tests sur mes documents (Corpus)..."); b4.setObjectName("secondary"); b4.clicked.connect(self.run_corpus_ui)
        b5 = QPushButton("⚡ Optimiser la base..."); b5.setObjectName("secondary"); b5.clicked.connect(self.optimize_db_ui)
        r.addWidget(b1); r.addWidget(b0); r.addWidget(b4); r.addWidget(b5); r.addWidget(b2); r.addWidget(b3); r.addStretch(); v3.addLayout(r)
        self.diag_table = QTableWidget(0, 3); self.diag_table.setHorizontalHeaderLabels(["Contrôle", "État", "Détail"]); self.diag_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.diag_table.setEditTriggers(QAbstractItemView.NoEditTriggers); v3.addWidget(self.diag_table, 1); l.addWidget(c3, 1)
        self.diag_rows = []
        return w

    def watch_browse(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier à surveiller", self.watch_dir.text() or str(Path.home()))
        if d: self.watch_dir.setText(d); self.watch_save()

    def watch_save(self, *_):
        self.settings.setValue("watch_dir", self.watch_dir.text().strip()); self.settings.setValue("watch_on", "true" if self.watch_on.isChecked() else "false")

    def run_diag(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: self.diag_rows = core.run_diagnostic(self.db)
        finally: QApplication.restoreOverrideCursor()
        self.diag_table.setRowCount(0)
        lab = {"ok": ("✔ OK", "#16a34a"), "warn": ("⚠ Attention", "#d97706"), "err": ("✖ Erreur", "#dc2626")}
        for n, s, d in self.diag_rows:
            i = self.diag_table.rowCount(); self.diag_table.insertRow(i)
            it = QTableWidgetItem(lab[s][0]); it.setForeground(QColor(lab[s][1]))
            self.diag_table.setItem(i, 0, QTableWidgetItem(n)); self.diag_table.setItem(i, 1, it); self.diag_table.setItem(i, 2, QTableWidgetItem(d))
        self.diag_table.resizeRowsToContents()

    def run_corpus_ui(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de test (PDF + attendu.json) : par ex. un dossier « Corpus »", str(Path.home()))
        if not d: return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: lines, ok, ko, new = core.run_corpus(d, self.db.templates())
        except Exception as e:
            QApplication.restoreOverrideCursor(); log_exception("Corpus"); QMessageBox.warning(self, "Corpus", str(e)); return
        QApplication.restoreOverrideCursor()
        rep_txt = f"Corpus {d}\n{ok} conforme(s), {ko} différent(s), {new} nouveau(x)\n\n" + "\n".join(lines)
        try: (Path(d) / "rapport.txt").write_text(rep_txt, encoding="utf-8")
        except Exception: pass
        dd = QDialog(self); dd.setWindowTitle("Résultat des tests sur mes documents"); fit_screen(dd, 860, 620); lay = QVBoxLayout(dd); t = QTextEdit(); t.setReadOnly(True); t.setPlainText(rep_txt); lay.addWidget(t, 1)
        row = QHBoxLayout(); row.addStretch()
        b = QPushButton("Adopter ces résultats comme nouvelle référence"); b.setObjectName("secondary"); b.clicked.connect(lambda: (core.run_corpus(d, self.db.templates(), update=True), QMessageBox.information(dd, "Corpus", "Référence mise à jour (attendu.json)."), dd.accept()))
        c_ = QPushButton("Fermer"); c_.clicked.connect(dd.accept); row.addWidget(b); row.addWidget(c_); lay.addLayout(row); dd.exec()

    def show_changelog(self):
        d = QDialog(self); d.setWindowTitle(f"Historique des versions - {APP_NAME} {APP_VERSION}"); fit_screen(d, 760, 640); lay = QVBoxLayout(d)
        t = QTextEdit(); t.setReadOnly(True)
        try: t.setPlainText(Path(resource_path("assets/CHANGELOG.md")).read_text(encoding="utf-8"))
        except Exception: t.setPlainText("Historique indisponible.")
        lay.addWidget(t); b = QPushButton("Fermer"); b.clicked.connect(d.accept); lay.addWidget(b); d.exec()

    def copy_diag(self):
        QApplication.clipboard().setText(core.error_report(self.db)); self.statusBar().showMessage("Rapport d'erreur (diagnostic + journal) copié : collez-le dans votre message.", 6000)

    def run_selftest(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: self.diag_rows = core.selftest(self.db)
        finally: QApplication.restoreOverrideCursor()
        self.diag_table.setRowCount(0)
        lab = {"ok": ("✔ OK", "#16a34a"), "warn": ("⚠ Attention", "#d97706"), "err": ("✖ Erreur", "#dc2626")}
        for n, s, d in self.diag_rows:
            i = self.diag_table.rowCount(); self.diag_table.insertRow(i)
            it = QTableWidgetItem(lab[s][0]); it.setForeground(QColor(lab[s][1]))
            self.diag_table.setItem(i, 0, QTableWidgetItem(n)); self.diag_table.setItem(i, 1, it); self.diag_table.setItem(i, 2, QTableWidgetItem(d))
        self.diag_table.resizeRowsToContents()

    # ----- verrouillage
    def lock_refresh(self):
        self.lock_lbl.setText("🔒 Code actif : demandé au démarrage." if self.settings.value("lock_hash") else "🔓 Aucun code : Archiveo s'ouvre directement.")

    def lock_set(self):
        if self.settings.value("lock_hash"):
            cur, ok = QInputDialog.getText(self, "Verrouillage", "Code actuel :", QLineEdit.Password)
            if not ok or not core.lock_check(cur, str(self.settings.value("lock_salt")), str(self.settings.value("lock_hash"))): QMessageBox.warning(self, "Verrouillage", "Code actuel incorrect."); return
        p1, ok = QInputDialog.getText(self, "Verrouillage", "Nouveau code (au moins 4 caractères) :", QLineEdit.Password)
        if not ok: return
        if len(p1) < 4: QMessageBox.warning(self, "Verrouillage", "Code trop court (4 caractères minimum)."); return
        p2, ok = QInputDialog.getText(self, "Verrouillage", "Confirmez le code :", QLineEdit.Password)
        if not ok or p2 != p1: QMessageBox.warning(self, "Verrouillage", "Les deux codes ne correspondent pas."); return
        salt, h = core.lock_hash(p1); self.settings.setValue("lock_salt", salt); self.settings.setValue("lock_hash", h); self.lock_refresh()

    def lock_remove(self):
        if not self.settings.value("lock_hash"): return
        cur, ok = QInputDialog.getText(self, "Verrouillage", "Code actuel :", QLineEdit.Password)
        if not ok or not core.lock_check(cur, str(self.settings.value("lock_salt")), str(self.settings.value("lock_hash"))): QMessageBox.warning(self, "Verrouillage", "Code incorrect."); return
        self.settings.remove("lock_hash"); self.settings.remove("lock_salt"); self.lock_refresh()

    def open_selected(self):
        d = self.selected()
        if d: open_path(d["stored_path"])

    def show_doc_preview(self):
        d = self.selected()
        if not d: self.doc_preview.load(""); return
        orig = d["original_path"] if d["original_path"] and Path(d["original_path"]).exists() else None
        self.doc_preview.load(d["stored_path"], orig)

    def open_original(self):
        d = self.selected()
        if not d: return
        if d["original_path"] and Path(d["original_path"]).exists(): open_path(d["original_path"])
        else: QMessageBox.information(self, "Original", "Ce document n'a pas d'original séparé : le fichier archivé est le fichier d'origine.")

    def retouch_selected(self):
        d = self.selected()
        if not d or core.fitz is None: return
        src = d["original_path"] if d["original_path"] and Path(d["original_path"]).exists() else d["stored_path"]
        st = ScanStudio(self, src)
        if st.exec() != QDialog.Accepted or not st.result_path: return
        orig = d["original_path"]
        if not orig or not Path(orig).exists():
            orig = str(core.orig_dest(Path(d["stored_path"]))); Path(orig).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(d["stored_path"], orig)
        self.db.version_add(d["id"], d["stored_path"], "Avant retouche"); self.db.log_action("retouche", d["id"], "Retouché dans l'atelier scan")
        shutil.copy2(st.result_path, d["stored_path"])
        doc = fitz.open(st.result_path); text = "\n".join(p.get_text() for p in doc); doc.close()
        self.db.update_document(d["id"], original_path=orig, text=text, ocr=1, ocr_score=round(core.text_quality(text), 2), scan_info="Retouché dans l'atelier scan")
        log(f"Document #{d['id']} retouche : {d['stored_path']} (original : {orig})")
        self.refresh(); self.show_doc_preview()

    def open_folder(self):
        d = self.selected()
        if d: open_path(Path(d["stored_path"]).parent)

    def release_previews(self):
        """Ferme les apercus pour que Windows ne verrouille aucun fichier avant un deplacement / une suppression."""
        for nm in ("doc_preview", "ret_preview"):
            pv = getattr(self, nm, None)
            if pv is not None:
                try: pv.load("")
                except Exception: pass
        for p in (self, getattr(self, "settings_dlg", None)):
            pv = getattr(p, "ret_preview", None) if p is not None else None
            if pv is not None:
                try: pv.load("")
                except Exception: pass

    def reclassify(self):
        d = self.selected()
        if not d: return
        cats = self.db.categories()
        cat, ok = QInputDialog.getItem(self, "Déplacer", "Nouveau rangement :", cats, cats.index(d["category"]) if d["category"] in cats else 0, False)
        if not ok: return
        dest = core.build_destination(cat, d["year"], d["month"], Path(d["stored_path"]).name, d["issuer"], doc_type=d["doc_type"], client=core.doc_client(d))
        self.release_previews()
        try: dest = core.safe_move(d["stored_path"], dest)
        except PermissionError as e:
            log_exception("Deplacement"); QMessageBox.warning(self, "Déplacer", str(e)); self.show_doc_preview(); return
        self.db.update_document(d["id"], category=cat, stored_path=str(dest), status="classé"); self.db.log_action("déplacement", d["id"], f"{d['category']} -> {cat}"); log(f"Document deplace vers {cat} : {dest}"); self.refresh()

    def apply_style_selected(self):
        """Rattache des documents deja classes (style inconnu ou mal reconnu) a un style connu : relit leurs champs avec ses zones et affine le style."""
        rows = [r for r in self.selected_rows() if r]
        if not rows:
            d = self.selected(); rows = [d] if d else []
        if not rows or core.fitz is None: QMessageBox.information(self, "Style", "Sélectionnez un ou plusieurs documents."); return
        self.release_previews()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: a = core.analyze_pdf(rows[0]["stored_path"], self.db.templates(), known_issuers=self.db.known_issuers())
        except Exception as e:
            QApplication.restoreOverrideCursor(); log_exception("Appliquer un style"); QMessageBox.warning(self, "Style", f"Lecture impossible :\n{e}"); return
        QApplication.restoreOverrideCursor()
        pk = PickStyleDialog(self, self.db, a, allow_new=False, allow_later=False)
        if pk.exec() != QDialog.Accepted or not pk.choice or pk.choice[0] != "tpl": return
        tid = pk.choice[1]; n = bad = 0
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for r in rows:
                try:
                    b = core.analyze_pdf(r["stored_path"], self.db.templates(), force_tpl_id=tid, known_issuers=self.db.known_issuers())
                    kw = dict(template_id=tid, template_score=b["template_score"] or b["cand_score"])
                    for col, key in (("issuer", "issuer"), ("number", "number"), ("amount", "amount")):
                        if b.get(key): kw[col] = b[key]
                    if b.get("date"): kw.update(doc_date=b["date"])
                    if b.get("year"): kw.update(year=b["year"], month=b.get("month") or "")
                    if b.get("doc_type"): kw["doc_type"] = b["doc_type"]
                    self.db.update_document(r["id"], **kw)
                    if b.get("page_sig") and n < 5: self.db.reinforce_template(tid, b.get("page_hash", ""), b["page_sig"])
                    self.db.log_action("style", r["id"], f"Rattaché au style #{tid}"); n += 1
                except Exception: log_exception(f"Style sur {r['id']}"); bad += 1
        finally: QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "Style", f"{n} document(s) rattaché(s) au style choisi" + (f" ({bad} échec(s), voir le journal)." if bad else ".") + "\nLe rangement n'a pas changé : utilisez « Classer / déplacer... » si besoin.")
        self.refresh()

    def fix_dates(self):
        """Relit la date des documents (selection, ou tous si rien n'est selectionne) pour remplacer une date d'impression / d'import par la vraie date du document."""
        rows = [r for r in self.selected_rows() if r]
        self.confirm_redetect([r["id"] for r in rows] or None, not rows)

    def confirm_redetect(self, ids, only_suspect, intro="documents auraient une date différente (lue dans le texte, hors dates d'impression, de téléchargement et d'import)"):
        changes = self.db.redetect_dates(ids, only_suspect=only_suspect)
        if not changes: QMessageBox.information(self, "Dates", "Aucune date à corriger" + (" : aucun document n'a une date proche de son import." if only_suspect else ".")); return 0
        lines = "\n".join(f"• {str(t or '')[:45]} : {fr_date(o) if o else '(vide)'} → {fr_date(n) if _ISO.fullmatch(n) else n}" for _, t, o, n in changes[:10]) + (f"\n• ... et {len(changes) - 10} autre(s)" if len(changes) > 10 else "")
        if QMessageBox.question(self, "Relire les dates", f"{len(changes)} {intro} :\n\n{lines}\n\nAppliquer ? Les durées de conservation sont recalculées et les fichiers sont rangés dans le dossier de la bonne année.") != QMessageBox.Yes: return 0
        done = self.db.redetect_dates(ids, only_suspect=only_suspect, apply=True); n = len(done)
        self.release_previews()
        try: mv = self.db.relocate_documents([x[0] for x in done])["moved"]
        except Exception: log_exception("Rangement apres correction de date"); mv = 0
        QMessageBox.information(self, "Dates", f"{n} date(s) corrigée(s)" + (f", {mv} fichier(s) rangé(s) dans le bon dossier d'année." if mv else ".")); self.refresh()
        return n

    def correct_date(self):
        d = self.selected()
        if not d: QMessageBox.information(self, "Date", "Sélectionnez un document."); return
        self.release_previews()
        dlg = DateFixDialog(self, self.db, d)
        if dlg.exec() != QDialog.Accepted or not dlg.result_iso: return
        similar = self.db.correct_doc_date(d["id"], dlg.result_iso)
        try: self.db.relocate_documents([d["id"]])
        except Exception: log_exception("Rangement apres correction de date")
        if dlg.picked and d["template_id"] and QMessageBox.question(self, "Zone « date » du style", "Mémoriser l'emplacement sélectionné comme zone « date » du style de ce document ?") == QMessageBox.Yes:
            self.db.set_zone(d["template_id"], "date", dlg.picked[0], dlg.picked[1], "Date")
        self.refresh()
        if similar and QMessageBox.question(self, "Apprentissage", f"Date corrigée : {fr_date(dlg.result_iso)}.\nArchiveo a appris le libellé de cette date pour ce style / cet émetteur.\n\n{len(similar)} autre(s) document(s) du même style ou émetteur : les relire avec ce nouvel apprentissage ?") == QMessageBox.Yes:
            self.confirm_redetect(similar, False, "documents du même style / émetteur auraient une autre date avec ce que vous venez d'apprendre")
        elif not similar: QMessageBox.information(self, "Apprentissage", f"Date corrigée : {fr_date(dlg.result_iso)}. Le libellé est appris pour les prochains documents.")

    def fix_fields(self, field):
        """Relit la valeur finale ou le client des documents selectionnes (ou de ceux qui n'en ont pas) avec la lecture tolerante et les libelles appris."""
        rows = [r for r in self.selected_rows() if r]
        self.confirm_redetect_field(field, [r["id"] for r in rows] or None, not rows)

    def confirm_redetect_field(self, field, ids, only_suspect, intro=None):
        nom = FIELD_FR[field]
        changes = self.db.redetect_field(field, ids, only_suspect=only_suspect)
        if not changes: QMessageBox.information(self, nom.capitalize(), f"Aucune {nom} à corriger" + (f" : tous les documents ont déjà une {nom}." if only_suspect else ".")); return 0
        lines = "\n".join(f"• {str(t or '')[:40]} : {o or '(vide)'} → {n}" for _, t, o, n in changes[:10]) + (f"\n• ... et {len(changes) - 10} autre(s)" if len(changes) > 10 else "")
        intro = intro or f"documents auraient {'une autre' if field == 'amount' else 'un autre'} {nom} (lecture tolérante des vieux scans et libellés appris)"
        if QMessageBox.question(self, "Relire", f"{len(changes)} {intro} :\n\n{lines}\n\nAppliquer ?") != QMessageBox.Yes: return 0
        done = self.db.redetect_field(field, ids, only_suspect=only_suspect, apply=True); n = len(done); mv = 0
        if field == "client":
            self.release_previews()
            try: mv = self.db.relocate_documents([x[0] for x in done])["moved"]
            except Exception: log_exception("Rangement apres correction du client")
        QMessageBox.information(self, nom.capitalize(), f"{n} document(s) mis à jour" + (f", {mv} fiche(s) de paie rangée(s) dans le dossier du bon destinataire." if mv else ".")); self.refresh()
        return n

    def correct_field(self, field):
        d = self.selected()
        if not d: QMessageBox.information(self, "Correction", "Sélectionnez un document."); return
        nom = {"amount": "la valeur finale", "client": "le client", "number": "le numéro", "issuer": "l'émetteur"}[field]
        self.release_previews()
        dlg = FieldFixDialog(self, self.db, d, field)
        if dlg.exec() != QDialog.Accepted or not dlg.result_value: return
        similar = self.db.correct_doc_field(d["id"], field, dlg.result_value)
        if field == "client":
            try: self.db.relocate_documents([d["id"]])
            except Exception: log_exception("Rangement apres correction du client")
        zf = {"amount": "montant", "client": "client", "number": "numero", "issuer": "emetteur"}[field]
        if dlg.picked and d["template_id"] and QMessageBox.question(self, "Zone du style", f"Mémoriser l'emplacement sélectionné comme zone « {zf} » du style de ce document ?") == QMessageBox.Yes:
            self.db.set_zone(d["template_id"], zf, dlg.picked[0], dlg.picked[1], zf.capitalize())
        self.refresh()
        if similar and QMessageBox.question(self, "Apprentissage", f"Correction enregistrée ({nom}) : {dlg.result_value}.\nArchiveo a appris le libellé pour ce style / cet émetteur.\n\n{len(similar)} autre(s) document(s) du même style ou émetteur : les relire avec ce nouvel apprentissage ?") == QMessageBox.Yes:
            self.confirm_redetect_field(field, similar, False)
        elif not similar: QMessageBox.information(self, "Apprentissage", f"Correction enregistrée ({nom}) : {dlg.result_value}. Le libellé est appris pour les prochains documents.")

    def open_learning(self):
        LearningDialog(self, self.db).exec()

    def optimize_db_ui(self):
        if QMessageBox.question(self, "Optimiser la base", "Optimiser la base de données ?\nUn instantané de sécurité est créé, puis l'index de recherche est reconstruit et le fichier compacté (quelques secondes à quelques minutes selon le nombre de documents). Aucun document n'est modifié.") != QMessageBox.Yes: return
        self.release_previews(); QApplication.setOverrideCursor(Qt.WaitCursor)
        try: r = self.db.optimize_db()
        except Exception as e:
            QApplication.restoreOverrideCursor(); log_exception("Optimisation de la base"); QMessageBox.warning(self, "Optimiser la base", f"Optimisation impossible :\n{e}"); return
        QApplication.restoreOverrideCursor()
        steps = "\n".join(f"• {k} : {v:.1f} s" for k, v in r["steps"].items())
        QMessageBox.information(self, "Optimiser la base", f"Terminé en {r['seconds']:.1f} s.\nTaille : {r['before'] / 1e6:.1f} Mo → {r['after'] / 1e6:.1f} Mo\nRecherche « facture » : {r['search_hits']} résultat(s) en {r['search_ms']:.0f} ms\n\n{steps}\n\nRecherche plein texte : {'activée' if core.FTS_OK else 'indisponible (recherche classique)'}.")
        self.refresh()

    def reprocess_selected(self):
        d = self.selected()
        if not d: return
        if not core.ocr_possible():
            QMessageBox.warning(self, "OCR", "Aucun moteur OCR disponible (Paramètres > Installer / réparer l'OCR français)."); return
        if QMessageBox.question(self, "Relire le document", "Relire ce document avec le mode vieux scans (redressement, nettoyage, plusieurs lectures) ?\nLe PDF d'origine n'est pas modifié ; le texte indexé est mis à jour.") != QMessageBox.Yes: return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: r = core.reprocess_pdf(d["stored_path"])
        except Exception as e:
            log_exception("Relecture"); QApplication.restoreOverrideCursor(); QMessageBox.warning(self, "Relecture", str(e)); return
        QApplication.restoreOverrideCursor()
        if not r["ocr"]:
            QMessageBox.information(self, "Relecture", "Ce document contient déjà du texte exploitable : rien à relire."); return
        self.db.update_ocr(d["id"], r["text"], round(r["score"], 2), r["info"], "")
        log(f"Relecture document #{d['id']} : qualite={r['score']:.2f} {r['info']}")
        QMessageBox.information(self, "Relecture", f"Qualité de lecture : {r['score']:.0%}\n{r['info']}")
        self.refresh()

    def add_category(self):
        n, ok = QInputDialog.getText(self, "Nouveau rangement", "Nom du rangement :")
        if ok and not self.db.add_category(n): QMessageBox.warning(self, "Rangement", "Nom vide ou déjà existant.")
        self.refresh()

    def rename_category(self):
        it = self.cat_list.currentItem()
        if not it: QMessageBox.information(self, "Rangement", "Sélectionnez un rangement."); return
        old = it.text().split("  (")[0]
        n, ok = QInputDialog.getText(self, "Renommer le rangement", f"Nouveau nom pour « {old} » :", text=old)
        if not ok or not n.strip() or n.strip() == old: return
        if not self.db.rename_category(old, n.strip()): QMessageBox.warning(self, "Rangement", "Ce nom existe déjà.")
        self.refresh()

    def rule_category(self):
        it = self.cat_list.currentItem()
        if not it: QMessageBox.information(self, "Rangement", "Sélectionnez un rangement."); return
        cat = it.text().split("  (")[0]
        dlg = ApplyCategoryRuleDialog(self, cat)
        if dlg.exec() != QDialog.Accepted: return
        n = self.db.apply_rule_category(cat, dlg.rule_box.currentData() or "", dlg.event_edit.text().strip(), dlg.only_unset.isChecked())
        QMessageBox.information(self, "Rangement", f"{n} document(s) du rangement « {cat} » mis à jour." if n else "Aucun document à mettre à jour.")
        self.refresh()

    def del_category(self):
        it = self.cat_list.currentItem()
        if it and not self.db.delete_category(it.text().split("  (")[0]): QMessageBox.warning(self, "Rangement", "Ce rangement contient des documents.")
        self.refresh()

    def new_template(self):
        if core.fitz is None: return
        f, _ = QFileDialog.getOpenFileName(self, "PDF exemple", "", "PDF (*.pdf)")
        if f and TemplateEditor(self, self.db, f).exec(): self.refresh()

    def delete_template(self):
        it = self.tpl_list.currentItem()
        if it and QMessageBox.question(self, "Supprimer", "Supprimer ce style ?") == QMessageBox.Yes: self.db.delete_template(it.data(Qt.UserRole)); self.refresh()

    def import_files(self):
        f, _ = QFileDialog.getOpenFileNames(self, "Importer des PDF", "", "PDF (*.pdf)"); self.start_scan(f)

    def import_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Importer un dossier")
        if d:
            files = [str(p) for p in Path(d).rglob("*.pdf")]
            if files: self.start_scan(files)
            else: QMessageBox.information(self, "Import", "Aucun PDF trouvé.")

    def scan_device(self, preset=None):
        if core.fitz is None: return
        d = ScannerDialog(self, self.settings, preset)
        if d.exec() != QDialog.Accepted or not d.result_path: return
        path, origs = d.result_path, {}
        orig = d.original_path or d.result_path
        if d.original_path: origs[path] = d.original_path
        if d.retouch:
            st = ScanStudio(self, path, import_mode=True); res = st.exec()
            if res == QDialog.Accepted and st.result_path: origs[st.result_path] = orig; path = st.result_path
            elif res == ScanStudio.SKIP: return
        if d.split_requested:
            try:
                if len(fitz.open(path)) > 1:
                    sd = SplitDialog(self, self.db, path)
                    if sd.exec() == QDialog.Accepted:
                        files = sd.files(); self.db.log_action("découpage", None, f"Lot numérisé : {len(files)} document(s)"); self.start_scan(files); return
            except Exception as e: log_exception("Decoupage du lot numerise"); QMessageBox.warning(self, "Découper", str(e))
        self.start_scan([path], origs)

    def email_dialog(self, files=None):
        if core.fitz is None: return
        dlg = EmailDialog(self, str(self.settings.value("email_att", "true")).lower() == "true")
        for f in files or []: dlg.files.append(f); dlg.flist.addItem(Path(f).name)
        if dlg.exec() != QDialog.Accepted: return
        self.settings.setValue("email_att", "true" if dlg.att_cb.isChecked() else "false")
        pdfs = self.convert_emails(dlg.files, dlg.pasted(), dlg.att_cb.isChecked())
        if pdfs: self.start_scan(pdfs)

    def convert_emails(self, files, pasted=None, with_att=True):
        out_dir = DIRS["tmp"] / f"emails_{datetime.datetime.now():%Y%m%d_%H%M%S}"; pdfs, errs = [], []
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for f in files:
                try: pdfs += core.email_to_files(f, out_dir, with_att)
                except Exception as e: log_exception(f"E-mail {f}"); errs.append(f"{Path(f).name} : {e}")
            if pasted:
                try: pdfs += core.email_to_files(pasted, out_dir, with_att)
                except Exception as e: log_exception("E-mail colle"); errs.append(f"Texte collé : {e}")
        finally: QApplication.restoreOverrideCursor()
        if errs: QMessageBox.warning(self, "E-mail", "Certains messages n'ont pas pu être convertis :\n\n" + "\n".join(errs))
        if pdfs: self.db.ensure_email_rule(); self.db.log_action("e-mail", None, f"{len(pdfs)} PDF issus d'e-mails")
        return pdfs

    def import_dropped(self, files):
        mails = [f for f in files if Path(f).suffix.lower() in (".eml", ".msg")]; pdfs = [f for f in files if f not in mails]
        allp = (self.convert_emails(mails, None, str(self.settings.value("email_att", "true")).lower() == "true") if mails else []) + pdfs
        if allp: self.start_scan(allp)

    def split_batch(self):
        if core.fitz is None: return
        f, _ = QFileDialog.getOpenFileName(self, "PDF contenant plusieurs documents (lot numérisé)", "", "PDF (*.pdf)")
        if not f: return
        try: dlg = SplitDialog(self, self.db, f)
        except Exception as e: log_exception("Decoupage : ouverture"); QMessageBox.warning(self, "Découper", str(e)); return
        if dlg.exec() != QDialog.Accepted: return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: files = dlg.files()
        except Exception as e:
            QApplication.restoreOverrideCursor(); log_exception("Decoupage"); QMessageBox.warning(self, "Découper", f"Découpage impossible :\n{e}"); return
        QApplication.restoreOverrideCursor(); self.db.log_action("découpage", None, f"{Path(f).name} : {len(files)} document(s)"); self.start_scan(files)

    def import_retouch(self):
        """Importer et retoucher en lot : on choisit les PDF (ou un dossier), on regle la retouche une seule fois (apercu sur n'importe quel fichier du lot), elle s'applique a tous."""
        if core.fitz is None: return
        box = QMessageBox(self); box.setWindowTitle("Importer et retoucher en lot"); box.setIcon(QMessageBox.Question)
        box.setText("Choisissez les PDF à importer.\nVous réglerez la retouche une seule fois : elle s'appliquera à tous les fichiers du lot.")
        b_f = box.addButton("📄 Choisir des fichiers...", QMessageBox.AcceptRole); b_d = box.addButton("📁 Choisir un dossier...", QMessageBox.ActionRole); box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec(); clicked = box.clickedButton()
        if clicked is b_f: files, _ = QFileDialog.getOpenFileNames(self, "Importer et retoucher en lot", "", "PDF (*.pdf)")
        elif clicked is b_d:
            d = QFileDialog.getExistingDirectory(self, "Dossier de PDF à retoucher")
            files = sorted(str(p) for p in Path(d).rglob("*.pdf")) if d else []
            if d and not files: QMessageBox.information(self, "Import", "Aucun PDF trouvé dans ce dossier."); return
        else: return
        if not files: return
        st = ScanStudio(self, files[0], import_mode=True, batch=files); res = st.exec()
        if res == ScanStudio.RAW: self.start_scan(files); return
        if res != QDialog.Accepted: return
        out, origs, errs = [], {}, []
        for f, path, err in st.batch_results:
            if path: out.append(path); origs[path] = f
            else: out.append(f); errs.append(f"{Path(f).name} : {err}")
        self.db.log_action("retouche en lot", None, f"{len(out) - len(errs)} fichier(s) retouché(s) sur {len(out)}")
        if errs: QMessageBox.warning(self, "Retouche en lot", f"{len(errs)} fichier(s) n'ont pas pu être retouchés et seront importés tels quels :\n\n" + "\n".join(errs[:8]))
        self.start_scan(out, origs)

    def start_scan(self, files, origs=None):
        if not files: return
        log(f"Import demande : {len(files)} fichier(s)")
        self.progress.setVisible(True); self.progress.setValue(0)
        self.worker = ScanWorker(files, self.db.templates(), self.db.known_issuers(), origs, self.db.known_hashes(), self.db.known_clients())
        self.worker.progress.connect(lambda v, m: (self.progress.setValue(v), self.statusBar().showMessage(m))); self.worker.done.connect(self.scan_done); self.worker.start()

    def ask_same_style(self, a, i=0, total=0):
        dlg = SameStyleDialog(self, self.db, a, i, total)
        if dlg.exec() == QDialog.Accepted: return True
        return None if dlg.later else False

    def offer_zone_fix(self, a, vals, did):
        """Si vous avez corrige une valeur lue par un style connu et qu'elle se trouve ailleurs dans le document, propose de deplacer la zone."""
        tid = a.get("template_id")
        if not tid or core.fitz is None or a.get("status") != "known": return
        try:
            tpl = next((t for t in self.db.templates() if t["id"] == tid), None)
            if not tpl: return
            zf = {z["field"] for z in tpl["zones"]}; doc = None
            for field, key_a, key_v, lab in (("montant", "amount", "amount", "valeur finale"), ("numero", "number", "number", "numéro"), ("emetteur", "issuer", "issuer", "émetteur")):
                if field not in zf: continue
                new, old = str(vals.get(key_v) or "").strip(), str(a.get(key_a) or "").strip()
                if not new or new == old: continue
                if doc is None: doc = fitz.open(a.get("work_path") or a["path"])
                hit = core.find_value_zone(doc, new)
                if not hit: continue
                page, n = hit
                if QMessageBox.question(self, "Zone du style « " + tpl["name"] + " »", f"Vous avez corrigé la {lab} : « {old or '(vide)'} » → « {new} ».\n\nArchiveo l'a retrouvée à un autre endroit du document ({core_page_caption(page)}). Déplacer la zone « {lab} » du style pour que les prochains documents soient lus correctement ?") == QMessageBox.Yes:
                    self.db.update_zone(tid, field, page, n); self.db.log_action("zone", did, f"Zone {lab} du style {tpl['name']} déplacée ({core_page_caption(page)})")
            if doc is not None: doc.close()
        except Exception:
            log_exception("Correction de zone")

    def pending_values(self, a):
        return {"title": a.get("title") or Path(a["original_name"]).stem, "category": a.get("category") or "Divers", "doc_type": a.get("doc_type") or "Document", "issuer": a.get("issuer") or "",
                "number": a.get("number") or "", "amount": a.get("amount") or "", "date": a.get("date") or "", "year": a.get("year") or "", "month": a.get("month") or "",
                "fields": a.get("fields") or {}, "rule_id": a.get("rule_id") or "", "layout": core.DEFAULT_LAYOUT}

    def resume_pending(self):
        rows = self.db.conn.execute("SELECT * FROM documents WHERE status='en attente'").fetchall()
        if not rows: QMessageBox.information(self, "Classement en attente", "Aucun document en attente."); return
        if QMessageBox.question(self, "Classement en attente", f"Reprendre le classement de {len(rows)} document(s) en attente ?\nIls repassent par la reconnaissance de style et la fenêtre de rangement (les étiquettes éventuelles sont perdues ; un instantané de la base est fait avant).") != QMessageBox.Yes: return
        tmpd = DIRS["tmp"] / f"reprise_{datetime.datetime.now():%Y%m%d_%H%M%S}"; tmpd.mkdir(parents=True, exist_ok=True); files, ids = [], []
        for r in rows:
            src = Path(r["original_path"]) if r["original_path"] and Path(r["original_path"]).exists() else Path(r["stored_path"] or "")
            if not src.exists(): continue
            dst = tmpd / safe_name(f"{r['id']}_{r['original_name'] or src.name}", 110)
            shutil.copy2(src, dst); files.append(str(dst)); ids.append(r["id"])
        if not files: QMessageBox.warning(self, "Classement en attente", "Fichiers introuvables."); return
        self.release_previews(); self.db.delete_documents(ids, True); self.db.log_action("reprise", None, f"{len(files)} document(s) en attente repris"); self.refresh(); self.start_scan(files)

    def attach_style(self, a, tid):
        """Le document est rattache a un style connu choisi par l'utilisateur : lecture avec ses zones, puis apprentissage (variante de mise en page)."""
        b = core.analyze_pdf(a["path"], self.db.templates(), force_tpl_id=tid, known_issuers=self.db.known_issuers(), orig_path=a.get("original_path") or None)
        b["confirmed"] = True
        return b

    def resolve_style(self, a, i, total):
        if a["status"] == "similar":
            ans = self.ask_same_style(a, i, total)
            if ans is None: a["defer"] = True; return a
            if ans:
                b = core.analyze_pdf(a["path"], self.db.templates(), force_tpl_id=a["cand_id"], known_issuers=self.db.known_issuers())
                b["confirmed"] = True
                return b
            a["status"] = "unknown"; a["declined"] = a.get("cand_id")
        if a["status"] == "unknown" and str(self.settings.value("redirect_unknown", "true")).lower() == "true" and a.get("candidates") and a["candidates"][0]["score"] >= 0.20:
            pk = PickStyleDialog(self, self.db, a, i, total); pk.exec()
            if pk.choice and pk.choice[0] == "later": a["defer"] = True; return a
            if pk.choice and pk.choice[0] == "tpl":
                return self.attach_style(a, pk.choice[1])
        if a["status"] == "unknown":
            wz = StyleWizard(self, self.db, a, i, total)
            res_wz = wz.exec()
            if getattr(wz, "later", False): a["defer"] = True; return a
            if getattr(wz, "picked", None): return self.attach_style(a, wz.picked)
            if res_wz == QDialog.Accepted and wz.template_id:
                self.new_styles += 1
                return core.analyze_pdf(a["path"], self.db.templates(), force_tpl_id=wz.template_id, known_issuers=self.db.known_issuers())
        return a

    def scan_done(self, results):
        self.progress.setVisible(False); self.statusBar().clearMessage()
        valid = [a for a in results if "error" not in a]; err = len(results) - len(valid); ok = later = review = skipped = dup = known = reinforced = 0
        self.new_styles = 0; rescan = None; dup_notes = []
        for i, a in enumerate(valid, 1):
            if self.db.exists(a["sha256"]): dup += 1; continue
            try: ex = self.db.find_existing(a)
            except Exception: log_exception("Recherche de doublon"); ex = None
            if ex and ex["level"] == "identique":
                dup += 1; dup_notes.append(f"{a['original_name']}  =  « {ex['row']['title']} »  ({ex['reasons'][0]})"); log(f"Doublon ignore : {a['original_name']} = {ex['row']['title']} ({ex['reasons'][0]})"); continue
            if self.new_styles:
                try: a = core.analyze_pdf(a["path"], self.db.templates(), known_issuers=self.db.known_issuers())
                except Exception: log_exception("Re-analyse")
            if a["status"] == "known": known += 1
            a = self.resolve_style(a, i, len(valid))
            if a.get("defer"):
                try: self.db.insert_document(a, self.pending_values(a), "en attente"); later += 1
                except Exception: log_exception("Mise en attente"); skipped += 1
                continue
            try:
                if a.get("ocr") and core.np is not None: a["scan_quality"] = scanner.pdf_scan_quality(a.get("original_path") or a["path"])
            except Exception: log_exception("Qualite du scan")
            while True:
                try:
                    ex2 = self.db.find_existing(a); a["near_dup"] = ex2 if ex2 and ex2["level"] != "identique" else None
                except Exception: log_exception("Recherche de doublon"); a["near_dup"] = None
                dlg = ValidateDialog(self, self.db, a, i, len(valid)); res = dlg.exec()
                if res == ValidateDialog.RESCAN: rescan = dlg.rescan_settings; break
                if res != ValidateDialog.RETOUCH: break
                st = ScanStudio(self, a["path"])
                if st.exec() == QDialog.Accepted and st.result_path:
                    try:
                        a = core.analyze_pdf(st.result_path, self.db.templates(), known_issuers=self.db.known_issuers(), orig_path=a.get("original_path") or a["path"])
                        a = self.resolve_style(a, i, len(valid))
                    except Exception:
                        log_exception("Analyse apres retouche")
            if res == QDialog.Accepted:
                vals = dlg.values(); post = self.db.rules_values(vals, a); self.db.insert_document(a, vals, "classé"); ok += 1
                try:
                    did = getattr(self.db, "last_id", None)
                    if did:
                        if vals.get("rule_id") and vals.get("rule_id") != a.get("rule_id"): self.db.mark_rule_manual(did)
                        self.db.rules_post(did, post); self.db.log_action("import", did, f"Importé : {a['original_name']}")
                        for fk, fv in (vals.get("fields") or {}).items():
                            if fk != "client" and str(fv).strip():
                                fid = self.db.field_add(fk, "texte")
                                if fid: self.db.field_set(did, fid, str(fv).strip())
                        self.db.auto_events(did)
                        if a.get("template_id"): self.db.learn_template_issuer(a["template_id"], vals.get("issuer"))
                        self.db.record_date_feedback(did, a.get("template_id"), vals.get("issuer"), a.get("date_text") or a.get("text", ""), a.get("date", ""), vals.get("date", ""), "import")
                        ftext = a.get("date_text") or a.get("text", "")
                        self.db.record_field_feedback("amount", did, a.get("template_id"), vals.get("issuer"), ftext, a.get("amount", ""), vals.get("amount", ""), "import")
                        self.db.record_field_feedback("client", did, a.get("template_id"), vals.get("issuer"), ftext, (a.get("fields") or {}).get("client", ""), (vals.get("fields") or {}).get("client", ""), "import")
                        self.db.record_field_feedback("number", did, a.get("template_id"), vals.get("issuer"), ftext, a.get("number", ""), vals.get("number", ""), "import")
                        self.db.record_field_feedback("issuer", did, a.get("template_id"), vals.get("issuer"), ftext, a.get("issuer", ""), vals.get("issuer", ""), "import")
                        self.db.detect_reminders(did)
                        zn = {"date": "la date", "montant": "la valeur finale", "client": "le client"}
                        for zf, pz in (getattr(dlg, "picked_zones", {}) or {}).items():
                            if a.get("template_id") and QMessageBox.question(self, "Zone du style", f"Vous avez sélectionné {zn.get(zf, zf)} à la main. Mémoriser cet emplacement comme zone « {zf} » du style « {a.get('template_name') or ''} » pour les prochains documents ?") == QMessageBox.Yes:
                                self.db.set_zone(a["template_id"], zf, pz[0], pz[1], zf.capitalize())
                        self.offer_zone_fix(a, vals, did)
                except Exception: log_exception("Regles d'import")
                if a.get("template_id") and a.get("page_sig") and (a.get("confirmed") or a.get("template_score", 1) < 0.98):
                    try:
                        self.db.reinforce_template(a["template_id"], a.get("page_hash", ""), a["page_sig"]); reinforced += 1
                        if a.get("pages_sig"): self.db.reinforce_pages(a["template_id"], a["pages_sig"])
                    except Exception: log_exception("Renforcement du style")
            elif res == ValidateDialog.RESCAN:
                skipped += 1; break
            elif res == ValidateDialog.LATER:
                if a.get("low_conf"): self.db.insert_document(a, dlg.values(), "à vérifier"); review += 1
                else: self.db.insert_document(a, dlg.values(), "en attente"); later += 1
            else: skipped += 1
        log(f"Import termine : classes={ok} attente={later} a_verifier={review} ignores={skipped} doublons={dup} erreurs={err} styles_connus={known} nouveaux_styles={self.new_styles} styles_renforces={reinforced}")
        QMessageBox.information(self, "Import terminé", f"Classés : {ok}\nEn attente : {later}\nScans à vérifier : {review}\nIgnorés : {skipped}\nDoublons : {dup}\nErreurs : {err}\n\nStyles reconnus automatiquement : {known}\nNouveaux styles appris : {self.new_styles}\nStyles affinés : {reinforced}" + (f"\n\nVoir {LOG_FILE}" if err else "") + (("\n\nDoublons ignorés (déjà archivés) :\n" + "\n".join(dup_notes[:6]) + ("\n..." if len(dup_notes) > 6 else "")) if dup_notes else ""))
        core.READ_CACHE.clear()
        self.refresh()
        if rescan: self.scan_device(preset=rescan)


def startup_unlock():
    """Demande le code de verrouillage avant d'ouvrir la fenetre principale (5 essais)."""
    s = QSettings(str(DIRS["config"] / "archiveo.ini"), QSettings.IniFormat)
    h = s.value("lock_hash")
    if not h: return True
    for _ in range(5):
        pw, ok = QInputDialog.getText(None, "Archiveo verrouillé", "Code :", QLineEdit.Password)
        if not ok: return False
        if core.lock_check(pw, str(s.value("lock_salt")), str(h)): return True
        QMessageBox.warning(None, "Archiveo", "Code incorrect.")
    return False


def main():
    try:
        app = QApplication(sys.argv); app.setApplicationName(APP_NAME); app.setFont(QFont("Segoe UI", 10))
        if not startup_unlock(): sys.exit(0)
        w = MainWindow(); w.show()
        code = app.exec(); log(f"Fermeture normale (code {code})"); sys.exit(code)
    except SystemExit: raise
    except Exception:
        log_exception("Echec au demarrage"); fatal_box(APP_NAME, f"Le logiciel n'a pas pu démarrer.\nConsultez :\n{LOG_FILE}"); sys.exit(1)


if __name__ == "__main__":
    main()
