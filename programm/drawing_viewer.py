#!/usr/bin/env python3
"""ZGmax - Zeichnungen ansehen, vergleichen und pruefen.

Start:  App "ZGmax" oder Doppelklick auf "Start ZGmax" im Hauptordner,
        oder  python drawing_viewer.py [ALT [NEU]]   (eine Datei = nur ansehen)
Anleitung: Menue Hilfe > Anleitung (F1).
"""
import time

import i18n
from i18n import tr
from ui_common import *  # noqa: F401,F403
from ui_theme import *  # noqa: F401,F403
from ui_canvas import Canvas, build_color_pyramids, build_pyramids
import diffedit as de
from ui_dialogs import BatchDialog, RevisionDialog, VectorFilterDialog
from ui_widgets import Job, SafeStream, WheelGuard
from ui_regions import RegionsMixin
from ui_table import TableMixin
from ui_digitize import DigitizeMixin
from ui_annotations import AnnotationsMixin
from ui_project import ProjectMixin
from ui_export import ExportMixin
from ui_layout import LayoutMixin
from ui_panels import PanelsMixin
from ui_review import ReviewMixin
from ui_features import FeaturesMixin
from ui_search import SearchMixin
from ui_edit import AreaMixin, ClipboardMixin, EditMixin, OcrPdfMixin, SheetEditMixin, VectorizeMixin

from version import VERSION  # noqa: E402,F401  (Quelle: CHANGELOG.json)
WINDOWS = []                     # alle offenen Hauptfenster (Datei > Neues Fenster)


