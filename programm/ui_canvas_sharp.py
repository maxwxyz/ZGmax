"""Zeichenflaeche: PDF beim starken Hineinzoomen scharf zeigen. Teil von Canvas.

Die Zeichnung liegt als Bild in der eingestellten Aufloesung vor (Vergleichen, Messen und Markieren arbeiten darauf).
Ist sie sehr gross gezoomt, wuerde jedes Bildpixel nur vergroessert. Stammt die Zeichnung aus einer PDF/SVG und wird
sie unveraendert gezeigt (Ansicht Alt bzw. Einzelansicht, Original-Farben, ohne Bearbeitung und Linienfilter), rendert
diese Erweiterung den sichtbaren Ausschnitt direkt aus der Datei in Bildschirmaufloesung und legt ihn darueber. Am
Vergleich und an den Koordinaten aendert das nichts.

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


def sharp_level(S):
    """Zoomstufe (Geraetepixel je Bildpixel), in der fuer die Vergroesserung S gerendert wird: naechste Stufe >= S."""
    return 2.0 ** (math.ceil(LEVELS * math.log2(S) - 0.02) / LEVELS)


class CanvasSharpMixin:
    """Wird in Canvas eingemischt. vector_src setzt das Hauptfenster: dict(path, page, dpi, off=(x, y), hidden=(),
    stamp=(mtime, Groesse)) oder None (kein scharfes Nachrendern)."""

    def _sharp_init(self):
        self.vector_src = None
        self._sharp_tiles = OrderedDict()      # (Stufe, i, j) -> dict(rect=(x0, y0, x1, y1) Bildpixel, img, inv)
        self._sharp_doc = None                 # (Schluessel, Dokument, Seitenrechteck, DisplayList)
        self._sharp_todo = []                  # fehlende Kacheln, wichtigste zuerst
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

    def set_vector_src(self, src):
        if src != self.vector_src:
            self.vector_src = src
            self._sharp_reset()
            self.update()

    def _sharp_reset(self):
        self._sharp_tiles.clear()
        self._sharp_todo = []
        self._sharp_timer.stop()
        self._sharp_rest.stop()
        self._sharp_doc = None                 # Dokument neu oeffnen: Ebenen und Dateistand gelten frisch

    def _sharp_key(self):
        v = self.vector_src
        return (v["path"], v["page"], v["dpi"], tuple(v.get("off", (0, 0))), tuple(v.get("hidden", ())),
                v.get("stamp")) if v else None

    def _sharp_active(self, m, S):
        return (self.vector_src is not None and m == "A" and self.show_color and S >= SHARP_FROM
                and self.layer_on.get("zeichnung", True) and not self.float)

    def _sharp_grid(self, q, vis, ring=0):
        """Kacheln (i, j) der Stufe q, die den Bildbereich vis beruehren (ring: so viele Kacheln Rand dazu)."""
        ox, oy = self.vector_src.get("off", (0, 0))
        x0, y0, x1, y1 = vis
        i0, j0 = int((x0 + ox) * q // TILE) - ring, int((y0 + oy) * q // TILE) - ring
        i1, j1 = int(math.ceil((x1 + ox) * q / TILE)) + ring, int(math.ceil((y1 + oy) * q / TILE)) + ring
        return [(i, j) for j in range(max(0, j0), j1) for i in range(max(0, i0), i1)]

    def _sharp_plan(self, m, S, vis):
        """Vor dem Zeichnen: (Kacheln zum Darueberlegen, vollstaendig?) oder None. Fordert fehlende Kacheln an."""
        if not self._sharp_active(m, S):
            return None
        q = sharp_level(S)
        need = self._sharp_grid(q, vis)
        tiles = self._sharp_tiles
        have = [(q, i, j) for i, j in need if (q, i, j) in tiles]
        for k in have:
            tiles.move_to_end(k)               # zuletzt gebraucht: bleibt im Zwischenspeicher
        x0, y0, x1, y1 = vis
        others = []                            # andere Stufen als Notbehelf, die naechstliegende zuletzt (oben)
        for k, t in tiles.items():
            if k[0] != q and t["img"] is not None:
                r = t["rect"]
                if r[0] < x1 and r[2] > x0 and r[1] < y1 and r[3] > y0:
                    others.append(k)
        others.sort(key=lambda k: -abs(math.log2(k[0] / q)))
        complete = len(have) == len(need)
        if not self._sharp_drawonly:
            self._sharp_request(q, vis, need)
        return (have if complete else others + have), complete

    def _sharp_request(self, q, vis, need):
        """Fehlende Kacheln vormerken: sichtbare von der Mitte aus, danach ein Ring Vorrat fuers Verschieben."""
        cx, cy = (vis[0] + vis[2]) / 2, (vis[1] + vis[3]) / 2
        ox, oy = self.vector_src.get("off", (0, 0))
        ci, cj = (cx + ox) * q / TILE - 0.5, (cy + oy) * q / TILE - 0.5
        seen = set(need)
        ring = [ij for ij in self._sharp_grid(q, vis, ring=1) if ij not in seen]
        order = sorted(need, key=lambda ij: (ij[0] - ci) ** 2 + (ij[1] - cj) ** 2) + ring
        todo = [(q, i, j) for i, j in order if (q, i, j) not in self._sharp_tiles]
        changed = q != self._sharp_q
        self._sharp_q = q
        self._sharp_todo = todo
        if not todo:
            return
        if changed:                            # neue Zoomstufe: erst nach kurzer Ruhe rendern
            self._sharp_timer.stop()
            self._sharp_rest.start()
        elif not self._sharp_rest.isActive() and not self._sharp_timer.isActive():
            self._sharp_timer.start()

    def _sharp_paint(self, p, plan):
        """Kacheln aus _sharp_plan ueber das normale Bild legen."""
        if not plan or not plan[0]:
            return
        s = self.scale
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        for k in plan[0]:
            t = self._sharp_tiles.get(k)
            if t is None or t["img"] is None:
                continue
            img = t["img"]
            if self.invert:
                if t["inv"] is None:
                    t["inv"] = self._sharp_qimage(invert_view(self.sharp_array(t["img"]), "A"))
                img = t["inv"]
            x0, y0, x1, y1 = t["rect"]
            p.drawImage(QRectF((x0 - self.ox) * s, (y0 - self.oy) * s, (x1 - x0) * s, (y1 - y0) * s), img)
        p.restore()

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

    def _sharp_open(self):
        """Dokument, Seitenrechteck und DisplayList der Seite (einmal je Quelle; die Seite wird so nur einmal gelesen)."""
        key = self._sharp_key()
        if self._sharp_doc is None or self._sharp_doc[0] != key:
            from pdfopen import open_doc
            v = self.vector_src
            doc = open_doc(v["path"])
            hide = set(v.get("hidden") or ())
            for c in doc.layer_ui_configs() or []:               # PDF-Ebenen wie beim normalen Laden
                if c.get("text") in hide and c.get("on"):
                    doc.set_layer_ui_config(c["number"], action=2)
            pg = doc[max(0, min(v["page"], doc.page_count) - 1)]
            self._sharp_doc = (key, doc, pg.rect, pg.get_displaylist(annots=False))
        return self._sharp_doc

    def _sharp_render_tile(self, k):
        """Eine Kachel rendern: dict(rect, img, inv); img None = ausserhalb der Seite, inv entsteht erst bei Bedarf."""
        import pymupdf
        q, i, j = k
        v = self.vector_src
        _key, _doc, page_rect, dl = self._sharp_open()
        z = q * v["dpi"] / 72.0                                   # Geraetepixel je Punkt
        clip = pymupdf.Rect(i * TILE / z, j * TILE / z, (i + 1) * TILE / z, (j + 1) * TILE / z) & page_rect
        if clip.is_empty:
            return dict(rect=(0, 0, 0, 0), img=None, inv=None)
        pix = dl.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=clip, alpha=False, colorspace=pymupdf.csRGB)
        rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * 3]
        bgr = cv2.cvtColor(rgb.reshape(pix.height, pix.width, 3), cv2.COLOR_RGB2BGR)
        ox, oy = v.get("off", (0, 0))
        # Lage aus dem tatsaechlich gerenderten Pixelrechteck (gerundet), nicht aus dem Wunschrechteck
        rect = (pix.x / q - ox, pix.y / q - oy, (pix.x + pix.width) / q - ox, (pix.y + pix.height) / q - oy)
        return dict(rect=rect, img=self._sharp_qimage(bgr), inv=None)

    def _sharp_work(self):
        """Ein Takt: fehlende Kacheln rendern, bis BUDGET verbraucht ist, dann zeichnen und weitermachen."""
        if self.vector_src is None:
            return
        t0 = time.perf_counter()
        did = False
        while self._sharp_todo and time.perf_counter() - t0 < BUDGET:
            k = self._sharp_todo.pop(0)
            if k in self._sharp_tiles:
                continue
            try:
                self._sharp_tiles[k] = self._sharp_render_tile(k)
            except Exception:                                     # noqa: BLE001 - nur Anzeige: dann eben unscharf
                log.exception("Scharfes Nachrendern")
                self.vector_src = None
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
