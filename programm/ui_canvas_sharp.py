"""Zeichenflaeche: PDF beim starken Hineinzoomen scharf zeigen. Teil von Canvas.

Die Zeichnungen liegen als Bilder in der eingestellten Aufloesung vor (Vergleichen, Messen und Markieren arbeiten
darauf). Sind sie sehr gross gezoomt, wuerde jedes Bildpixel nur vergroessert. Stammen sie aus PDF/SVG und werden sie
unveraendert gezeigt (ohne Bearbeitung, Linien- und Vektorfilter), rendert diese Erweiterung den sichtbaren
Ausschnitt direkt aus den Dateien in Bildschirmaufloesung und legt ihn darueber. Am Vergleich und an den Koordinaten
aendert das nichts.

- Alt (A) und Neu (B, auch Blinken, Nebeneinander, Schieber): Originalfarben aus der Datei. B wird mit derselben
  affinen Umrechnung (Zuschnitt, Massstab, Ausrichtung, manuelles Ausrichten) gerendert, mit der es angezeigt wird.
- Ueberlagerungen (Vergleich, Ueberlagerung, Neu/Entfernt hervorgehoben): die Farbe jedes Bildpixels (rot, blau, grau,
  gruen) kommt aus dem Vergleichsergebnis, die Linien scharf aus A bzw. B. Es erscheint nur, was das Ergebnis zeigt.

Gerendert wird in Kacheln (TILE Geraetepixel) auf festen Zoomstufen (LEVELS je Verdopplung): Verschieben rendert nur
neu sichtbare Kacheln, kleine Zoomschritte nutzen die vorhandenen. Kacheln entstehen einzeln zwischen den Ereignissen
der Oberflaeche (PyMuPDF haelt beim Rendern den GIL, ein Thread wuerde die Oberflaeche genauso aufhalten), je Takt
hoechstens BUDGET Sekunden. Bis eine Kachel da ist, zeigt die Stelle das normale Bild bzw. eine Kachel anderer Stufe.
"""
import time
from collections import OrderedDict

from ui_common import *  # noqa: F401,F403
from ui_canvas_geom import invert_view

SHARP_FROM = 1.25          # ab dieser Vergroesserung (Geraetepixel je Bildpixel) wird nachgerendert
TILE = 256                 # Kachelgroesse in Geraetepixeln
LEVELS = 3                 # Zoomstufen je Verdopplung (Kachel wird hoechstens um 2**(1/3) verkleinert gezeigt)
CACHE_MIN = 400            # so viele Kacheln mindestens behalten (je ~0,2 MB)
BUDGET = 0.025             # Sekunden Rendern je Takt, dann wieder Ereignisse der Oberflaeche
ZOOM_REST_MS = 90          # nach einem Zoomschritt so lange Ruhe abwarten, bevor die neue Stufe gerendert wird

NEEDS = {"A": "A", "B": "B", "D": "AB", "O": "AB", "N": "B", "R": "A"}   # Ansicht -> benoetigte Quellen
# Farbcodes wie dc.render: 0 Papier, 1 grau (in beiden), 2 gruen (verschoben), 3 rot (nur A), 4 blau (nur B)
_CODE_COL = np.array([(255, 255, 255), (150, 150, 150), (0, 170, 0), (0, 0, 255), (255, 0, 0)], np.uint8)
_CODE_COL_INV = _CODE_COL.copy()
_CODE_COL_INV[0], _CODE_COL_INV[1] = (26, 24, 22), (175, 175, 175)        # wie invert_view fuer Vergleichsbilder


def sharp_level(S):
    """Zoomstufe (Geraetepixel je Bildpixel), in der fuer die Vergroesserung S gerendert wird: naechste Stufe >= S."""
    return 2.0 ** (math.ceil(LEVELS * math.log2(S) - 0.02) / LEVELS)


def _color_codes(img):
    """Vergleichsbild (BGR) -> Farbcode je Pixel (0 = Papier oder Zonenfarbe)."""
    code = np.zeros(img.shape[:2], np.uint8)
    for c in range(1, len(_CODE_COL)):
        code[(img == _CODE_COL[c]).all(axis=2)] = c
    return code