def hide_filtered(img, ink_all, ink_kept):
    """Linien, die der Linienfilter weglaesst, auch im Original (Farbe/Graustufen) als Papier zeigen."""
    if img is None or ink_kept is ink_all or img.shape[:2] != ink_all.shape[:2]:
        return img
    gone = (ink_all > 0) & (ink_kept == 0)
    if not gone.any():
        return img
    gone = cv2.dilate(gone.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0   # Kantenglaettung mitnehmen
    out = img.copy()
    out[gone] = 255
    return out


class MainWindow(LayoutMixin, PanelsMixin, ReviewMixin, FeaturesMixin, SearchMixin, EditMixin, ClipboardMixin, AreaMixin, SheetEditMixin, OcrPdfMixin,
                 VectorizeMixin, RegionsMixin, AnnotationsMixin, ProjectMixin, ExportMixin, TableMixin,
                 DigitizeMixin, QMainWindow):
    def __init__(self, path_a=None, path_b=None):
        super().__init__()
        self.setWindowTitle(APP)
        self.resize(1440, 900)
        self.setMinimumSize(900, 600)
        self._restore_window()
        self.setAcceptDrops(True)
        from ui_start import DropOverlay
        self.drop_overlay = DropOverlay(self)            # Ziele beim Hineinziehen, wenn schon etwas offen ist
        self.drop_overlay.chosen.connect(self._drop_chosen)
        self.settings = app_settings()
        self.theme_mode = theme_setting(self.settings)
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):          # Systemwechsel hell/dunkel bei "Automatisch"
            hints.colorSchemeChanged.connect(self._system_theme_changed)
        self.path_a = self.path_b = None
        self.n_pages_a = self.n_pages_b = 1
        self.running = False
        self.pending = False
        self.jobs = []
        self.current_job = None
        self.cache = {}
        self._hinted = set()                        # Dateien, zu denen der Scan-Hinweis schon kam
        self.payload = None
        self.view_only = False
        self.page_summary = {}
        self.crop_b = None                # selbst zugeordneter Bereich in B (x, y, b, h) oder None
        self.manual_tf = None             # manuelles Ausrichten: 2x3-Matrix (ausgerichtetes B -> A) oder None
        # Anmerkungen und Zonen werden global (Koordinaten des ganzen Blatts A) verstanden. self.anns
        # und die Canvas-Zonen sind die lokalen Ansichten relativ zu self.origin (Ursprung des gerade
        # angezeigten Ergebnisses, = Ausschnitt-Ecke). self.zones ist immer global.
        self.zones = []
        self.anns = []
        self.origin = (0, 0)
        self.project_path = None
        self.undo_stack, self.redo_stack, self._cur_state = [], [], None
        self.crop = None                  # (x, y, b, h) in Koordinaten des ganzen Blatts A
        self._crop_seen = None
        self.index_info = None
        self.next_nr = 1
        self._prev_tool = "hand"
        self.restore_regs = None          # aus Projekt: Aenderungsliste nach dem Vergleich wiederherstellen
        self.canvas = Canvas()
        self.canvas.anns = self.anns
        cv = self.canvas
        cv.cursor.connect(self._on_cursor)
        cv.zoneDrawn.connect(self._add_zone)
        cv.cropDrawn.connect(self._crop_drawn)
        cv.regionClicked.connect(self._select_region_nr)
        cv.annCreated.connect(self._ann_created)
        cv.placeRequested.connect(self._place)
        cv.textBoxDrawn.connect(lambda x, y, w: self._place("text", x, y, w))
        cv.annSelected.connect(self._ann_selected)
        cv.annMultiSelected.connect(self._ann_multi_selected)
        cv.annChanged.connect(self._ann_changed)
        cv.annEdit.connect(self._ann_edit)
        cv.annContext.connect(self._ann_context)
        cv.contextRequested.connect(self._canvas_menu)
        cv.escapePressed.connect(lambda: self._set_tool("hand"))
        cv.regionDrawn.connect(self._region_drawn)
        cv.blinkClicked.connect(lambda: self.act_pause.toggle())
        cv.viewChanged.connect(self._on_view_changed)
        cv.zoomBoxDone.connect(self._zoom_box_done)
        cv.filesDropped.connect(self._files_dropped)
        cv.alignPoint.connect(self._align_point)
        cv.selCopy.connect(self._sel_copy)
        cv.zoneEdited.connect(self._zone_edited)
        cv.frameEdited.connect(self._frame_edited)
        cv.zoneSelected.connect(self._zone_selected)
        cv.selMove.connect(self._sel_move)
        cv.straightenLine.connect(self._straighten_line)
        cv.floatDone.connect(self._float_done)
        cv.areaChanged.connect(self._area_changed)
        cv.areaMoveStarted.connect(self._area_move_started)
        cv.areaMoved.connect(self._area_moved)
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.start_compute)
        self.page_timer = QTimer(self)
        self.page_timer.setSingleShot(True)
        self.page_timer.timeout.connect(self.start_compute)
        self.blink = QTimer(self)
        self.blink.setInterval(550)
        self.blink.timeout.connect(self._blink)
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(60_000)
        self.autosave_timer.timeout.connect(self.autosave)
        self.autosave_timer.start()
        self.wheel_guard = WheelGuard(self)
        QApplication.instance().installEventFilter(self.wheel_guard)

        self._icon_buttons = []
        self._build_actions()
        self._build_menubar()
        self._build_toolbar()
        self._build_left()
        self._build_right()
        split = QSplitter()
        split.addWidget(self.left)
        split.addWidget(self._build_center())
        split.addWidget(self.right)
        split.setSizes([320, 900, 380])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        self.split = split
        self.setCentralWidget(split)
        self._build_statusbar()
        self.left.hide()
        self.right.hide()
        self.act_expert.setChecked(self.settings.value("expert", "false") == "true")
        self._set_expert(self.act_expert.isChecked())
        self.canvas.show_overview = self.act_overview.isChecked()
        self.canvas.reg_clouds = self.act_clouds.isChecked()
        self.canvas.invert = self.act_invert.isChecked()
        self.canvas.show_color = self.act_color.isChecked()
        self._update_options()
        self.show_start()

        self._reset_history()
        self._update_title()
        self._update_units()
        if path_a:
            self._set_file("A", path_a, compute=False)
        if path_b:
            self._set_file("B", path_b, compute=False)
        if path_a:
            self.start_compute()
        QTimer.singleShot(400, self, self.check_autosave)
        QTimer.singleShot(600, self, self._announce_update)


    # --- Hilfe
    def _open_doc(self, p):
        if not os.path.isfile(p):
            QMessageBox.information(self, APP, tr("{} wurde nicht gefunden.").format(os.path.basename(p)))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def open_help(self):
        self._open_doc(os.path.join(HERE, i18n.doc("Anleitung_Viewer.html")))

    def set_theme(self, mode):
        self.theme_mode = mode
        self.settings.setValue("theme", mode)
        apply_theme(QApplication.instance(), mode)
        self._theme_applied()

    def _system_theme_changed(self, *_):
        if self.theme_mode == "auto" and (THEME["canvas"] == THEMES["dark"]["canvas"]) != system_is_dark():
            apply_theme(QApplication.instance(), "auto")
            self._theme_applied()

    def _theme_applied(self):
        self._set_color_btn(self.canvas.ann_color)
        self._refresh_icons()
        self.start.refresh_icons()
        self.canvas.update()

    def make_shortcut(self):
        bat = sys.executable if FROZEN else os.path.join(ROOT, "Start ZGmax.bat")
        if not os.path.isfile(bat):
            QMessageBox.information(self, APP, tr("Start ZGmax.bat wurde nicht gefunden."))
            return
        ico = os.path.join(HERE, "icon.ico")
        icon_loc = f"{sys.executable},0" if FROZEN else (f"{ico},0" if os.path.isfile(ico) else tr("shell32.dll,22"))
        script = ("$d=[Environment]::GetFolderPath('Desktop');"
                  "$s=(New-Object -COM WScript.Shell).CreateShortcut(\"$d\\ZGmax.lnk\");"
                  f"$s.TargetPath='{bat}';$s.WorkingDirectory='{ROOT}';$s.WindowStyle=7;"
                  f"$s.IconLocation='{icon_loc}';$s.Save()")
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True)
            self._log(tr("Desktop-Verkn\u00fcpfung \u201eZGmax\u201c wurde erstellt."))
            QMessageBox.information(self, APP, tr("Die Verkn\u00fcpfung \u201eZGmax\u201c liegt jetzt auf dem Desktop."))
        except Exception as e:                      # noqa: BLE001
            QMessageBox.warning(self, APP, tr("Verknüpfung konnte nicht erstellt werden:\n{}").format(e))

    def open_batch(self):
        BatchDialog(self).exec()

    # --- Vektordaten (PDF)
    def _vec_inspect(self, which, path):
        """PDF auf Vektordaten pruefen - im Hintergrund, damit das Fenster bei grossen PDF nicht haengt."""
        self.vinfo[which] = None
        self.vfilter = (None, None)
        self._vec_status()
        if not (path.lower().endswith(".pdf") and dv.available()):
            return

        def work():
            try:
                return dv.inspect_pdf(path, 1)
            except Exception:                                # noqa: BLE001
                return None

        def done(info):
            if (self.path_a if which == "A" else self.path_b) == path:
                self.vinfo[which] = info
                self._vec_status()
                if getattr(self, "_want_vec", None) == (self.path_a, self.path_b) and self.chk_vec.isEnabled():
                    self._want_vec = None                # Projekt war ein Vektorvergleich: jetzt moeglich
                    self.chk_vec.setChecked(True)
                    self.start_compute()
                    return
                self._suggest_vector()
        self.run_background(work, done)

    def _vec_status(self):
        def txt(w):
            i = self.vinfo[w]
            if i is None:
                return tr("{}: keine PDF-Datei").format(w)
            if not i["vector"]:
                return tr("{}: Pixelbild im PDF").format(w)
            return tr("{}: Vektordaten ({} Linien/Flächen, {} Texte)").format(w, i['paths'], i['texts'])
        both = all(self.vinfo[w] and self.vinfo[w]["vector"] for w in "AB")
        self.lbl_vec.setText(txt("A") + "\n" + txt("B") + ("" if both else
                             tr("\nVektorvergleich und Filter brauchen echte Vektordaten in beiden PDF.")))
        self.chk_vec.setEnabled(both)
        self.btn_vfilter.setEnabled(both)
        if not both:
            self.chk_vec.setChecked(False)
        lay, col = self.vfilter
        parts = []
        if lay is not None:
            parts.append(tr("{} Ebenen").format(len(lay)))
        if col is not None:
            parts.append(tr("{} Farben").format(len(col)))
        self.lbl_vfilter.setText(tr("Filter: ") + (", ".join(parts) if parts else "alles"))
        self._update_vec_visibility()

    def _suggest_vector(self):
        """Beide PDF mit echten Vektordaten (aus CAD): exakten Vektorvergleich anbieten (kein Pixelrauschen)."""
        both = all(self.vinfo.get(w) and self.vinfo[w]["vector"] for w in "AB")
        if both and not self.chk_vec.isChecked() and not getattr(self, "_vec_offered", None) == (self.path_a, self.path_b):
            self._vec_offered = (self.path_a, self.path_b)

            def on():
                self.chk_vec.setChecked(True)
                self.start_compute()
            self.banner.show_msg(tr("Beide PDF enthalten echte Vektordaten (aus dem CAD-System). Der Vektorvergleich "
                                 "vergleicht Linie gegen Linie \u2013 exakt und ohne Pixelrauschen."), "info",
                                 timeout=40, action=(tr("Vektorvergleich einschalten"), on))

    def open_vfilter(self):
        layers, colors = {}, {}
        for w in "AB":
            i = self.vinfo[w]
            if i:
                for k, v in i["layers"].items():
                    layers[k] = layers.get(k, 0) + v
                for k, v in i["colors"].items():
                    colors[k] = colors.get(k, 0) + v
        dlg = VectorFilterDialog(self, layers, colors, self.vfilter)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.vfilter = dlg.result_filter()
            self._vec_status()
            self._param_changed()
            if self.path_a and self.path_b:
                self.start_compute()

    def _known_lines(self, retry, vertical=False):
        """Schon gelesener Text beider Zeichnungen (Hintergrund, Textsuche, durchsuchbares PDF) in Koordinaten des
        Ergebnisses: (Zeilen A, Zeilen B) bzw. mit vertical ((A, B), (senkrecht A, senkrecht B)); fehlt eine Seite,
        steht dort None. Liest der Hintergrund gerade, kommt "wait" und retry() laeuft kurz darauf erneut."""
        self._bg_text_poll()
        for side in ("A", "B"):
            self._store_pull(side)                       # dauerhaft gemerkter Text (auch unter anderem Dateinamen)
        keys = [self._text_key(s)[0] for s in ("A", "B")]
        if any(ocrservice.busy(k) or (vertical and ocrservice.busy(ocrservice.vkey(k))) for k in keys):
            self.lbl_status.setText(tr("Warte auf die Texterkennung im Hintergrund …"))
            QTimer.singleShot(400, self, retry)
            return "wait"
        got, vgot = [], []
        for side, k in zip(("A", "B"), keys):
            lines, vl = self.cache.get(k), self.cache.get(ocrservice.vkey(k))
            if vl is not None:                           # schraege Texte dazu, falls schon gelesen (nicht darauf warten)
                vl = list(vl) + list(self.cache.get(ocrservice.skey(k)) or [])
            got.append(None if lines is None else [(*self._to_view(side, ln[:4]), ln[4]) for ln in lines])
            vgot.append(None if vl is None else [(*self._to_view(side, ln[:4]), ln[4], ln[5]) for ln in vl])
        if not vertical:
            return tuple(got) if all(g is not None for g in got) else None
        return tuple(got), tuple(vgot)

    def run_text(self, then=None):
        """Geaenderten Text finden: Text jeder Aenderung (A -> B) lesen und die Masszahlen vergleichen - exakt aus dem
        PDF, wenn beide echten Text haben, sonst per Texterkennung. Schon Gelesenes wird wiederverwendet: Aenderungen
        mit gelesenem Text, und der Text der Textsuche bzw. des durchsuchbaren PDF (waagerechte Zeilen; nur senkrechte
        Masse werden dann noch einzeln erkannt). then(n_masse): danach statt des Listenfilters aufrufen."""
        if not self.payload or self.view_only:
            QMessageBox.information(self, APP, tr("Bitte zuerst vergleichen."))
            return
        pdf = bool(self.path_a.lower().endswith(".pdf") and self.path_b.lower().endswith(".pdf") and dv.available())
        pl, pa, pb = self.payload, self.path_a, self.path_b
        na, nb, dpi = self.sp_pa.value(), self.sp_pb.value(), self.dpi_value()
        wa, wb = (dv.pdf_words(pa, na), dv.pdf_words(pb, nb)) if pdf else ([], [])
        if not (wa or wb) and not self.ensure_ocr(tr("Text zu lesen")):
            return
        known = vknown = (None, None)
        if not (wa or wb):                               # Text der Textsuche / des durchsuchbaren PDF wiederverwenden
            got = self._known_lines(lambda: self.run_text(then), vertical=True)
            if got == "wait":
                return
            known, vknown = got

        def work(log):
            self._ensure_regs(log)
            if wa or wb:
                log(tr("Text aus dem PDF (exakt) …"))
                dv.fill_text(pl["regs"], wa, wb, dpi, log)
                how = tr("PDF-Text")
            else:
                rep.text_diff(pl["res"], pl["regs"], log, lines=known, only_new=True, vlines=vknown)
                how = tr("Texterkennung")
            return how, rep.dim_changes(pl["regs"], log)

        def done(res):
            how, n_dims = res
            n = sum(1 for r in pl["regs"] if rep.text_changed(r))
            self._fill_table()
            self._commit()
            self._busy(False, tr("Text gelesen ({}): {} Änderungen mit geändertem Text, davon {} mit geändertem "
                                 "Maß").format(how, n, n_dims))
            if then is not None:
                then(n_dims)
            elif n:
                self.cb_filter.setCurrentIndex(self.cb_filter.findData("text"))
        self._run_job(work, tr("Lese Text \u2026"), done)

    # --- Datei-Handling
    def open_file(self, which):
        d = self.settings.value("dir", "")
        path, _ = QFileDialog.getOpenFileName(self, tr("Zeichnung {} öffnen").format(which), d, FILE_FILTER)
        if path:
            self._set_file(which, path)

    def _unlock_pdf(self, path):
        """Passwortgeschuetzte PDF: nach dem Passwort fragen (gilt bis zum Beenden). False = abgebrochen."""
        import pdfopen
        if not pdfopen.needs_password(path):
            return True
        msg = tr("„{}“ ist mit einem Passwort geschützt.\nPasswort:").format(os.path.basename(path))
        while True:
            pw, ok = QInputDialog.getText(self, APP, msg, QLineEdit.EchoMode.Password)
            if not ok:
                return False
            if pdfopen.try_password(path, pw):
                return True
            msg = tr("Das Passwort stimmt nicht. Bitte noch einmal:")

    def _set_file(self, which, path, compute=True):
        self.settings.setValue("dir", os.path.dirname(path))
        lbl = self.lbl_a if which == "A" else self.lbl_b
        if not os.path.isfile(path):
            self.banner.show_msg(tr("Datei nicht gefunden: {}").format(path), "error")
            return
        ext = os.path.splitext(path)[1].lower()
        if ext == ".dwg":
            self.banner.show_msg(tr("DWG-Dateien kann das Programm nicht direkt lesen. Bitte im CAD-Programm als DXF "
                                 "oder PDF speichern."), "warn")
            return
        if ext == ".pdf" and not self._unlock_pdf(path):
            return
        if which == "B" and not self.path_a and compute:
            # Nur die neue Zeichnung, und sie soll gleich gezeigt werden: Eine einzelne Zeichnung liegt im Programm
            # immer in Rolle A (Seiten, Suche, Markierungen rechnen damit). Gemerkt wird, dass sie die NEUE ist -
            # kommt spaeter die alte dazu, rueckt sie nach B (siehe unten).
            which, lbl = "A", self.lbl_a
            self._single_is_b = True
        elif which == "A" and getattr(self, "_single_is_b", False) and self.path_a and not self.path_b:
            self._single_to_b()                          # die bisher allein gezeigte neue Zeichnung wird B
        elif which == "B":
            self._single_is_b = False
        if which == "A":
            self.path_a = path
        else:
            self.path_b = path
        lbl.setText(os.path.basename(path))
        lbl.setToolTip(path)
        self.start.set_files(*self._start_files())
        self.crop_b = None
        self.manual_tf = None
        if hasattr(self, "act_align_reset"):
            self.act_align_reset.setEnabled(False)
        self._trim_cache()
        self._vec_inspect(which, path)
        if which == "A":
            self.page_scales = {}                        # Massstaebe je Seite gehoeren zu dieser Datei
            self._detect_dpi(path)
            self._crop_reset(silent=True)
            self.canvas.reset_rotation()
        self._setup_pages(which, path)
        self.page_regs, self._regs_stale = {}, True       # Pruefstand je Seite gilt nur fuer dieses Zeichnungspaar
        self._big_sheet_hint(which, path)
        if compute:
            self.start_compute()

    def _start_files(self):
        """Was die Felder der Startseite zeigen: (alt, neu). Eine allein gezeigte NEUE Zeichnung steht rechts."""
        if getattr(self, "_single_is_b", False) and not self.path_b:
            return None, self.path_a
        return self.path_a, self.path_b

    def _single_to_b(self):
        """Die allein gezeigte Zeichnung (im Programm Rolle A) ist die neue: nach B ruecken, A wird frei."""
        old, page = self.path_a, self.sp_pa.value()
        self._single_is_b = False
        self.path_b = old
        self.lbl_b.setText(os.path.basename(old))
        self.lbl_b.setToolTip(old)
        self._vec_inspect("B", old)
        self._setup_pages("B", old)
        self.sp_pb.blockSignals(True)
        self.sp_pb.setValue(min(page, self.sp_pb.maximum()))
        self.sp_pb.blockSignals(False)

    def open_other(self):
        """Beim Ansehen: die zweite Zeichnung dazu oeffnen und vergleichen - die alte, wenn die gezeigte die neue
        ist, sonst die neue."""
        self.open_file("A" if getattr(self, "_single_is_b", False) else "B")

    def start_choose(self, which, path):
        """Startseite: Datei in ein Feld gelegt. Verglichen wird erst, wenn beide Felder belegt sind - eine einzelne
        oeffnet „Nur ansehen“. Ist schon etwas offen (Startseite nur davor geblendet), gilt es sofort."""
        if not self._start_waiting():
            return self._set_file(which, path)
        if getattr(self, "_single_is_b", False) and not self.path_b and which == "B":
            self._start_clear()                          # die allein gefuehrte neue Zeichnung wird ersetzt
        if getattr(self, "_single_is_b", False) and not self.path_b:
            other = self.path_a                          # sie rueckt in _set_file nach B
        else:
            other = self.path_b if which == "A" else self.path_a
        self._set_file(which, path, compute=bool(other))
        if not other:
            self.show_start()

    def _start_clear(self):
        """Wartende Dateien der Startseite vergessen (noch nichts geladen)."""
        self._single_is_b = False
        self.path_a = self.path_b = None
        for lbl in (self.lbl_a, self.lbl_b):
            lbl.setText(tr("(nicht gewählt)"))
            lbl.setToolTip("")

    def start_browse(self, which):
        d = self.settings.value("dir", "")
        path, _ = QFileDialog.getOpenFileName(self, tr("Zeichnung {} öffnen").format(which), d, FILE_FILTER)
        if path:
            self.start_choose(which, path)

    def start_view_only(self):
        """Startseite „Nur ansehen“: die eine gewaehlte Zeichnung allein zeigen."""
        if self.path_b and not self.path_a:              # nur die neue liegt im Feld: als Einzelzeichnung fuehren
            p = self.path_b
            self._start_clear()
            self._set_file("B", p)                       # merkt sich, dass sie die neue ist
        else:
            self.start_compute()

    def _restore_window(self):
        """Erstes Fenster eines Programmlaufs: Lage und Groesse vom letzten Mal (nur im echten Programmlauf, den
        main() kennzeichnet - Tests und Hilfsskripte bleiben bei der festen Groesse). Weitere Fenster setzt
        new_window versetzt daneben."""
        import quickstart as qs
        app = QApplication.instance()
        if app is None or not app.property("zgmax_remember_window") or WINDOWS:
            return
        g = qs.saved_window(self.settings if hasattr(self, "settings") else None)
        if g:
            self.setGeometry(*g[:4])
            if g[4]:
                self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def _trim_cache(self):
        """Bilder frueher geoeffneter Dateien freigeben (je Datei Grau- und Farbfassung, bei A0 mehrere 100 MB):
        nach dem Wechsel von A oder B nur behalten, was noch offen ist. Gelesener Text bleibt (klein)."""
        keep = {p for p in (self.path_a, self.path_b) if p}
        for k in [k for k in self.cache if isinstance(k, str) and k[:3] in ("sh_", "sk_", "gk_") and k[3:] not in keep]:
            del self.cache[k]
        for k in [k for k in self.cache if isinstance(k, str) and k[:2] in ("g_", "c_") and k[2:] not in keep]:
            del self.cache[k]

    def _big_sheet_hint(self, which, path):
        """Sehr grosses Blatt (z. B. A0 mit 400-600 dpi): Hinweis, bei PDF/SVG/DXF mit Knopf fuer geringere Aufloesung."""
        page = (self.sp_pa if which == "A" else self.sp_pb).value()
        dpi = self.dpi_value()
        wh = dp.sheet_pixels(path, page, dpi)
        if not wh or wh[0] * wh[1] <= dp.BIG_SHEET_PX:
            return
        mp = wh[0] * wh[1] / 1e6
        self._hint_keep = True                           # der gleich folgende Start blendet den Hinweis nicht aus
        if dp.is_vector(path):
            d = dp.lighter_dpi(path, page, dpi)
            if d:
                self.banner.show_msg(tr("Großes Blatt: {} × {} px ({:.0f} Mio. Pixel bei {} dpi) – das braucht viel "
                                        "Speicher und Zeit. Mit {} dpi geht es deutlich schneller.").format(
                                     wh[0], wh[1], mp, dpi, d), "warn",
                                     action=(tr("Mit {} dpi").format(d), lambda d=d: self._use_dpi(d)), timeout=30)
                return
        self.banner.show_msg(tr("Großes Bild: {} × {} px ({:.0f} Mio. Pixel) – Vergleichen und Anzeigen brauchen "
                                "viel Speicher und Zeit. Beim Ansehen lässt es sich unter Bearbeiten → Zeichnung "
                                "bearbeiten → Bildgröße verkleinern.").format(wh[0], wh[1], mp), "warn", timeout=30)

    def _use_dpi(self, d):
        """Knopf im Hinweis: geringere Aufloesung uebernehmen und gleich neu laden (auch beim Ansehen)."""
        self.sp_dpi.setValue(int(d))
        self.start_compute()

    def _detect_dpi(self, path):
        if dp.is_vector(path):
            self.lbl_dpi.setText(tr("PDF/SVG: Die Aufl\u00f6sung bestimmt die Rendergenauigkeit (Standard 200)."))
            return
        d = dp.file_dpi(path)
        self.sp_dpi.blockSignals(True)
        if d:
            self.sp_dpi.setValue(int(d))
            self.lbl_dpi.setText(tr("Aus der Datei gelesen: {} dpi.").format(d))
        else:
            self.lbl_dpi.setText(tr("Die Datei enth\u00e4lt keine Aufl\u00f6sung. Es gilt der eingestellte Wert; "
                                 "bei Bedarf mit Kalibrieren pr\u00fcfen."))
            self.sec_file.set_open(True)
        self.sp_dpi.blockSignals(False)
        self._update_units()

    def _setup_pages(self, which, path):
        n = dp.page_count(path)
        spin = self.sp_pa if which == "A" else self.sp_pb
        spin.blockSignals(True)
        spin.setRange(1, n)
        spin.setValue(1)
        spin.blockSignals(False)
        if which == "A":
            self.n_pages_a = n
        else:
            self.n_pages_b = n
        multi = self.n_pages_a > 1 or self.n_pages_b > 1
        self.sec_pages.setVisible(multi)
        if multi:
            self.sec_pages.set_open(True)
        if which == "A":
            self._fill_pages(path, n)

    def _fill_pages(self, path, n):
        self.page_summary = {}
        self.list_pages.blockSignals(True)
        self.list_pages.clear()
        for i in range(min(n, 200)):
            self.list_pages.addItem(QListWidgetItem(tr("Seite {}").format(i + 1)))
        if self.list_pages.count():
            self.list_pages.setCurrentRow(0)
        self.list_pages.blockSignals(False)
        if not (dp.is_vector(path) and n > 1):
            return

        def work():                                          # Vorschaubilder im Hintergrund (QImage ist threadsicher)
            out = []
            try:
                import pymupdf
                from pdfopen import open_doc
                with open_doc(path) as pm:
                    for i in range(min(n, 60)):
                        pg = pm.load_page(i)
                        z = 120.0 / max(pg.rect.width, pg.rect.height)
                        pix = pg.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
                        out.append(QImage(pix.samples, pix.width, pix.height, pix.stride,
                                          QImage.Format.Format_RGB888).copy())
            except Exception:                                # noqa: BLE001
                pass
            return out

        def done(imgs):
            if self.path_a != path:
                return
            for i, img in enumerate(imgs):
                it = self.list_pages.item(i)
                if it is not None:
                    it.setIcon(QIcon(QPixmap.fromImage(img)))
        self.run_background(work, done)

    def _page_row(self, row):
        if row >= 0:
            self.sp_pa.setValue(row + 1)

    def _page_spin(self):
        """Fuehrendes Seitenfeld: A, beim Ansehen von B allein B."""
        return self.sp_pa if self.path_a else self.sp_pb

    def page_step(self, d):
        """Vorige/naechste Seite (Bild auf/ab, Pfeile oben)."""
        sp = self._page_spin()
        v = min(max(1, sp.value() + d), sp.maximum())
        if v != sp.value():
            sp.setValue(v)
        else:
            self.statusBar().showMessage(tr("Erste Seite") if d < 0 else tr("Letzte Seite"), 2000)

    def _sync_page_box(self):
        sp = self._page_spin()
        self.sp_page_tb.blockSignals(True)
        self.sp_page_tb.setRange(1, sp.maximum())
        self.sp_page_tb.setValue(sp.value())
        self.sp_page_tb.blockSignals(False)
        self.lbl_page_tb.setText(f"/ {sp.maximum()}")
        self.act_page_prev.setEnabled(sp.value() > 1)
        self.act_page_next.setEnabled(sp.value() < sp.maximum())

    def _remember_page_scale(self, val):
        """Massstab/Kalibrierung gilt je Seite (mehrseitige Dateien haben oft verschiedene Massstaebe)."""
        if self.path_a and not getattr(self, "_page_scale_loading", False):
            self.__dict__.setdefault("page_scales", {})[str(self.sp_pa.value())] = float(val)

    def _apply_page_scale(self):
        # Schluessel = Seitennummer (nicht der Dateipfad: sonst gehen die Massstaebe verloren, sobald das Projekt
        # auf einem anderen Rechner oder mit der eingebetteten Zeichnung geoeffnet wird)
        val = getattr(self, "page_scales", {}).get(str(self.sp_pa.value()))
        if val is not None and abs(val - self.scale_n()) > 1e-9:
            self._page_scale_loading = True
            self.sp_scale.setValue(val)
            self._page_scale_loading = False

    def _page_changed(self, which, v):
        if hasattr(self, "sp_page_tb"):
            self._sync_page_box()
        if which == "A":
            self._apply_page_scale()
        if self.chk_couple.isChecked():
            other = self.sp_pb if which == "A" else self.sp_pa
            if other.maximum() >= v and other.value() != v:
                other.blockSignals(True)
                other.setValue(v)
                other.blockSignals(False)
        if which == "A" and 0 <= v - 1 < self.list_pages.count() and self.list_pages.currentRow() != v - 1:
            self.list_pages.blockSignals(True)
            self.list_pages.setCurrentRow(v - 1)
            self.list_pages.blockSignals(False)
        if self.path_a or self.path_b:                 # auch beim Ansehen einer einzelnen mehrseitigen Datei
            self.page_timer.start(450)

    # --- Markierungen je Seite
    def _page_key(self):
        single = not (self.path_a and self.path_b)
        return f"{self.sp_pa.value()}" if single else f"{self.sp_pa.value()}:{self.sp_pb.value()}"

    def _swap_page_anns(self):
        """Seite gewechselt: Markierungen der bisherigen Seite beiseitelegen, die der neuen holen (Blattkoordinaten)."""
        key = self._page_key()
        old = getattr(self, "_anns_key", None)
        same_page = old is not None and old.split(":")[0] == key.split(":")[0] and (":" in old) != (":" in key)
        if old is None or old == key or same_page:     # gleiche Seite (Ansehen <-> Vergleich): Markierungen behalten
            self._anns_key = key
            return
        self.canvas.reset_interaction()
        pages = self.__dict__.setdefault("page_anns", {})
        ox, oy = self.origin
        cur = copy.deepcopy(self.anns)
        for a in cur:
            shift_ann(a, ox, oy)                           # global ablegen
        if cur:
            pages[old] = cur
        else:
            pages.pop(old, None)
        new = copy.deepcopy(pages.pop(key, []))
        for a in new:
            shift_ann(a, -ox, -oy)
        self.anns[:] = new
        self._anns_key = key
        # Aenderungsliste mit Pruefstand gehoert ebenfalls zur Seite (nur im Vergleich): beiseitelegen und beim
        # naechsten Ergebnis fuer diese Seite wieder einsetzen
        pregs = self.__dict__.setdefault("page_regs", {})
        pl = self.payload
        if ":" in old and pl and pl.get("regs_done") and not self.view_only and not getattr(self, "_regs_stale", False):
            pregs[old] = copy.deepcopy(pl["regs"])
        if ":" in key and key in pregs:
            self.restore_regs = pregs.pop(key)
        self.undo_stack, self.redo_stack = [], []          # Rueckgaengig gilt je Seite; Ungespeichertes bleibt markiert
        self._cur_state = self._state()
        self._update_history_buttons()
        self._ann_refresh(None)

    def _update_page_labels(self):
        """Seitenliste: Anzahl Markierungen je Seite (und Aenderungen, wenn alle Seiten verglichen wurden)."""
        if not hasattr(self, "list_pages") or self.list_pages.count() == 0:
            return
        pages = getattr(self, "page_anns", {})
        single = not (self.path_a and self.path_b)
        for i in range(self.list_pages.count()):
            n = i + 1
            key = f"{n}" if single else f"{n}:{n}"
            cnt = len(self.anns) if key == getattr(self, "_anns_key", None) else len(pages.get(key, []))
            base = tr("Seite {}").format(n)
            chg = getattr(self, "page_summary", {}).get(n)
            regs = None
            if not single:                                 # Pruefstand: aktuelle Seite live, andere aus dem Speicher
                pl = self.payload
                regs = (pl["regs"] if pl and pl.get("regs_done") else None) if key == getattr(self, "_anns_key", None) \
                    else getattr(self, "page_regs", {}).get(key)
            if regs is not None:
                real = [r for r in regs if r["typ"] != "verschoben"]
                still = sum(1 for r in real if rep.reg_status(r) == "offen")
                base += tr("  –  ") + (tr("{} Änderungen, {} offen").format(len(real), still) if real
                                        else tr("keine Änderung"))
            elif chg is not None:
                base += tr("  –  ") + (tr("{} Änderungen").format(chg) if chg else tr("keine Änderung"))
            if cnt:
                base += tr("  ·  {} Markierungen").format(cnt)
            it = self.list_pages.item(i)
            if it.text() != base:
                it.setText(base)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            self._drag_overlay(e)
            e.acceptProposedAction()

    def dropEvent(self, e):
        self._files_dropped([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def _drag_overlay(self, e):
        """Datei wird hineingezogen, waehrend schon etwas offen ist: Ziele zeigen statt gleich ein neues Fenster."""
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if not files:
            return False
        if self._start_waiting():
            # Startseite, noch nichts offen: eine einzelne Zeichnung fragt, wohin (alt, neu oder nur ansehen). Zwei
            # Dateien oder ein Projekt sind eindeutig und oeffnen ohne Rueckfrage.
            if len(files) != 1 or files[0].lower().endswith(PROJECT_EXT):
                return False
            self.drop_overlay.open(files, self._start_targets(), default="view",
                                   hint=tr("Auf ein Feld ziehen – außerhalb der Felder ablegen zeigt die Zeichnung "
                                           "allein."))
            return True
        if self.payload is None or not (self.path_a or self.path_b):
            return False
        self.drop_overlay.open(files, self._drop_targets(files))
        return True

    def _start_waiting(self):
        """Die Startseite ist zu sehen und es ist noch nichts geladen (hoechstens liegt eine Datei in einem Feld)."""
        return self.payload is None and not self.running and self.stack.currentWidget() is self.start

    def _start_targets(self):
        a, b = self._start_files()
        name = os.path.basename
        view = ("view", tr("Nur ansehen"), tr("Ohne Vergleich zeigen – zoomen, messen, markieren."))
        if a and not b:
            return [view, ("A", tr("Alt (A) ersetzen"), tr("Statt {}").format(name(a))),
                    ("B", tr("Als Neu (B) vergleichen"), tr("{} = Alt, neue Datei = Neu").format(name(a)))]
        if b and not a:
            return [view, ("A", tr("Als Alt (A) vergleichen"), tr("Neue Datei = Alt, {} = Neu").format(name(b))),
                    ("B", tr("Neu (B) ersetzen"), tr("Statt {}").format(name(b)))]
        wait = tr("Wartet dann auf die zweite Zeichnung.")
        return [view, ("A", tr("Alte Zeichnung (A)"), wait), ("B", tr("Neue Zeichnung (B)"), wait)]

    def _drop_targets(self, files):
        new_win = ("window", tr("In neuem Fenster öffnen"), tr("Zusätzlich öffnen; dieses Fenster bleibt, wie es ist."))
        instead = ("replace", tr("Stattdessen öffnen"), tr("Schließt, was hier offen ist (fragt bei ungespeicherten "
                                                            "Änderungen), und öffnet die neue Datei."))
        if len(files) >= 2 or files[0].lower().endswith(PROJECT_EXT):
            return [new_win, instead]
        name = os.path.basename
        if self.view_only:
            cur = name(self.path_a or self.path_b)
            return [new_win, instead,
                    ("A", tr("Als Alt (A) vergleichen"), tr("Neue Datei = Alt, {} = Neu").format(cur)),
                    ("B", tr("Als Neu (B) vergleichen"), tr("{} = Alt, neue Datei = Neu").format(cur))]
        return [new_win, instead,
                ("A", tr("Alt (A) ersetzen"), tr("Mit {} (Neu) vergleichen").format(name(self.path_b))),
                ("B", tr("Neu (B) ersetzen"), tr("Mit {} (Alt) vergleichen").format(name(self.path_a)))]

    def _drop_chosen(self, key, files):
        if not files:
            return
        if self._start_waiting():                        # Ziele der Startseite
            if key in ("A", "B"):
                self.start_choose(key, files[0])
            else:
                self._start_clear()
                self._set_file("A", files[0])
            return
        if key == "window":
            self._doc_window()._files_dropped(files)
        elif key == "replace":
            self.close_document()                        # fragt nach Speichern; Abbrechen = bleibt offen
            if self.payload is None and not (self.path_a or self.path_b):
                self._files_dropped(files)
        elif self.view_only:                             # Einzelansicht -> Vergleich mit der neuen Datei
            self._single_is_b = False                    # Rollen werden hier ausdruecklich gesetzt
            cur = self.path_a or self.path_b
            a, b = (files[0], cur) if key == "A" else (cur, files[0])
            self._set_file("A", a, compute=False)
            self._set_file("B", b)
        else:
            self._set_file(key, files[0])

    def _files_dropped(self, files):
        if self._start_waiting():
            if len(files) == 1 and not files[0].lower().endswith(PROJECT_EXT) and (self.path_a or self.path_b):
                self.start_choose("B" if self._start_files()[0] else "A", files[0])   # ins freie Feld
                return
            if len(files) >= 2:
                self._start_clear()                      # zwei auf einmal ersetzen, was in den Feldern wartet
        elif self.payload is not None or self.path_a or self.path_b:   # schon etwas offen: neues Fenster
            self._doc_window()._files_dropped(files)
            return
        proj = [f for f in files if f.lower().endswith(PROJECT_EXT)]
        if proj:
            self.project_open(proj[0])
            return
        if len(files) >= 2:
            self._set_file("A", files[0], compute=False)
            self._set_file("B", files[1])
        elif files:
            self._set_file("B" if self.path_a else "A", files[0])

    # --- Parameter, Einheiten
    def dpi_value(self):
        return self.sp_dpi.value()

    def scale_n(self):
        return float(self.sp_scale.value())

    def _update_units(self, *_):
        self.canvas.mm_px = 25.4 / max(1, self.dpi_value()) * self.scale_n()
        rep.MEASURE_FMT["mm"] = self.canvas.mm_px     # fuer die Lage der Messwerte (Platz auf kurzen Massen)
        if hasattr(self, "lbl_sums"):
            self._update_sums()
        if hasattr(self, "lbl_meas_scale"):
            n = self.scale_n()
            txt = f"1 : {n:g}" if n >= 1 else f"{1 / n:g} : 1"
            self.lbl_meas_scale.setText(tr("Maßstab {}").format(txt))
            self.lbl_meas_scale.setToolTip(tr("Auflösung {} dpi. Klick = Maßstab eingeben").format(self.dpi_value()))
        if hasattr(self, "list_anns"):
            for i, a in enumerate(self.anns):
                it = self.list_anns.item(i)
                if it:
                    it.setText(self._ann_label(a))
        self.canvas.update()
        if self.payload:
            self._fill_table()

    def _dpi_changed(self):
        self._update_units()
        if not any(dp.is_vector(p) for p in (self.path_a, self.path_b) if p):
            return
        if self.path_a and self.path_b:
            self._param_changed()
        else:
            # Einzelne PDF/SVG/DXF: das Bild ist noch in der alten Aufloesung gerechnet, die Masse rechnen aber schon
            # mit der neuen - gleich neu laden, sonst stimmen Messwerte und Massstab nicht
            self.debounce.start(500)

    def _calibrate(self, d=None):
        """Massstab so setzen, dass eine gemessene Strecke ihre wahre Laenge hat. Ohne Messung: erst messen
        lassen (zwei Punkte), danach erscheint die Abfrage von selbst."""
        d = d or self.canvas.measure_px()
        if not d:
            self._calib_pending = True
            self.cb_mkind.setCurrentIndex(0)                 # Laenge
            self._set_tool("measure")
            self.banner.show_msg(tr("Kalibrieren: Eine Strecke mit bekannter L\u00e4nge messen (zwei Punkte anklicken, "
                                 "z. B. an einem Ma\u00df der Zeichnung). Danach die wahre L\u00e4nge eingeben."),
                                 "info", timeout=25)
            return
        self._calib_pending = False
        self.banner.hide()
        paper = d * 25.4 / max(1, self.dpi_value())
        val, ok = QInputDialog.getDouble(
            self, tr("Kalibrieren"), tr("Wahre Länge der gemessenen Strecke (mm):\n(gemessen auf dem Blatt: {:.2f} mm)").format(paper), paper * self.scale_n(), 0.001, 1e7, 2)
        if ok and val > 0:
            self.sp_scale.setValue(val / paper)
            self._log(tr("Maßstab kalibriert: 1 : {:.3f}").format(val / paper))

    def params(self):
        return dp.Params(
            thr=int(self.s_thr.value()), align=self.cb_align.currentText() if self.chk_align.isChecked() else "off",
            cell=max(32, int(self.s_cell.value())),
            max_shift=int(self.s_maxs.value()) if self.chk_align.isChecked() else 0, tol=int(self.s_tol.value()), hatch=int(self.s_hatch.value()),
            move=int(self.s_move.value()), obj_shift=int(self.s_obj.value()), obj_rotate=float(self.s_rot.value()),
            min_area=int(self.s_area.value()), ignore=self._local_zones(self._compute_origin()),
            ignore_border=int(self.s_border.value()), edge_noise=self.chk_edges.isChecked(),
            flatten=self.chk_flatten.isChecked(), glyphs=self.chk_glyphs.isChecked(),
            lines=self.cb_lines.currentData(), line_min=self.sp_wmin.value(), line_max=self.sp_wmax.value())

    def _param_changed(self):
        if not (self.path_a and self.path_b):
            return
        if self.chk_live.isChecked():
            self.debounce.start(700)
        self._params_dirty = True
        self.btn_run.setText(tr("Vergleichen \u25cf"))
        self.act_compare.setText(tr("Vergleichen \u25cf"))
        self._update_mode_chip()

    def lines_active(self):
        """True, wenn der Linienfilter etwas ausblendet."""
        key = self.cb_lines.currentData()
        return key in ("contours", "thin") or (key == "custom" and (self.sp_wmin.value() or self.sp_wmax.value()))

    def _lines_changed(self, *_):
        """Linienfilter geaendert: beim Ansehen sofort neu zeichnen, im Vergleich wie jede andere Einstellung."""
        self.row_lines.setVisible(self.cb_lines.currentData() == "custom")
        self._update_mode_chip()
        if self.path_a and self.path_b and not self.view_only:
            self._param_changed()
        elif self.path_a or self.path_b:
            self.debounce.start(500)

    def _reset_params(self):
        for w in (self.s_thr, self.s_tol, self.s_hatch, self.s_move, self.s_obj, self.s_rot, self.s_area,
                  self.s_cell, self.s_maxs):
            w.reset()
        self.cb_align.setCurrentText("affine")
        self.chk_edges.setChecked(True)
        self.chk_glyphs.setChecked(True)
        self.chk_flatten.setChecked(False)
        self.chk_align.setChecked(True)

    # --- Zonen und Ausschnitt
    def _add_zone(self, x, y, w, h):
        ox, oy = self.origin                      # vom Bild kommen lokale Koordinaten -> global speichern
        self.zones.append((x + ox, y + oy, w, h))
        self._refresh_zones()
        self._set_tool("hand")
        self._param_changed()
        self._commit()

    def _remove_zone(self):
        i = self.list_zones.currentRow()
        if 0 <= i < len(self.zones):
            del self.zones[i]
            self._refresh_zones()
            self._param_changed()
            self._commit()

    def _zone_edited(self, i, x, y, w, h):
        """Zone im Bild verschoben oder in der Groesse geaendert (lokale Koordinaten -> global)."""
        if 0 <= i < len(self.zones):
            ox, oy = self.origin
            self.zones[i] = (x + ox, y + oy, w, h)
            self._refresh_zones()
            self.canvas.zone_sel = i
            self._param_changed()
            self._commit()

    def _zone_selected(self, i):
        self.list_zones.blockSignals(True)
        self.list_zones.setCurrentRow(i)
        self.list_zones.blockSignals(False)
        if i >= 0:
            self.statusBar().showMessage(tr("Zone gewählt: ziehen = verschieben, Ecken = Größe, Entf = löschen"), 5000)

    def _zone_delete(self, idx=None):
        i = self.canvas.zone_sel if idx is None else idx
        if i is None or not (0 <= i < len(self.zones)):
            return
        del self.zones[i]
        self.canvas.zone_sel = None
        self._refresh_zones()
        self._param_changed()
        self._commit()

    def _clear_zones(self):
        if self.zones:
            self.zones.clear()
            self._refresh_zones()
            self._param_changed()
            self._commit()

    def _local_zones(self, origin=None):
        ox, oy = origin if origin is not None else self.origin
        return [(x - ox, y - oy, w, h) for x, y, w, h in self.zones]

    def _refresh_zones(self):
        self.list_zones.clear()
        for z in self.zones:
            self.list_zones.addItem(tr("x=%d y=%d  %d\u00d7%d px") % z)
        self.canvas.zones = self._local_zones()
        self.canvas.update()

    def _compute_origin(self):
        """Ursprung des Ergebnisses: Ecke des Ausschnitts (Vektorvergleich nutzt immer das ganze Blatt)."""
        vec = self.chk_vec.isChecked() and self.chk_vec.isEnabled()
        return (self.crop[0], self.crop[1]) if (self.crop and not vec) else (0, 0)

    def _set_origin(self, new):
        """Rechnet Anmerkungen auf einen neuen Ursprung um, damit sie am Blatt haften bleiben."""
        dx, dy = self.origin[0] - new[0], self.origin[1] - new[1]
        self.origin = tuple(new)
        if dx or dy:
            for a in self.anns:
                shift_ann(a, dx, dy)
            self._ann_refresh(None)
        self._refresh_zones()

    def _crop_drawn(self, x, y, w, h):
        if w < 200 or h < 200:
            self.banner.show_msg(tr("Ausschnitt zu klein (mindestens 200 × 200 Pixel)."), "warn", timeout=8)
            return
        ox, oy = self.origin
        self.crop = (ox + x, oy + y, w, h)
        self.manual_tf = None                     # Punkte bezogen sich auf den alten Ausschnitt
        self.btn_crop_off.setEnabled(True)
        self.lbl_crop.setText(tr("Aktuell: Ausschnitt {} × {} px").format(w, h))
        self._set_tool("hand")
        self.start_compute()

    def _crop_reset(self, silent=False):
        if self.crop is None:
            return
        self.crop = None
        self.crop_b = None
        self.manual_tf = None                     # Punkte bezogen sich auf den Ausschnitt
        self.btn_crop_off.setEnabled(False)
        self.lbl_crop.setText(tr("Aktuell: ganzes Blatt"))
        if not silent:
            self.start_compute()

    # --- Jobs
    def _run_job(self, fn, text, done, on_abort=None, pause_ocr=False):
        """Startet eine Hintergrundberechnung (nur eine gleichzeitig) mit Fortschritt und Abbrechen.
        pause_ocr: die Texterkennung im Hintergrund solange anhalten (Laden und Vergleichen haben alle Kerne)."""
        if self.running:
            self._log(tr("Bitte warten, es l\u00e4uft noch eine Berechnung."))
            return False
        self.running = True
        self._busy(True, text)
        job = Job(fn, self)
        self.jobs.append(job)
        self.current_job = job
        job.log.connect(self._log)
        job.progress.connect(self._on_progress)
        job.preview.connect(lambda pv: self.canvas.set_preview(*pv))

        crashes = rep.OCR_CRASHED[0]

        def ok(r):
            self.running = False
            self._busy(False, tr("Fertig"))
            done(r)
            n = rep.OCR_CRASHED[0] - crashes
            if n > 0:                                # Erkennung im eigenen Prozess abgestuerzt: Programm lief weiter
                self.banner.show_msg(tr("Die Texterkennung ist an {} Stelle(n) abgestürzt; dort wurde nichts gelesen. "
                                        "Das Programm läuft normal weiter.").format(n), "warn", timeout=20)

        def bad(m):
            self.running = False
            self._failed(m, job.details)

        def aborted():
            self.running = False
            self.pending = False
            self._busy(False, tr("Abgebrochen"))
            self.canvas.set_preview(None, None)
            self.banner.show_msg(tr("Berechnung abgebrochen."), "info", timeout=6)
            if on_abort:
                on_abort()
        job.done.connect(ok)
        job.failed.connect(bad)
        job.aborted.connect(aborted)
        job.finished.connect(lambda j=job: self.jobs.remove(j) if j in self.jobs else None)
        job.finished.connect(job.release)            # sonst bleibt jeder Job samt seinen Daten bis zum Fensterende
        if pause_ocr:
            token = ("job", id(job), time.time())        # Marke statt Qt-Objekt (wird auch in fremden Threads gelesen)
            ocrservice.pause(token)
            job.finished.connect(lambda t=token: ocrservice.resume(t))
            job.destroyed.connect(lambda *_a, t=token: ocrservice.resume(t))   # Fenster weg, bevor der Job endet
        job.start()
        return True

    def cancel_job(self):
        if self.current_job is not None and self.current_job.isRunning():
            self.current_job.cancel()
            self.lbl_status.setText(tr("Breche ab \u2026"))
            self.btn_cancel.setEnabled(False)

    def _on_progress(self, frac, text):
        self.progress.setRange(0, 1000)
        self.progress.setValue(int(frac * 1000))
        if text:
            self.lbl_status.setText(f"{text} \u2026  {frac * 100:.0f} %")

    def _src_now(self):
        """Welche Dateien und Seiten gerade gewaehlt sind: (Datei A, Datei B, Seite A, Seite B) - bei nur einer Datei
        steht sie in beiden Rollen. Das Ergebnis merkt sich diesen Stand (_result_src)."""
        single = not (self.path_a and self.path_b)
        pa_, pb_ = self.path_a or self.path_b, self.path_b or self.path_a
        if self.path_a:
            ga_, gb_ = self.sp_pa.value(), self.sp_pa.value() if single else self.sp_pb.value()
        else:
            ga_ = gb_ = self.sp_pb.value()
        return pa_, pb_, ga_, gb_

    def result_current(self):
        """Gehoert das gezeigte Ergebnis zu den gerade gewaehlten Dateien und Seiten? Nicht, wenn eine neu gewaehlte
        Datei sich nicht laden liess: dann steht noch das alte Ergebnis da, die Namen sind aber schon die neuen."""
        return self.payload is not None and getattr(self, "_result_src", None) == self._src_now()

    def start_compute(self):
        if not (self.path_a or self.path_b):
            self.show_start()
            return
        if self.running:
            self.pending = True
            return
        self.debounce.stop()
        single = not (self.path_a and self.path_b)
        pa_, pb_, ga_, gb_ = self._src_now()
        snap = dict(pa=pa_, pb=pb_, page_a=ga_, page_b=gb_,
                    dpi=self.dpi_value(), params=self.params(), crop=self.crop, crop_b=self.crop_b,
                    manual=self.manual_tf,
                    vf=self.vfilter, origin=self._compute_origin(), single=single,
                    pdf_off=tuple(sorted(getattr(self, "pdf_off", set()))),
                    vec=(not single) and self.chk_vec.isChecked() and self.chk_vec.isEnabled(),
                    vtol=self.sp_vtol.value())
        self._swap_page_anns()                           # Markierungen gehoeren zur Seite
        self.pending = False
        self._params_dirty = False
        self.btn_run.setText(tr("Vergleichen"))
        self.act_compare.setText(tr("Vergleichen"))
        self._update_mode_chip()
        if getattr(self, "_hint_keep", False):
            self._hint_keep = False                      # Hinweis „grosses Blatt“ (mit Knopf) stehen lassen
        else:
            self.banner.hide()
        if self.payload is None:
            self.stack.setCurrentWidget(self.work)
        self.canvas.preview_text = tr("Zeichnung wird geladen …") if single else tr("Vergleich läuft …")
        self._run_job(lambda ctx: self._compute(snap, ctx),
                      tr("Lade \u2026") if single else tr("Vergleiche \u2026"), lambda r: self._computed(r, snap),
                      pause_ocr=True)

    @staticmethod
    def _gray_key(path, page, dpi, vf=(None, None), hidden=()):
        filt = vf if (path.lower().endswith(".pdf") and vf != (None, None)) else (None, None)
        hidden = tuple(sorted(hidden)) if path.lower().endswith(".pdf") else ()
        try:                                         # Datei auf der Platte geaendert -> neu laden
            stt = os.stat(path)
            stamp = (stt.st_mtime_ns, stt.st_size)
        except OSError:
            stamp = None
        return ("gray", path, stamp, page, dpi if dp.is_vector(path) else 0, repr(filt), hidden), filt, hidden

    def _gray(self, path, page, dpi, log, vf=(None, None), hidden=()):
        key, filt, hidden = self._gray_key(path, page, dpi, vf, hidden)
        if self.cache.get("gk_" + path) != key:
            log(tr("Lade {} …").format(os.path.basename(path)))
            if filt != (None, None):
                self.cache["g_" + path] = dv.render_gray(path, page, dpi, *filt)
                self.cache["c_" + path] = None
            else:
                img = dc.read_image(path, page, dpi, hidden)
                self.cache["g_" + path] = dc.darkest_channel(img)    # dunkelster Kanal (wie load_gray)
                self.cache["c_" + path] = img if dp.is_colored(img) else None   # Farbfassung nur, wenn farbig
            self.cache["gk_" + path] = key
        return self.cache["g_" + path]

    def _color(self, path):
        return self.cache.get("c_" + path)

    def _compute_vec(self, snap, log):
        log.progress(0.05, tr("Lese Vektordaten"))
        p = snap["params"]
        if snap["crop"]:
            log(tr("Hinweis: Im Vektorvergleich wird immer das ganze Blatt verglichen (Ausschnitt ignoriert)."))
        fa = snap["vf"]
        a, b, oa, ob, both = dv.vector_diff(snap["pa"], snap["pb"], snap["page_a"], snap["page_b"], snap["dpi"],
                                            fa, fa, snap["vtol"], log)
        zone = dp.make_zone(a.shape, p.ignore, p.ignore_border)
        if zone is not None:
            oa[zone] = ob[zone] = False
            both[zone] = a[zone] > 0
        if p.min_area > 0:
            dp.filter_small(oa, ob, p.min_area, both=both)
        res = dp.Result(a, b, oa, ob, both, np.zeros_like(oa), zone)
        log(tr("Erzeuge Ansichten \u2026"))
        pa, pb, pd, po = build_pyramids(res)
        return dict(res=res, regs=[], regs_done=False, pa=pa, pb=pb, pd=pd, po=po)

    def _compute(self, snap, log):
        p = snap["params"]
        if snap.get("vec"):
            return self._compute_vec(snap, log)
        log.progress(0.01, tr("Lade ") + os.path.basename(snap["pa"]))
        ga = self._gray(snap["pa"], snap["page_a"], snap["dpi"], log, snap["vf"], snap.get("pdf_off", ()))
        # Schluessel und Farbfassung von A gleich festhalten: der Zwischenspeicher fuehrt je DATEI nur einen Platz -
        # ist B dieselbe Datei (andere Seite), ueberschreibt ihr Laden diesen Platz
        key_a, col_a = self.cache.get("gk_" + snap["pa"]), self._color(snap["pa"])
        log.check()
        if self.payload is None:                     # erste Berechnung: schon mal Zeichnung A zeigen
            k = min(1.0, 2400 / max(ga.shape))
            log.preview((cv2.resize(ga, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), ga.shape))
        if snap.get("single"):                       # nur eine Datei: anzeigen, nicht vergleichen
            a0 = dp.ink_from_gray(ga, p.thr, p.flatten)
            p, band = dp.resolve_lines(a0, p, self._vector_gw(snap["pa"], snap["page_a"], snap["dpi"], p))
            a, _b = dp.apply_line_filter(a0, a0, p, log)
            z = np.zeros(a.shape, bool)              # calloc: kostet erst Speicher, wenn beschrieben
            res = dp.Result(a, a, z, z, a > 0, z, None)
            log.progress(0.6, tr("Erzeuge Ansicht"))
            pa, pb, pd, po = build_pyramids(res)
            ca = self._color(snap["pa"])
            ca = ca if ca is not None else ga                # Original: Farbe oder Graustufen
            ca = hide_filtered(ca, a0, a)
            pc = build_color_pyramids(ca, len(pa))
            return dict(res=res, regs=[], regs_done=False, pa=pa, pb=pb, pd=pd, po=po, color=(ca, ca), pc=(pc, pc),
                        band=band)
        log.progress(0.12, tr("Lade ") + os.path.basename(snap["pb"]))
        gb = self._gray(snap["pb"], snap["page_b"], snap["dpi"], log, snap["vf"], snap.get("pdf_off", ()))
        log.check()
        key = (key_a, self.cache.get("gk_" + snap["pb"]), p.thr, p.flatten, p.align,
               snap["crop"], snap.get("crop_b"), repr(snap.get("manual")))
        if self.cache.get("key") != key:
            self.cache["key"] = None
            log.progress(0.22, tr("Richte aus"))
            a_full, b_full = dp.ink_from_gray(ga, p.thr, p.flatten), dp.ink_from_gray(gb, p.thr, p.flatten)
            align = p.align
            if snap.get("crop_b") and snap["crop"]:   # Bereiche selbst zugeordnet: Inhalt von A in B suchen
                box_b, mode, score = dp.match_region(a_full, b_full, snap["crop"], snap["crop_b"], log)
                a, b0 = dc.crop(a_full, snap["crop"]), dp.crop_padded(b_full, box_b, 0)
                if align in ("affine", "euclidean"):          # nicht verzerren, ausser es passt nur so
                    align = mode
                self.cache["region_score"] = score
                log(tr("Zugeordnete Bereiche: A {}  B {}").format(snap['crop'], box_b))
            else:
                a, b0, box_b = dp.crop_pair(a_full, b_full, snap["crop"], log)
            log.check()
            self.cache["b"], tf = dp.prepare_pair_tf(a, b0, align, log)
            self.cache["a"] = a
            self.cache["tf"], self.cache["box_b"] = tf, box_b     # fuer Suchtreffer in B (Punkte ausrichten)
            # Farbfassungen (nur Anzeige von Alt/Neu) genauso zuschneiden und ausrichten wie die Tinte
            # Originalfassungen fuer Alt/Neu (Farbe, sonst Graustufen) genauso zuschneiden und ausrichten
            ca, cb = col_a, self._color(snap["pb"])
            if (ca is None) != (cb is None):                 # eine farbig, eine grau: beide farbig fuehren
                ca = ca if ca is not None else cv2.cvtColor(ga, cv2.COLOR_GRAY2BGR)
                cb = cb if cb is not None else cv2.cvtColor(gb, cv2.COLOR_GRAY2BGR)
            ca = ca if ca is not None else ga
            cb = cb if cb is not None else gb
            ca = dc.crop(ca, snap["crop"])
            cb = dp.apply_tf(dp.crop_padded(cb, box_b, 255) if snap.get("crop_b") and snap["crop"] else dc.crop(cb, box_b), tf)
            if snap.get("manual") is not None:           # manuelle Ausrichtung zusaetzlich anwenden
                M = np.float32(snap["manual"])
                h_, w_ = self.cache["a"].shape
                bm = cv2.warpAffine(self.cache["b"], M, (w_, h_), flags=cv2.INTER_LINEAR, borderValue=0)
                self.cache["b"] = ((bm > 127).astype(np.uint8)) * 255
                cb = cv2.warpAffine(cb, M, (w_, h_), flags=cv2.INTER_LINEAR,
                                    borderValue=(255, 255, 255) if cb.ndim == 3 else 255)
            self.cache["color"] = (ca, cb)
            self.cache["key"] = key
        log.check()
        p, band = dp.resolve_lines(self.cache["a"], p, self._vector_gw(snap["pa"], snap["page_a"], snap["dpi"], p))
        res = dp.run_compare(self.cache["a"], self.cache["b"], p, log, cancel=log.cancelled,
                             progress=lambda f, t: log.progress(0.3 + 0.62 * f, t))
        log.progress(0.93, tr("Erzeuge Ansichten"))
        pa, pb, pd, po = build_pyramids(res)
        ca, cb = self.cache.get("color", (None, None))
        if res.a is not self.cache["a"]:                       # Linienfilter: auch im Original ausblenden
            ca, cb = hide_filtered(ca, self.cache["a"], res.a), hide_filtered(cb, self.cache["b"], res.b)
        return dict(res=res, regs=[], regs_done=False, pa=pa, pb=pb, pd=pd, po=po, color=(ca, cb),
                    pc=(build_color_pyramids(ca, len(pa)), build_color_pyramids(cb, len(pa))), band=band)

    def _vector_gw(self, path, page, dpi, p):
        """Koerperkantenbreite (px) aus den echten Strichbreiten eines Vektor-PDF; None = aus den Pixeln schaetzen."""
        if p.lines not in ("contours", "thin") or not path.lower().endswith(".pdf") or not dv.available():
            return None
        key = ("strokes", path, page, dpi, self.cache.get("gk_" + path))
        if self.cache.get("sk_" + path) != key:
            try:
                hist = dv.stroke_hist(path, page, dpi)
            except Exception:                                   # noqa: BLE001
                hist = {}
            self.cache["sh_" + path], self.cache["sk_" + path] = hist, key
        hist = self.cache["sh_" + path]
        if sum(hist.values()) < 1000:                          # kaum Vektorlinien (z. B. eingebetteter Scan)
            return None
        return de.geometry_width_from_strokes(hist)

    @staticmethod
    def _sharp_file(path, snap):
        """Grunddaten einer PDF/SVG-Quelle fuers scharfe Nachrendern (oder None)."""
        if not path or os.path.splitext(path)[1].lower() not in dc.VECTOR_EXT:
            return None
        try:
            st = os.stat(path)
        except OSError:
            return None
        # stamp: Datei geaendert -> neu oeffnen, nichts Altes zeigen
        return dict(path=path, dpi=snap["dpi"], hidden=tuple(snap.get("pdf_off", ())), stamp=(st.st_mtime_ns, st.st_size))

    def _sharp_source(self, snap):
        """Quellen (A, B) fuer scharfes Nachrendern beim starken Hineinzoomen, nur wenn die angezeigten Bilder genau
        die PDF/SVG-Seiten sind: kein Linienfilter, kein Vektorfilter. B bekommt die Umrechnung T (Seitenpixel ->
        Anzeige), mit der es zugeschnitten und ausgerichtet wurde. Bildaenderungen beruecksichtigt _sharp_apply."""
        if snap.get("vec") or snap["params"].lines != "all" or snap.get("vf") not in (None, (None, None)):
            return None, None
        a = self._sharp_file(snap.get("pa"), snap)
        crop = snap.get("crop") if not snap.get("single") else None
        if a:
            a.update(page=snap["page_a"], off=(crop[0], crop[1]) if crop else (0, 0))
        b = None if snap.get("single") else self._sharp_file(snap.get("pb"), snap)
        if b:
            pts = np.float64([[0, 0], [1000, 0], [0, 1000]])    # affine Umrechnung aus drei Punkten
            box = self.cache.get("box_b")
            q = dp.map_points_tf(pts, self.cache.get("tf"), box=box, manual=snap.get("manual"))
            T = cv2.getAffineTransform(pts.astype(np.float32), q.astype(np.float32)).astype(float)
            b.update(page=snap["page_b"], T=tuple(tuple(float(x) for x in row) for row in T))
        return a, b

    def _sharp_apply(self):
        """Scharfes Nachrendern nur, solange die gezeigte Zeichnung unbearbeitet ist - sonst zeigte es beim
        Hineinzoomen den alten Inhalt der Datei (z. B. einen verschobenen Ausschnitt an der alten Stelle)."""
        a, b = getattr(self, "_sharp_base", None) or (None, None)
        if getattr(self, "_edit_ver", 0):
            a = b = None
        self.canvas.set_vector_src(a, b)

    def _scan_hint(self):
        """Einmal je Datei beim Ansehen einer Rasterzeichnung: schiefer Scan oder Foto eines Blatts? Dann Hinweis mit
        Knopf zur passenden Aufbereitung (nichts geschieht von selbst)."""
        path = self.path_a or self.path_b
        if not (self.view_only and path) or path in self._hinted or dp.is_vector(path):
            return
        self._hinted.add(path)
        g = self.cache.get("g_" + path)
        if g is None:
            return
        try:
            hint = de.scan_hint(g)
        except Exception:                                  # noqa: BLE001 - nur ein Hinweis
            log.exception("Scan-Hinweis")
            return
        if hint and hint[0] == "photo":
            self.banner.show_msg(tr("Sieht aus wie ein Foto eines Blatts. Entzerren macht es rechteckig und "
                                    "maßhaltig."), "info", action=(tr("Entzerren …"), self.sheet_perspective),
                                 timeout=15)
        elif hint:
            self.banner.show_msg(tr("Die Zeichnung liegt um {}° schief.").format(QLocale().toString(hint[1], "f", 1)),
                                 "info", action=(tr("Gerade ausrichten …"), self.sheet_straighten), timeout=15)

    def _computed(self, r, snap):
        keep = self.payload is not None and snap["crop"] == self._crop_seen
        self.payload = r
        self._result_src = (snap["pa"], snap["pb"], snap["page_a"], snap["page_b"])   # dazu gehoert das Ergebnis
        self.index_info = None
        self.canvas.selected = None
        self._set_origin(snap["origin"])           # Anmerkungen/Zonen haften am Blatt, nicht am Ausschnitt
        self.canvas.set_data(r["res"], r["pa"], r["pb"], r["pd"], r["regs"], keep_view=keep, po=r["po"],
                             pc=r.get("pc"))
        self._sharp_base = self._sharp_source(snap)
        self._sharp_apply()
        self._crop_seen = snap["crop"]
        self.canvas.zones = self._local_zones()
        self._refresh_frame()
        self.canvas.set_preview(None, None)
        self.stack.setCurrentWidget(self.work)
        was_view_only = self.view_only
        self._set_view_only(bool(snap.get("single")))
        if snap.get("single"):
            self._set_mode("A")
            self.canvas.labels = ("A", "A")
        else:
            self.canvas.labels = ("A  " + os.path.basename(self.path_a), "B  " + os.path.basename(self.path_b))
            if was_view_only or self.canvas.mode not in self.mode_actions:
                self._set_mode("D")
            # Optionen-Leiste bleibt zu; sie oeffnet nur, wenn man selbst auf "Optionen" klickt
        if self.restore_regs is not None and not snap.get("single"):
            r["regs"][:] = self.restore_regs   # Pruefstand aus dem Projekt
            r["regs_done"] = True
            self.restore_regs = None
        if snap["params"].lines in ("contours", "thin") and r.get("band") == (0, 0):
            self.banner.show_msg(tr("Linienfilter wirkt hier nicht: Die Zeichnung hat keine deutlich "
                                    "unterschiedlichen Strichstärken. Es werden alle Linien gezeigt."), "info",
                                 timeout=12)
        self._regs_stale = False
        self._set_reviewing(False)
        if snap.get("crop_b") and snap["crop"] and self.cache.get("region_score", 1.0) < 0.35:
            self.banner.show_msg(tr("Die zugeordneten Bereiche passen kaum zusammen. Ergebnis prüfen oder in B einen "
                                    "größeren Bereich um dieselbe Stelle wählen."), "warn", timeout=15)
        self._regs_ver = getattr(self, "_regs_ver", 0) + 1    # neue Liste: Rueckgaengig beginnt fuer sie neu
        self._cur_state = self._state()
        recent_add(self.settings, a=self.path_a, b=self.path_b, project=self.project_path)
        self._update_enabled()
        self._refresh_pdf_layers()
        QTimer.singleShot(0, self, self._auto_import_pdf_comments)
        QTimer.singleShot(400, self, self._scan_hint)
        self._bg_idle_start()                          # Text schon mal lesen, sobald das Programm ruht
        if self.search_bar.isVisible():                # Treffer an die neue Lage anpassen
            QTimer.singleShot(0, self, self.run_search)
        self._fill_table()
        self._update_title()
        self.canvas.setFocus()
        if snap.get("single"):
            self._busy(False, tr("Bereit. Mausrad = zoomen, Ziehen = verschieben, rechte Maustaste ziehen = Zoom-Rahmen."))
        else:
            self._busy(False, "")                      # Ergebnis steht in Liste und Legende, kein Hinweistext noetig
        if self.pending or (self.chk_live.isChecked() and getattr(self, "_params_dirty", False)):
            self.start_compute()

    def _failed(self, msg, details=""):
        self._busy(False, tr("Fehler"))
        self._log(tr("FEHLER: ") + msg)
        self.canvas.set_preview(None, None)
        if self.payload is None:
            self.show_start()
            QMessageBox.warning(self, APP, msg)
        else:
            if not self.result_current():            # altes Ergebnis, neue Namen: nicht als Beleg ausgeben
                msg += "\n" + tr("Angezeigt wird noch das vorige Ergebnis. Speichern und Berichte sind gesperrt, bis "
                                 "eine lesbare Datei gewählt ist.")
            self.banner.show_msg(msg, "error", details)

    def _busy(self, on, text):
        self.progress.setVisible(on)
        self.progress.setRange(0, 0)                 # unbestimmt, bis die erste Fortschrittsmeldung kommt
        self.btn_cancel.setVisible(on)
        self.btn_cancel.setEnabled(True)
        self.lbl_status.setText(text)
        self.btn_run.setEnabled(not on)
        self.btn_regs.setEnabled(not on)
        self.act_compare.setEnabled(not on and bool(self.path_a and self.path_b))

    def _log(self, text):
        self.log.appendPlainText(text)
        self.lbl_status.setText(text.strip())

    # --- Ansicht und Werkzeuge
    def _set_mode(self, m):
        if self.view_only and m != "A":
            return
        self.mode_actions[m].setChecked(True)
        seg = {"N": "B", "R": "A"}.get(m, m)
        if seg in self.seg_buttons:
            self.seg_buttons[seg].setChecked(True)
        self.chk_highlight.blockSignals(True)
        self.chk_highlight.setChecked(m in ("N", "R"))
        self.chk_highlight.blockSignals(False)
        fit_after = (m == "Y") != (self.canvas.mode == "Y")      # Nebeneinander halbiert die Breite
        self.canvas.mode = m
        self._update_view_btn()
        self.act_legend.setEnabled(m in ("D", "O", "N", "R") and not self.view_only)   # Legende nur im Vergleich
        if fit_after:
            self.canvas.fit()
        if m == "K" and self.act_pause.isChecked():
            self.act_pause.setChecked(False)       # Klick auf \u201eBlinken\u201c hebt eine Pause immer auf
        self._update_options()
        if m == "K" and not self.act_pause.isChecked():
            self.blink.start()
        else:
            self.blink.stop()
        self.canvas.update()

    def _pause_blink(self, on):
        if on:
            self.blink.stop()
        elif self.canvas.mode == "K":
            self.blink.start()
        self.canvas.update()

    def _blink(self):
        self.canvas.blink_b = not self.canvas.blink_b
        self.canvas.update()

    def _space(self):
        if self.canvas.mode != "K":
            self._set_mode("K")
            self.act_pause.setChecked(True)        # Leertaste = von Hand schalten
        self.canvas.blink_b = not self.canvas.blink_b
        self.canvas.update()

    def swap_ab(self):
        a, b = self.path_a, self.path_b
        if not (a and b):
            return
        pa, pb = self.sp_pa.value(), self.sp_pb.value()
        self.path_a, self.path_b = b, a
        ta, tb_ = self.lbl_a.text(), self.lbl_b.text()
        ua, ub = self.lbl_a.toolTip(), self.lbl_b.toolTip()
        self.lbl_a.setText(tb_)
        self.lbl_a.setToolTip(ub)
        self.lbl_b.setText(ta)
        self.lbl_b.setToolTip(ua)
        self.n_pages_a, self.n_pages_b = self.n_pages_b, self.n_pages_a
        for sp, n, v in ((self.sp_pa, self.n_pages_a, pb), (self.sp_pb, self.n_pages_b, pa)):
            sp.blockSignals(True)
            sp.setRange(1, max(1, n))
            sp.setValue(v)
            sp.blockSignals(False)
        self._vec_inspect("A", self.path_a)
        self._vec_inspect("B", self.path_b)
        self.start_compute()

    def copy_result(self):
        if self.canvas.tool == "area" and self.canvas.sel_rects:
            self.area_copy()
            return
        if self.canvas.tool == "hand" and self.canvas.selected_anns():   # gewaehlte Markierungen kopieren
            self.copy_markups()
            return
        if not self._need_result():
            return
        mode, overlays = self.canvas.mode, self.act_overlays.isChecked()
        out = np.ascontiguousarray(self.export_render(mode, overlays))
        h, w = out.shape[:2]
        fmt = QImage.Format.Format_BGR888 if out.ndim == 3 else QImage.Format.Format_Grayscale8
        img = QImage(out.data, w, h, out.strides[0], fmt).copy()
        QGuiApplication.clipboard().setImage(img)
        self._log(tr("Ergebnis in die Zwischenablage kopiert."))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self, self._fit_toolbar)

    def _canvas_menu(self, gpos):
        m = QMenu(self)
        m.addAction(self.act_fit)
        m.addAction(self.act_100)
        m.addAction(self.act_rotate)
        m.addSeparator()
        for key in ("hand", "measure", "text", "cloud", "arrow", "highlight"):
            m.addAction(self.tool_actions[key])
        m.addSeparator()
        if self.path_a and self.path_b:
            m.addAction(tr("A und B tauschen"), self.swap_ab)
        if self.canvas.zone_sel is not None:
            m.addAction(tr("Zone löschen"), self._zone_delete)
            m.addSeparator()
        if self.payload is not None and self.canvas._mouse is not None:   # Nullpunkt fuer Koordinaten
            c = self.canvas
            ix, iy = c.to_img(c._vp(c._mouse))
            sx, sy, _k = c.snap_point(ix, iy) if c.snap else (ix, iy, None)
            m.addAction(tr("Nullpunkt hier setzen"), lambda: (setattr(c, "coord_origin", (sx, sy)), c.update()))
            if c.coord_origin is not None:
                m.addAction(tr("Nullpunkt zurücksetzen"), lambda: (setattr(c, "coord_origin", None), c.update()))
            m.addSeparator()
        if self.canvas.sel_rects:                        # Bereichsauswahl: ihre Befehle zuerst
            for k, b in self.area_buttons.items():
                if b.isVisible():
                    m.addAction(b.text(), b.click if isinstance(b, QPushButton) else b.trigger)
            m.addSeparator()
        if not self.canvas.sel_rects:                    # mit Bereichsauswahl stehen Kopieren & Co. schon oben
            m.addAction(self.act_copy)
            m.addAction(self.act_copy_sel)
        if self.view_only:
            m.addAction(self.act_move_sel)
        m.addAction(self.act_export_img)
        self._add_crop_actions(m)
        if not self.canvas.sel_rects and not self.canvas.selected_anns():   # nichts gewaehlt: ganze Ansicht
            m.addAction(self.act_copy_view)
        m.exec(gpos)

    def _zoom_box_done(self):
        """Zoom-Rahmen ueber Taste/Menue: einmalig, danach zurueck. Ueber die Palette gewaehlt: bleibt aktiv."""
        if not self.tool_actions["zoom"].isChecked():
            self._set_tool(self._prev_tool)

    def _set_tool(self, t):
        c = self.canvas
        if t == "zoom" and c.tool != "zoom":
            self._prev_tool = c.tool                   # Zoom-Rahmen ist einmalig, danach zurueck
        if c.float is not None and t != "cutmove":       # schwebenden Ausschnitt beim Werkzeugwechsel absetzen
            self._float_done(True)
        if t != "area" and c.sel_rects:                  # Bereichsauswahl gilt nur im Werkzeug "Bereich"
            c.sel_rects = []
        c.zone_sel = None
        c.tool = t
        if c.ann_selected is not None or c.ann_multi:  # Werkzeugwechsel hebt die Auswahl auf (Leiste zeigt Vorgabe)
            c.ann_selected = None
            c.ann_multi = set()
            self.list_anns.blockSignals(True)
            self.list_anns.clearSelection()
            self.list_anns.setCurrentRow(-1)
            self.list_anns.blockSignals(False)
            self._sync_ann_controls()
        c.measure = []
        c.poly, c._poly_hover, c._pen = [], None, None
        c.snap_hint = None
        c.hover = None
        c._ann_prev = None
        c._rubber = None
        c._drag = None                                   # angefangenes Ziehen gehoert zum alten Werkzeug
        b = getattr(self, "group_buttons", {}).get(t)
        if b is not None:
            m = b.menu()                                   # Gruppenknopf zeigt das zuletzt gewaehlte Werkzeug
            b.setDefaultAction(self.tool_actions[t])
            b.setMenu(m)
            first = m.actions()[0] if m.actions() else None
            g0 = next((k for k, a in self.tool_actions.items() if a is first), None)
            if g0:
                self.settings.setValue("palette_" + g0, t)
        if t in self.tool_actions:
            self.tool_actions[t].setChecked(True)
        else:                                  # Zone/Ausschnitt/Zoom: kein Knopf in der Palette
            for a in self.tool_actions.values():
                if a.isChecked():
                    a.actionGroup().setExclusive(False)
                    a.setChecked(False)
                    a.actionGroup().setExclusive(True)
        if t in ("text", "number", "check", "rect", "arrow", "approval", "zone", "crop", "measure", "region", "cloud",
                 "highlight", "ellipse", "line", "polyline", "polygon", "pen", "area", "redact", "pixelate"):
            self.act_overlays.setChecked(True)
        self._update_options()
        c.setCursor(Qt.CursorShape.OpenHandCursor if t == "hand" else Qt.CursorShape.CrossCursor)
        self.statusBar().showMessage(TOOL_HINTS.get(t, ""), 8000)
        c.setFocus()
        c.update()

    def _toggle_loupe(self, on):
        self.canvas.loupe = on
        self._update_options()
        self.canvas.update()

    def _mkind_changed(self, *_):
        self.canvas.measure_kind = self.cb_mkind.currentData()
        self._set_tool("measure")

    def _toggle_overlays(self, on):
        self.canvas.show_overlays = on
        self.canvas.update()

    def _toggle_regs(self, on):
        self.canvas.show_regs = on
        self.canvas.update()

    def _toggle_snap(self, on):
        self.canvas.snap = on
        self.canvas.snap_hint = None

    def _zoom100(self):
        c = self.canvas
        if c.res is not None:
            c.zoom_to(1.0, c.ox + c.width() / 2 / c.scale, c.oy + c.height() / 2 / c.scale)

    def _on_cursor(self, ix, iy, s):
        c = self.canvas
        if c.coord_origin is not None:                 # Koordinaten ab Nullpunkt (y nach oben, wie im CAD)
            x, y = c.to_coords(ix, iy)
            u = rep.MEASURE_FMT.get("unit", "mm")
            self.lbl_pos.setText(tr("x {:.2f}  y {:.2f} {}  (ab Nullpunkt)").format(x, y, u))
            return
        mm = c.mm_px
        self.lbl_pos.setText(tr("x {}  y {} px   |   {:.1f} / {:.1f} mm").format(ix, iy, ix * mm, iy * mm))

    def _on_view_changed(self, s):
        self.lbl_zoom.setText(f"{s * 100:.0f} %")


class _FileOpenFilter(QObject):
    """macOS: Dateien, die im Finder auf das Programm gezogen oder mit ihm geoeffnet werden."""

    def __init__(self, win):
        super().__init__()
        self.win, self.files = win, []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._flush)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.FileOpen and ev.file():
            self.files.append(ev.file())
            self.timer.start(300)                    # mehrere Dateien kommen einzeln nacheinander
            return True
        return False

    def _flush(self):
        files, self.files = self.files, []
        act = QApplication.activeWindow()
        win = act if isinstance(act, MainWindow) else (WINDOWS[-1] if WINDOWS else None)
        if files and win is not None:
            win._files_dropped(files)


def setup_logging():
    """Logdatei im Benutzerordner (rotierend) und unbehandelte Fehler dort eintragen statt abzustuerzen."""
    import logging.handlers
    try:
        fh = logging.handlers.RotatingFileHandler(os.path.join(app_data_dir(), "zeichnungsvergleich.log"),
                                                  maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        root = logging.getLogger()
        root.addHandler(fh)
        root.setLevel(logging.INFO)
    except OSError:
        pass

    def hook(et, ev, tb):
        import traceback
        text = "".join(traceback.format_exception(et, ev, tb))
        log.error("Unbehandelter Fehler:\n" + text)
        app = QApplication.instance()
        for w in (app.topLevelWidgets() if app else []):
            if isinstance(w, MainWindow):
                if issubclass(et, PermissionError):   # typisch Windows: Datei in Acrobat/Excel geoeffnet
                    msg = tr("Datei kann nicht geschrieben werden – ist sie in einem anderen Programm geöffnet? ({})")
                    w.banner.show_msg(msg.format(getattr(ev, "filename", "") or ev), "error", text)
                else:
                    w.banner.show_msg(tr("Unerwarteter Fehler: {}: {}").format(et.__name__, ev), "error", text)
                break
    sys.excepthook = hook


def selftest():
    """Prueft im fertigen Programm, ob alle Bausteine laden und rechnen (Aufruf mit --selbsttest)."""
    import tempfile
    out, ok = [], True

    def step(name, fn):
        nonlocal ok
        try:
            r = fn()
            out.append(tr("OK      {}").format(name) + (f": {r}" if r else ""))
        except Exception as e:                       # noqa: BLE001
            ok = False
            out.append(tr("FEHLER  {}: {}: {}").format(name, type(e).__name__, e))
    tmp = tempfile.mkdtemp()
    img = np.full((600, 800), 255, np.uint8)
    cv2.rectangle(img, (50, 50), (700, 500), 0, 3)
    cv2.putText(img, tr("Massstab 1:5"), (80, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 0, 2)
    img2 = img.copy()
    cv2.circle(img2, (500, 200), 60, 0, 3)
    pa, pb = os.path.join(tmp, "a.png"), os.path.join(tmp, "b.png")
    dc.imwrite_any(pa, img)
    dc.imwrite_any(pb, img2)

    def compare():
        p = dp.Params()
        a = dp.ink_from_gray(dp.load_gray(pa), p.thr)
        b = dp.prepare_pair(a, dp.ink_from_gray(dp.load_gray(pb), p.thr), p.align, lambda *_: None)
        r = dp.run_compare(a, b, p, lambda *_: None)
        assert r.ob.any(), tr("Aenderung nicht gefunden")
        return tr("{} Aenderung(en)").format(len(rep.find_regions(r)))

    def pdf():
        import pymupdf
        d = pymupdf.open()
        d.new_page().insert_text((72, 72), "Test")
        f = os.path.join(tmp, "t.pdf")
        d.save(f)
        return f"{dc.read_image(f, dpi=72).shape}"

    def dxf():
        import ezdxf
        d = ezdxf.new()
        d.modelspace().add_line((0, 0), (100, 50))
        f = os.path.join(tmp, "t.dxf")
        d.saveas(f)
        return f"{dc.read_image(f, dpi=72).shape}"

    def ocr():
        if not rep.ocr_available():
            return tr("nicht enthalten")
        return " ".join(t[-1] for t in rep.ocr_image(img))

    def ocr_process():                           # eigener Prozess (Hintergrund): startet er auch in der App?
        if not rep.ocr_available():
            return tr("nicht enthalten")
        fut = ocrservice.submit(("selbsttest",), src=ocrservice.source(pa, 1, 200))   # laedt die Seite selbst
        r = fut.result(timeout=120)
        ocrservice.stop()
        return " ".join(t[-1] for t in r)
    step(tr("Vergleich"), compare)
    step("PDF", pdf)
    step("DXF", dxf)
    step(tr("Texterkennung"), ocr)
    step(tr("Texterkennung im Hintergrund"), ocr_process)
    def excel():                                 # Tabelle/Diagramm als Excel (openpyxl)
        import openpyxl
        wb = openpyxl.Workbook()
        wb.active.append(["x", 1.5])
        f = os.path.join(tmp, "t.xlsx")
        wb.save(f)
        return f"openpyxl {openpyxl.__version__}"
    step("Excel", excel)

    def handover():                              # schneller Start: Dateien an ein laufendes Programm geben
        import quickstart as qs
        from PySide6.QtCore import QCoreApplication
        _app = QCoreApplication.instance() or QCoreApplication([])
        qs.SERVER = f"zgmax-selbsttest-{os.getpid()}"
        srv = qs.serve(lambda files: None)
        assert srv is not None, tr("Annahme weiterer Aufrufe nicht moeglich")
        srv.close()
        return "QtNetwork"
    step(tr("Uebergabe an laufendes Programm"), handover)
    step(tr("Schrift"), lambda: os.path.basename(str(dc._font_path())))
    text = tr("{} {} Selbsttest\n").format(APP, VERSION) + "\n".join(out)
    log.info(text)
    print(text)
    return 0 if ok else 1


def install_qt_translations(app):
    """Knoepfe der Qt-eigenen Fenster (Speichern, Verwerfen, Abbrechen, Ja/Nein, Dateiauswahl) in der
    Programmsprache. Englisch ist die Grundsprache von Qt und braucht nichts."""
    from PySide6.QtCore import QLibraryInfo, QTranslator
    if i18n.LANG == "en":
        return None
    t = QTranslator(app)
    if t.load(f"qtbase_{i18n.LANG}", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(t)
        return t
    log.info("Qt-Uebersetzung qtbase_%s nicht gefunden", i18n.LANG)
    return None


def main(app=None, preview=None):
    """Programm starten. app/preview kommen vom schnellen Einstieg (zgmax_start): die QApplication und ggf. die
    Sofortvorschau des Bildes, die stehen bleibt, bis das Hauptfenster die Zeichnung selbst zeigt."""
    import multiprocessing
    import time
    import quickstart as qs
    multiprocessing.freeze_support()             # Texterkennung im eigenen Prozess (ocrservice), auch in der App
    if "--selbsttest" in sys.argv:
        setup_logging()
        sys.exit(selftest())
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is not None:
            setattr(sys, name, SafeStream(getattr(sys, name)))
    if app is None:
        app = qs.make_app(sys.argv)              # Symbol in der Taskleiste, Groesse der Oberflaeche
    app.setApplicationName(APP)
    app.setProperty("zgmax_remember_window", not ("--startzeit" in sys.argv))   # Fensterlage merken/wiederherstellen
    app.setOrganizationName("ZGmax")
    app.setApplicationVersion(VERSION)
    app.setStyle(tr("Fusion"))
    setup_logging()
    install_qt_translations(app)
    log.info(tr("Start {} {} ({}, Python {})").format(APP, VERSION, sys.platform, sys.version.split()[0]))
    apply_theme(app, theme_setting(app_settings()))
    ico = os.path.join(HERE, "icon.png")
    if os.path.isfile(ico):
        app.setWindowIcon(QIcon(ico))
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    proj = [a for a in args if a.lower().endswith(PROJECT_EXT)]
    args = [a for a in args if a not in proj]
    w = MainWindow(args[0] if len(args) > 0 else None, args[1] if len(args) > 1 else None)
    WINDOWS.append(w)
    qs.mark("Fenster")
    fo = _FileOpenFilter(w)
    app.installEventFilter(fo)
    timing = "--startzeit" in sys.argv

    def shown():
        """Hauptfenster zeigt die Zeichnung (oder die Startseite): Vorschau weg, ggf. Startzeit melden."""
        if preview is not None:
            preview.close()
        qs.mark("Bild" if args else "Startseite")
        log.info(qs.report())
        if timing:
            print(qs.report())
            out = os.environ.get("ZGMAX_STARTZEIT_DATEI")        # Windows-App ohne Konsole: in eine Datei
            if out:
                with open(out, "a", encoding="utf-8") as f:
                    f.write(qs.report() + "\n")
            QTimer.singleShot(0, app.quit)
    if preview is not None and args and not proj:
        w.resize(preview.size())                 # Hauptfenster uebernimmt Platz und Groesse der Vorschau
        w.move(preview.pos())
        t_wait = time.time()
        swap = QTimer(w)

        def check():
            ready = w.payload is not None and not w.running
            stuck = time.time() - t_wait > 0.4 and not w.running      # Fehler, Abbruch
            if ready or stuck or QApplication.activeModalWidget() is not None or time.time() - t_wait > 20:
                swap.stop()
                w.show()
                shown()
        swap.timeout.connect(check)
        swap.start(20)
    else:
        w.show()
        if timing and args and not proj:
            wait = QTimer(w)
            wait.timeout.connect(lambda: (wait.stop(), shown()) if (w.payload is not None and not w.running) else None)
            wait.start(20)
        else:
            QTimer.singleShot(0, shown)
    if proj:
        QTimer.singleShot(0, lambda: w.project_open(proj[0]))

    def from_other_start(files):
        """Ein weiterer Aufruf (Doppelklick auf eine Datei) gibt seine Dateien an dieses Programm."""
        act = QApplication.activeWindow()
        win = act if isinstance(act, MainWindow) else (WINDOWS[-1] if WINDOWS else None)
        if win is None:
            return
        n = len(WINDOWS)
        if files:
            win._files_dropped(files)
        top = WINDOWS[-1] if len(WINDOWS) > n else win               # neues Fenster nach vorn, sonst dieses
        if top.isMinimized():
            top.showNormal()
        top.raise_()
        top.activateWindow()
    if not timing:
        app._zgmax_server = qs.serve(from_other_start)               # Referenz halten

        def serve_later():                                           # nach „Neu starten“: der alte Lauf endet erst
            if app._zgmax_server is None:
                app._zgmax_server = qs.serve(from_other_start)
        if app._zgmax_server is None and "--neu" in sys.argv:
            QTimer.singleShot(5000, serve_later)
    app.aboutToQuit.connect(ocrservice.stop)
    app.aboutToQuit.connect(MainWindow.clear_process_autosaves)   # normales Ende: keine Wiederherstellen-Frage
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