class CanvasSharpMixin:
    """Wird in Canvas eingemischt. Das Hauptfenster setzt die Quellen per set_vector_src(a, b): je dict(path, page,
    dpi, hidden=(), stamp=(mtime, Groesse)) oder None. A hat dazu off=(x, y) (Zuschnitt), B eine Umrechnung
    T=((a, b, c), (d, e, f)) von Pixeln der ganzen Seite B in die Anzeige (wie A). vector_src = Quelle A."""

    def _sharp_init(self):
        self.vector_src = None
        self.vector_src_b = None
        self._sharp_tiles = OrderedDict()      # (Ansicht, Stufe, i, j) -> dict(img, inv, parts)
        self._sharp_docs = {}                  # "A"/"B" -> (Schluessel, Dokument, Seitenrechteck, DisplayList)
        self._sharp_req = {}                   # Ansicht -> fehlende Kacheln (aus dem letzten Zeichnen)
        self._sharp_todo = []                  # alle fehlenden Kacheln, wichtigste zuerst
        self._sharp_frame = 0                  # zaehlt paintEvent (Anforderungen gelten je Zeichnen)
        self._sharp_req_frame = -1
        self._sharp_q = None                   # zuletzt gezeigte Stufe
        self._sharp_drawonly = False           # Lupe: nur vorhandene Kacheln zeigen, nichts anfordern
        self._sharp_timer = QTimer(self)       # rendert Kachel fuer Kachel
        self._sharp_timer.setSingleShot(True)
        self._sharp_timer.setInterval(0)
        self._sharp_timer.timeout.connect(self._sharp_work)
        self._sharp_rest = QTimer(self)        # nach Zoomschritten erst kurze Ruhe (nicht jede Zwischenstufe rendern)
        self._sharp_rest.setSingleShot(True)
        self._sharp_rest.setInterval(ZOOM_REST_MS)
        self._sharp_rest.timeout.connect(self._sharp_timer.start)

    def set_vector_src(self, src, src_b=None):
        if src != self.vector_src or src_b != self.vector_src_b:
            self.vector_src, self.vector_src_b = src, src_b
            self._sharp_reset()
            self.update()

    def _sharp_reset(self):
        """Alle Kacheln vergessen (neue Quelle, neues Vergleichsergebnis). Dokumente werden neu geoeffnet: Ebenen
        und Dateistand gelten frisch."""
        self._sharp_tiles.clear()
        self._sharp_req, self._sharp_todo = {}, []
        self._sharp_timer.stop()
        self._sharp_rest.stop()
        self._sharp_docs = {}

    def _sharp_src(self, which):
        return self.vector_src if which == "A" else self.vector_src_b

    @staticmethod
    def _sharp_src_key(v):
        return (v["path"], v["page"], v["dpi"], tuple(v.get("hidden", ())), v.get("stamp"))

    def _sharp_active(self, kind, S):
        need = NEEDS.get(kind)
        if need is None or S < SHARP_FROM or self.float or not self.layer_on.get("zeichnung", True):
            return False
        if any(self._sharp_src(w) is None for w in need):
            return False
        return self.show_color if kind in ("A", "B") else self.res is not None

    @staticmethod
    def _sharp_grid(q, vis, ring=0):
        """Kacheln (i, j) der Stufe q, die den Bildbereich vis beruehren (ring: so viele Kacheln Rand dazu)."""
        x0, y0, x1, y1 = vis
        i0, j0 = int(x0 * q // TILE) - ring, int(y0 * q // TILE) - ring
        i1, j1 = int(math.ceil(x1 * q / TILE)) + ring, int(math.ceil(y1 * q / TILE)) + ring
        return [(i, j) for j in range(max(0, j0), j1) for i in range(max(0, i0), i1)]

    @staticmethod
    def _sharp_rect(q, i, j):
        """Bildbereich (x0, y0, x1, y1) der Kachel."""
        return i * TILE / q, j * TILE / q, (i + 1) * TILE / q, (j + 1) * TILE / q

    def _sharp_plan(self, kind, S, vis):
        """Vor dem Zeichnen: (Kacheln zum Darueberlegen, vollstaendig?) oder None. Fordert fehlende Kacheln an."""
        if not self._sharp_active(kind, S):
            return None
        q = sharp_level(S)
        need = self._sharp_grid(q, vis)
        tiles = self._sharp_tiles
        have = [(kind, q, i, j) for i, j in need if (kind, q, i, j) in tiles]
        for k in have:
            tiles.move_to_end(k)               # zuletzt gebraucht: bleibt im Zwischenspeicher
        x0, y0, x1, y1 = vis
        complete = len(have) == len(need) and all(tiles[k]["img"] is not None for k in have)
        others = []                            # andere Stufen als Notbehelf, die naechstliegende zuletzt (oben)
        if not complete:
            for k in tiles:
                if k[0] == kind and k[1] != q:
                    r = self._sharp_rect(*k[1:])
                    if r[0] < x1 and r[2] > x0 and r[1] < y1 and r[3] > y0:
                        others.append(k)
            others.sort(key=lambda k: -abs(math.log2(k[1] / q)))
        if not self._sharp_drawonly:
            self._sharp_request(kind, q, vis, need)
        return others + have, complete

    def _sharp_request(self, kind, q, vis, need):
        """Fehlende Kacheln vormerken: sichtbare von der Mitte aus, danach ein Ring Vorrat fuers Verschieben."""
        if self._sharp_req_frame != self._sharp_frame:         # neues Zeichnen: alte Wuensche verfallen
            self._sharp_req_frame = self._sharp_frame
            self._sharp_req = {}
        ci, cj = (vis[0] + vis[2]) / 2 * q / TILE - 0.5, (vis[1] + vis[3]) / 2 * q / TILE - 0.5
        seen = set(need)
        ring = [ij for ij in self._sharp_grid(q, vis, ring=1) if ij not in seen]
        order = sorted(need, key=lambda ij: (ij[0] - ci) ** 2 + (ij[1] - cj) ** 2) + ring
        self._sharp_req[kind] = [(kind, q, i, j) for i, j in order if (kind, q, i, j) not in self._sharp_tiles]
        self._sharp_todo = [k for v in self._sharp_req.values() for k in v]
        changed = q != self._sharp_q
        self._sharp_q = q
        if not self._sharp_todo:
            return
        if changed:                            # neue Zoomstufe: erst nach kurzer Ruhe rendern
            self._sharp_timer.stop()
            self._sharp_rest.start()
        elif not self._sharp_rest.isActive() and not self._sharp_timer.isActive():
            self._sharp_timer.start()

    def _sharp_paint(self, p, plan, clip=None):
        """Kacheln aus _sharp_plan ueber das normale Bild legen (nur innerhalb der Zeichnung, optional clip)."""
        if not plan or not plan[0]:
            return
        s = self.scale
        h, w = self.shape
        p.save()
        p.setClipRect(QRectF(-self.ox * s, -self.oy * s, w * s, h * s), Qt.ClipOperation.IntersectClip)
        if clip is not None:
            p.setClipRect(clip, Qt.ClipOperation.IntersectClip)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        for k in plan[0]:
            t = self._sharp_tiles.get(k)
            if t is None or t["img"] is None:
                continue
            img = t["img"]
            if self.invert:
                if t["inv"] is None:
                    t["inv"] = self._sharp_invert(k[0], t)
                img = t["inv"]
            x0, y0, x1, y1 = self._sharp_rect(*k[1:])
            p.drawImage(QRectF((x0 - self.ox) * s, (y0 - self.oy) * s, (x1 - x0) * s, (y1 - y0) * s), img)
        p.restore()

    def _sharp_invert(self, kind, t):
        if t["parts"] is not None:                                # Ueberlagerung: mit dunklem Papier neu mischen
            return self._sharp_qimage(self._sharp_mix(*t["parts"], inv=True))
        return self._sharp_qimage(invert_view(self.sharp_array(t["img"]), "A"))

    @staticmethod
    def sharp_array(img):
        """QImage (BGR888) einer Kachel als BGR-Array (Kopie)."""
        h, w = img.height(), img.width()
        a = np.frombuffer(img.constBits(), np.uint8, count=h * img.bytesPerLine()).reshape(h, img.bytesPerLine())
        return a[:, :w * 3].reshape(h, w, 3).copy()

    @staticmethod
    def _sharp_qimage(a):
        a = np.ascontiguousarray(a)
        return QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format.Format_BGR888).copy()

    # --- Rendern
    def _sharp_open(self, which):
        """Dokument, Seitenrechteck und DisplayList der Quelle (einmal je Quelle; die Seite wird nur einmal gelesen)."""
        v = self._sharp_src(which)
        key = self._sharp_src_key(v)
        d = self._sharp_docs.get(which)
        if d is None or d[0] != key:
            from pdfopen import open_doc
            doc = open_doc(v["path"])
            hide = set(v.get("hidden") or ())
            for c in doc.layer_ui_configs() or []:               # PDF-Ebenen wie beim normalen Laden
                if c.get("text") in hide and c.get("on"):
                    doc.set_layer_ui_config(c["number"], action=2)
            pg = doc[max(0, min(v["page"], doc.page_count) - 1)]
            d = self._sharp_docs[which] = (key, doc, pg.rect, pg.get_displaylist(annots=False))
        return d

    def _sharp_matrix(self, which):
        """Affine Umrechnung Seitenpixel der Quelle -> Anzeige-Bildpixel als ((a, b, c), (d, e, f))."""
        v = self._sharp_src(which)
        if v.get("T") is not None:
            return v["T"]
        ox, oy = v.get("off", (0, 0))
        return (1.0, 0.0, -ox), (0.0, 1.0, -oy)

    def _sharp_render(self, which, q, i, j):
        """Kachel (q, i, j) der Quelle "A"/"B" in Anzeige-Lage: BGR-Bild TILE x TILE, ausserhalb der Seite weiss."""
        import pymupdf
        v = self._sharp_src(which)
        _key, _doc, page_rect, dl = self._sharp_open(which)
        (a, b, c), (d, e, f) = self._sharp_matrix(which)
        k = v["dpi"] / 72.0                                       # Punkt -> Seitenpixel
        # Punkt -> Geraetepixel der Kachel: q * (T * (k * Punkt)) - Kachelursprung
        m = pymupdf.Matrix(q * k * a, q * k * d, q * k * b, q * k * e, q * c - i * TILE, q * f - j * TILE)
        out = np.full((TILE, TILE, 3), 255, np.uint8)
        clip = (pymupdf.Rect(0, 0, TILE, TILE) * ~m) & page_rect
        if clip.is_empty:
            return out
        pix = dl.get_pixmap(matrix=m, clip=clip, alpha=False, colorspace=pymupdf.csRGB)
        rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * 3]
        rgb = rgb.reshape(pix.height, pix.width, 3)
        x0, y0 = max(0, pix.x), max(0, pix.y)                    # Lage aus dem tatsaechlich gerenderten Rechteck
        x1, y1 = min(TILE, pix.x + pix.width), min(TILE, pix.y + pix.height)
        if x1 > x0 and y1 > y0:
            out[y0:y1, x0:x1] = cv2.cvtColor(rgb[y0 - pix.y:y1 - pix.y, x0 - pix.x:x1 - pix.x], cv2.COLOR_RGB2BGR)
        return out

    def _sharp_overlay(self, kind, q, i, j):
        """Ueberlagerungs-Kachel: (Deckung, Farbcode, Papiercode, Zonenfarbe) je Geraetepixel, oder None (ausserhalb
        der Zeichnung oder nicht deckungsgleich mit dem Ergebnis: dort bleibt das normale Bild)."""
        h, w = self.shape
        rx0, ry0, rx1, ry1 = self._sharp_rect(q, i, j)
        X0, Y0 = max(0, int(rx0) - 1), max(0, int(ry0) - 1)
        X1, Y1 = min(w, int(math.ceil(rx1)) + 1), min(h, int(math.ceil(ry1)) + 1)
        if X1 <= X0 or Y1 <= Y0:
            return None
        ref = self._layer(kind, 0, Y0, Y1, X0, X1)               # Vergleichsbild in Bildaufloesung
        code = _color_codes(ref)
        near = cv2.dilate(code, np.ones((3, 3), np.uint8))       # Kantenpixel der scharfen Linie: Farbe vom Nachbarn
        cls = np.where(code > 0, code, near)
        paper = ((code == 0) & (ref != 255).any(axis=2)).astype(np.uint8)   # Zonenfarbe statt weiss
        tint = ref[paper > 0]
        tint = tuple(int(x) for x in tint[0]) if len(tint) else (255, 255, 255)
        u = (np.arange(TILE) + 0.5) / q
        ix = np.clip(np.floor(rx0 + u).astype(int), X0, X1 - 1) - X0
        iy = np.clip(np.floor(ry0 + u).astype(int), Y0, Y1 - 1) - Y0
        cls, paper = cls[np.ix_(iy, ix)], paper[np.ix_(iy, ix)]
        need = NEEDS[kind]
        dark = {s: 255 - self._sharp_render(s, q, i, j).min(axis=2) for s in need}
        if need == "AB":                                          # rot aus A, blau aus B, grau/gruen aus beiden
            alpha = np.where(cls == 3, dark["A"], np.where(cls == 4, dark["B"], np.maximum(dark["A"], dark["B"])))
        else:
            alpha = dark[need]
        alpha = np.where(cls > 0, alpha, 0).astype(np.uint8)
        # Deckt die scharfe Linie alle Linien des Ergebnisses? Der Vergleich darf B je Kachel etwas verschieben
        # (dann liegt "nur B" anders als in der Datei) - solche Stellen zeigen das normale Bild, nichts faellt weg.
        n = max(1, int(round(TILE / q)))
        ink = cv2.dilate((cv2.resize(alpha, (n, n), interpolation=cv2.INTER_AREA) > 24).astype(np.uint8),
                         np.ones((3, 3), np.uint8)) > 0
        fx, fy = int(rx0) - X0, int(ry0) - Y0
        ref_ink = code[fy:fy + n, fx:fx + n] > 0
        lost = ref_ink & ~ink[:ref_ink.shape[0], :ref_ink.shape[1]]
        if int(lost.sum()) > max(6, 0.03 * int(ref_ink.sum())):
            return None
        return alpha, cls, paper, tint

    @staticmethod
    def _sharp_mix(alpha, cls, paper, tint, inv=False):
        col = (_CODE_COL_INV if inv else _CODE_COL)[cls].astype(np.float32)
        bg = np.where(paper[..., None] > 0, np.array(tint, np.float32),
                      _CODE_COL_INV[0] if inv else _CODE_COL[0]).astype(np.float32)
        a = alpha[..., None].astype(np.float32) / 255
        return (bg + (col - bg) * a + 0.5).astype(np.uint8)

    def _sharp_make(self, k):
        """Eine Kachel erzeugen: dict(img, inv, parts); img None = nichts zu zeigen."""
        kind, q, i, j = k
        if kind in ("A", "B"):
            return dict(img=self._sharp_qimage(self._sharp_render(kind, q, i, j)), inv=None, parts=None)
        parts = self._sharp_overlay(kind, q, i, j)
        if parts is None:
            return dict(img=None, inv=None, parts=None)
        return dict(img=self._sharp_qimage(self._sharp_mix(*parts)), inv=None, parts=parts)

    def _sharp_work(self):
        """Ein Takt: fehlende Kacheln rendern, bis BUDGET verbraucht ist, dann zeichnen und weitermachen."""
        t0 = time.perf_counter()
        did = False
        while self._sharp_todo and time.perf_counter() - t0 < BUDGET:
            k = self._sharp_todo.pop(0)
            if k in self._sharp_tiles or not self._sharp_active(k[0], SHARP_FROM):
                continue
            try:
                self._sharp_tiles[k] = self._sharp_make(k)
            except Exception:                                     # noqa: BLE001 - nur Anzeige: dann eben unscharf
                log.exception("Scharfes Nachrendern")
                self.vector_src = self.vector_src_b = None
                self._sharp_reset()
                self.update()
                return
            did = True
        self._sharp_trim()
        if did:
            self.update()
        if self._sharp_todo:
            self._sharp_timer.start()

    def _sharp_trim(self):
        """Am laengsten nicht gebrauchte Kacheln vergessen (mindestens CACHE_MIN, sonst gut zwei Bildschirme)."""
        dpr = max(1.0, self.devicePixelRatioF())
        screen = (QWidget.width(self) * dpr / TILE + 2) * (QWidget.height(self) * dpr / TILE + 2)
        keep = max(CACHE_MIN, int(2.5 * screen))
        while len(self._sharp_tiles) > keep:
            self._sharp_tiles.popitem(last=False)
