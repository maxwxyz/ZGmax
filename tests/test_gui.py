"""Oberflaeche ohne Bildschirm (offscreen): Laden, Vergleichen, Exportieren, Projekt, Farbschema."""
import json
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton  # noqa: E402


@pytest.fixture(scope="session")
def app():
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    return a


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    import drawing_viewer as vw
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: pytest.fail(f"Fehlermeldung: {a[2:]}"))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Discard)
    vw.apply_theme(app, "light")
    w = vw.MainWindow()
    w.show()
    yield w
    cleanup_windows(app)


def cleanup_windows(app):
    """Nach jedem Test alles abbauen: laufende Jobs beenden, Fenster und Dialoge schliessen und wirklich loeschen.
    Sonst bleiben je Test ~40 versteckte Fenster liegen und jedes neue Theme/Fenster wird langsamer."""
    from PySide6.QtCore import QCoreApplication, QEvent
    import drawing_viewer as vw
    for tw in app.topLevelWidgets():
        for job in list(getattr(tw, "jobs", []) or []) + list(getattr(tw, "_bg", []) or []):
            job.cancelled = True
            job.wait(15000)
        if hasattr(tw, "_dirty"):
            tw._dirty = False
    for tw in app.topLevelWidgets():
        tw.close()
        tw.deleteLater()
    vw.WINDOWS.clear()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def wait(app, cond, timeout=60):
    t = time.time()
    while not cond():
        app.processEvents()
        time.sleep(0.01)
        if time.time() - t > timeout:
            raise TimeoutError("Zeitueberschreitung")


def load_project(path):
    """Projektdaten lesen (Container oder JSON)."""
    from ui_project import read_project
    return read_project(path)[0]


def compare(app, w, pa, pb):
    w._set_file("A", pa, compute=False)
    w._set_file("B", pb)
    wait(app, lambda: w.payload is not None and not w.running)


def test_compare_and_exports(app, win, pair, tmp_path):
    compare(app, win, *pair)
    assert win.payload["res"].oa.any()
    win.find_regs()
    wait(app, lambda: not win.running)
    assert len(win.payload["regs"]) >= 2
    for name, fn in (("e.png", win.export_image), ("e.csv", win.export_csv), ("e.pdf", win.export_pdf)):
        out = str(tmp_path / name)
        win._save_dialog = lambda *a, out=out: out
        fn()
        wait(app, lambda: not win.running)
        assert os.path.getsize(out) > 100, name


def test_project_roundtrip(app, win, pair, tmp_path):
    compare(app, win, *pair)
    win._ann_created(dict(type="text", x=100, y=100, x2=100, y2=100, text="Hallo", nr=0, color="#e11d48", size=2.0))
    win.zones.append((10, 10, 50, 50))
    path = str(tmp_path / "p.zgmax")
    win._save_dialog = lambda *a: path
    assert win.project_save(True)
    data = load_project(path)
    assert data["format"] == "zgmax" and data["annotations"][0]["text"] == "Hallo"
    import drawing_viewer as vw
    win.project_open(path)                                   # schon etwas offen: Projekt im eigenen Fenster
    other = vw.WINDOWS[-1]
    assert other is not win
    wait(app, lambda: not other.running)
    assert other.anns and other.anns[0]["text"] == "Hallo"
    assert other.zones == [(10, 10, 50, 50)]
    other._dirty = False
    other.close()


def test_theme_switch(app, win):
    import drawing_viewer as vw
    for mode in ("dark", "light"):
        win.set_theme(mode)
        assert vw.THEME["canvas"] == vw.THEMES[mode]["canvas"]
        win.grab()


def test_view_only_single_file(app, win, pair):
    win._set_file("A", pair[0])
    wait(app, lambda: win.payload is not None and not win.running)
    assert win.view_only and win.canvas.mode == "A"
    assert win.stack.currentWidget() is win.work
    win.canvas.zoom_step(3.0)
    assert win.canvas.overview_rect() is not None          # hineingezoomt -> Uebersicht sichtbar
    win.grab()


def test_move_region_undo_and_save(app, win, tmp_path, monkeypatch):
    import cv2
    import numpy as np
    img = np.full((600, 800), 255, np.uint8)
    cv2.rectangle(img, (100, 100), (200, 180), 0, 4)          # Kasten, der verschoben wird
    p = tmp_path / "blatt.png"
    cv2.imwrite(str(p), img)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    assert win.view_only and win.act_move_sel.isEnabled()
    win.start_move_region()
    win.chk_float_lines.setChecked(True)
    win._sel_move(90, 90, 120, 100)
    assert win.canvas.float is not None and win.btn_float_ok.isEnabled()
    win.canvas.float["dx"], win.canvas.float["dy"] = 300, 200
    win._float_done(True)
    g = win.cache["g_" + str(p)]
    assert g[100:181, 100:201].min() > 200                    # alte Stelle leer (Papier)
    assert g[300:381, 400:501].min() < 50                     # Kasten an der neuen Stelle
    assert win.payload["res"].a[300:381, 400:501].max() > 0   # Linienmaske nachgezogen
    assert win.drawing_edited() and win.act_save_drawing.isEnabled()
    win.undo()
    assert g[100:181, 100:201].min() < 50 and g[300:381, 400:501].min() > 200
    win.redo()
    assert g[300:381, 400:501].min() < 50
    out = tmp_path / "neu.png"
    win._save_dialog = lambda *a: str(out)
    assert win.save_drawing() and cv2.imread(str(out), 0)[300:381, 400:501].min() < 50
    assert not win.drawing_edited()


def test_copy_selection_geometry(app, win, pair, monkeypatch):
    import ui_edit
    seen = {}

    def fake_exec(dlg):
        for mode in ("all", "lines", "geometry"):
            dlg.cb_mode.setCurrentIndex(dlg.cb_mode.findData(mode))
            seen[mode] = dlg.result.copy()
        dlg._copy()
        return 1
    monkeypatch.setattr(ui_edit.CopyDialog, "exec", fake_exec)
    compare(app, win, *pair)
    win.seg_buttons["B"].click()
    win.start_copy_selection()
    assert win.canvas.tool == "copysel"
    win._sel_copy(50, 50, 400, 300)
    assert seen["all"].shape == (300, 400, 4) and seen["all"][..., 3].min() == 255
    assert seen["lines"][..., 3].min() == 0                   # Hintergrund durchsichtig
    assert QApplication.clipboard().mimeData().hasImage()
    assert win.canvas.tool == "hand"
    QApplication.clipboard().clear()                         # offscreen: Zwischenablage nicht ueber das Ende halten


def test_side_by_side_and_navigation(app, win, pair):
    compare(app, win, *pair)
    win._set_mode("Y")
    assert win.canvas.width() == win.canvas.rect().width() // 2
    win.grab()
    s0 = win.canvas.scale
    win.canvas.zoom_step(2.0)
    assert win.canvas.scale == pytest.approx(2 * s0)
    win._set_mode("D")
    win._set_tool("zoom")
    win.canvas.zoomBoxDone.emit()
    assert win.canvas.tool == "zoom"                        # Zoom-Werkzeug bleibt aktiv (wie frueher)
    win.canvas.escapePressed.emit()
    assert win.canvas.tool == "hand"


def test_review_flow_and_project(app, win, pair, tmp_path):
    import diffreport as rep
    compare(app, win, *pair)
    win.review_step(1)                                      # sucht zuerst die Aenderungen
    wait(app, lambda: not win.running)
    win.review_step(1)
    first = win.canvas.selected
    assert first is not None
    win.review_set("ok")
    assert rep.reg_status(win._reg(first)) == "ok" and win.canvas.selected != first
    win.review_set("abgelehnt")
    path = str(tmp_path / "p.zgmax")
    win._save_dialog = lambda *a: path
    assert win.project_save(True)
    win.project_open(path)
    wait(app, lambda: win.payload is not None and not win.running)
    st = sorted(rep.reg_status(r) for r in win.payload["regs"])
    assert "ok" in st and "abgelehnt" in st
    csv = str(tmp_path / "l.csv")
    rep.write_csv(csv, win.payload["regs"])
    assert "gepr" in open(csv, encoding="utf-8-sig").read()


def test_cancel(app, win, pair):
    compare(app, win, *pair)
    win.s_tol.set_silent(3)
    win.start_compute()
    win.cancel_job()
    wait(app, lambda: not win.running)
    assert win.payload is not None                         # altes Ergebnis bleibt


def test_auto_params(app, win, pair):
    compare(app, win, *pair)
    win.auto_params()
    wait(app, lambda: not win.running and win.banner.isVisible() and "Automatisch" in win.banner.lbl.text())
    wait(app, lambda: not win.running)
    assert 1 <= win.s_tol.value() <= 6


def test_annotations_exports(app, win, pair, tmp_path):
    import pymupdf
    compare(app, win, *pair)
    for t in ("cloud", "highlight", "arrow", "rect"):
        win._ann_created(dict(type=t, x=100, y=100, x2=400, y2=300, text="", nr=0, color="#e11d48", size=2.0))
    win._ann_created(dict(type="number", x=500, y=500, x2=500, y2=500, text="", nr=1, color="#e11d48", size=2.0))
    win._ann_created(dict(type="text", x=600, y=600, x2=600, y2=600, text="Hallo", nr=0, color="#e11d48", size=2.0))
    win.act_clouds.setChecked(True)
    win.find_regs()
    wait(app, lambda: not win.running)
    out = str(tmp_path / "a.pdf")
    win._save_dialog = lambda *a: out
    win.export_annotated_pdf()
    wait(app, lambda: not win.running)
    with pymupdf.open(out) as d:
        kinds = {a.type[1] for a in d[0].annots()}
    assert {"Square", "Line", "FreeText", "Circle"} <= kinds
    img = win.export_render("D", True)
    assert img.shape[0] > 100


def test_multi_select_and_delete(app, win, pair):
    compare(app, win, *pair)
    for k in range(4):
        win._ann_created(dict(type="rect", x=100 + 300 * k, y=100, x2=300 + 300 * k, y2=250, text="", nr=0,
                              color="#e11d48", size=2.0))
    c = win.canvas
    c._set_multi({0, 2})                                     # wie Strg+Klick auf zwei Rahmen
    assert {it.text() for it in win.list_anns.selectedItems()} and len(win.list_anns.selectedItems()) == 2
    win.s_asize.setValue(5.0)                                # Groesse gilt fuer beide
    assert win.anns[0]["size"] == 5.0 and win.anns[2]["size"] == 5.0 and win.anns[1]["size"] == 2.0
    win._ann_delete()
    assert len(win.anns) == 2 and [a["x"] for a in win.anns] == [400, 1000]
    win.list_anns.selectAll()                                # Auswahl in der Liste, Entf
    assert c.selected_anns() == {0, 1}
    win.list_anns.setFocus()
    win._ann_delete()
    assert win.anns == []
    win.undo()
    assert len(win.anns) == 2


def test_annotated_pdf_only_shown_changes(app, win, pair, tmp_path):
    import pymupdf
    compare(app, win, *pair)
    out = str(tmp_path / "a.pdf")
    win._save_dialog = lambda *a: out
    win.export_annotated_pdf()                               # ohne Suche: keine Aenderungen, keine Suche
    wait(app, lambda: not win.running)
    assert win.payload["regs_done"] is False
    with pymupdf.open(out) as d:
        assert len(list(d[0].annots())) == 0
    win.find_regs()
    wait(app, lambda: not win.running)
    n_all = len(win._shown_regs())
    win.cb_filter.setCurrentIndex(win.cb_filter.findData("neu"))
    shown = len(win._shown_regs())
    assert 0 < shown < n_all
    win.export_annotated_pdf()
    wait(app, lambda: not win.running)
    with pymupdf.open(out) as d:
        assert len(list(d[0].annots())) == shown


def test_left_panel_never_clips(app, win):
    win.act_left.setChecked(True)
    win.act_expert.setChecked(True)
    for _ in range(5):
        app.processEvents()
    from ui_widgets import PanelScroll
    sc = win.left.findChild(PanelScroll)
    assert win.left.minimumSizeHint().width() >= sc.widget().minimumSizeHint().width()
    assert win.chk_expert.isChecked()
    win.chk_expert.setChecked(False)
    assert not win.act_expert.isChecked()


def test_drawing_tools_vector(app, win, pair, tmp_path):
    import pymupdf
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    compare(app, win, *pair)
    c = win.canvas
    win._set_tool("pen")                                     # Freihand mit der Maus
    QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
    for x in range(205, 400, 5):
        QTest.mouseMove(c, QPoint(x, 200 + (x % 40)))
    QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=QPoint(400, 230))
    assert win.anns[-1]["type"] == "pen" and len(win.anns[-1]["pts"]) >= 3
    assert c.tool == "pen"                                   # Stift bleibt aktiv
    win._set_tool("polygon")
    for pt in ((500, 300), (600, 300), (560, 380)):
        QTest.mouseClick(c, Qt.MouseButton.LeftButton, pos=QPoint(*pt))
    QTest.keyClick(c, Qt.Key.Key_Return)
    assert win.anns[-1]["type"] == "polygon" and len(win.anns[-1]["pts"]) == 3
    win._ann_created(dict(type="ellipse", x=100, y=500, x2=300, y2=600, text="", nr=0, color="#2563eb", size=2.0))
    a = win.anns[-1]
    ix, iy = 300, 550                                        # rechter Rand der Ellipse
    assert c.hit_ann(ix, iy) == len(win.anns) - 1
    pen = win.anns[0]
    x0 = pen["x"]
    win.canvas.ann_selected = 0                              # Freihand an der Ecke skalieren
    from ui_canvas import apply_handle
    apply_handle(c.shape, pen, "br", pen["x2"] + 100, pen["y2"] + 50)
    assert abs(pen["x"] - x0) < 1e-6 and pen["x2"] > x0 + 100
    win.grab()
    out = str(tmp_path / "a.pdf")
    win._save_dialog = lambda *a: out
    win.export_annotated_pdf()
    wait(app, lambda: not win.running)
    with pymupdf.open(out) as d:
        kinds = {an.type[1] for an in d[0].annots()}
    assert {"Ink", "Polygon", "Circle"} <= kinds
    img = win.export_render("D", True)
    assert img.shape[0] > 100


def test_paste_image_text_and_markups(app, win, pair, tmp_path):
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtCore import QMimeData
    cb = QApplication.clipboard()
    img = QImage(120, 80, QImage.Format.Format_ARGB32)
    img.fill(QColor("#3366cc"))
    cb.setImage(img)
    win.paste()                                              # nichts offen: Bild wird als Zeichnung geoeffnet
    wait(app, lambda: win.payload is not None and not win.running)
    assert win.view_only and win.payload["res"].a.shape == (80, 120)
    win.close_document()
    compare(app, win, *pair)
    cb.setImage(img)
    win.paste()
    a = win.anns[-1]
    assert a["type"] == "image" and a["x2"] > a["x"] and win.canvas.selected_anns() == {len(win.anns) - 1}
    md = QMimeData()
    md.setText("Bitte prüfen")
    cb.setMimeData(md)
    win.paste()
    assert win.anns[-1]["type"] == "text" and win.anns[-1]["text"] == "Bitte prüfen"
    win.canvas._set_multi({0, 1})                            # Markierungen kopieren und einfuegen
    win.copy_result()
    win.paste()
    assert len(win.anns) == 4 and win.anns[2]["type"] == "image"
    img_out = win.export_render("D", True)
    assert img_out.shape[0] > 100
    cb.clear()


def test_inline_text_box_and_keep_tool(app, win, pair):
    import diffreport as rep
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    compare(app, win, *pair)
    c = win.canvas
    win.chk_keep_tool.setChecked(False)
    win._set_tool("text")
    QTest.mouseClick(c, Qt.MouseButton.LeftButton, pos=QPoint(300, 300))   # Klick: Text direkt im Bild
    ed = c.inline_editor
    assert ed is not None and ed.isVisible()
    QTest.keyClicks(ed, "Hallo Welt")
    QTest.keyClick(ed, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert c.inline_editor is None and win.anns[-1]["text"] == "Hallo Welt" and "w" not in win.anns[-1]
    assert c.tool == "hand"
    win._set_tool("text")                                    # Ziehen: Textfeld mit Umbruch
    QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=QPoint(200, 400))
    QTest.mouseMove(c, QPoint(330, 430))
    QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=QPoint(330, 430))
    ed = c.inline_editor
    assert ed is not None and ed.a.get("w")
    QTest.keyClicks(ed, "ein ziemlich langer Hinweistext, der umbrochen werden muss")
    QTest.keyClick(ed, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    box = win.anns[-1]
    th = rep.ann_text_h(c.shape, box["size"])
    assert len(rep.ann_lines(box, th)) > 1
    i = len(win.anns) - 1
    win._ann_edit(i)                                         # bestehenden Text im Bild aendern, Esc = verwerfen
    QTest.keyClicks(c.inline_editor, "XYZ")
    QTest.keyClick(c.inline_editor, Qt.Key.Key_Escape)
    assert "XYZ" not in win.anns[i]["text"]
    win.chk_keep_tool.setChecked(True)                       # Werkzeug behalten: mehrere Pfeile nacheinander
    win._set_tool("arrow")
    for y in (500, 560):
        QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=QPoint(100, y))
        QTest.mouseMove(c, QPoint(200, y + 20))
        QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=QPoint(200, y + 20))
    assert [a["type"] for a in win.anns[-2:]] == ["arrow", "arrow"] and c.tool == "arrow"
    win.chk_keep_tool.setChecked(False)


def test_area_selection(app, win, tmp_path):
    import cv2
    import numpy as np
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    img = np.full((600, 800), 255, np.uint8)
    cv2.rectangle(img, (100, 100), (200, 180), 0, 4)
    cv2.rectangle(img, (500, 100), (600, 180), 0, 4)
    p = tmp_path / "blatt.png"
    cv2.imwrite(str(p), img)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    win._ann_created(dict(type="rect", x=120, y=120, x2=180, y2=160, text="", nr=0, color="#e11d48", size=2.0))
    win._ann_created(dict(type="text", x=700, y=500, x2=700, y2=500, text="weit weg", nr=0, color="#e11d48", size=2.0))
    c = win.canvas
    win.start_area()
    assert c.tool == "area"
    c.sel_rects = [(90, 90, 210, 190)]
    win._area_changed()
    c.sel_rects.append((490, 90, 610, 190))                  # zweiter Rahmen (Umschalt)
    win._area_changed()
    assert c.selected_anns() == {0} and win.area_buttons["copy"].isVisible()
    win.chk_float_lines.setChecked(False)
    win._area_move_started()                                 # beide Rahmen samt Markierung 50 px nach unten
    c.anns[0]["y"] += 50
    c.anns[0]["y2"] += 50
    c.sel_rects = [(r[0], r[1] + 50, r[2], r[3] + 50) for r in c.sel_rects]
    win._area_moved(0, 50)
    g = win.cache["g_" + str(p)]
    assert g[150:231, 100:201].min() < 50 and g[150:231, 500:601].min() < 50
    assert g[100:140, 100:201].min() > 200                   # alte Stelle leer
    assert win.anns[0]["y"] == 170
    win.area_copy()
    md = QApplication.clipboard().mimeData()
    assert md.hasImage() and md.hasFormat("application/x-zgmax-region")
    win.area_delete()                                        # Entf: Markierung in der Auswahl weg, Zeichnung bleibt
    assert [a["text"] for a in win.anns] == ["weit weg"]
    win.paste()                                              # Bild + Markierung wieder eingefuegt
    assert [a["type"] for a in win.anns][-2:] == ["image", "rect"]
    win.undo()
    win.undo()
    assert len(win.anns) == 2
    QApplication.clipboard().clear()


def test_layers_and_svg_pdf_export(app, win, pair, tmp_path):
    import pymupdf
    compare(app, win, *pair)
    win._ann_created(dict(type="rect", x=100, y=100, x2=300, y2=200, text="", nr=0, color="#e11d48", size=2.0))
    win._ann_created(dict(type="measure", kind="dist", pts=[[100, 400], [500, 400]], x=100, y=400, x2=500, y2=400,
                          text="", nr=0, color="#2563eb", size=2.0))
    win.find_regs()
    wait(app, lambda: not win.running)
    win.act_layers.setChecked(True)
    assert win.tabs.isTabVisible(win.tabs.indexOf(win.tab_layers))
    out = str(tmp_path / "a.pdf")
    win._save_dialog = lambda *a: out
    win.export_annotated_pdf()
    wait(app, lambda: not win.running)
    with pymupdf.open(out) as d:
        names = {v["name"] for v in d.get_ocgs().values()}
    assert {"Zeichnung", "Änderungen", "Markierungen", "Maße"} <= names
    win.layer_checks["masse"].setChecked(False)              # Masse ausblenden: nicht mehr im Bild/Export
    assert not win.canvas.layer_on["masse"]
    assert [a["type"] for a in win._export_anns()] == ["rect"]
    assert win.canvas.hit_ann(300, 400) is None              # ausgeblendet: nicht anklickbar
    win.layer_locks["markierungen"].setChecked(True)
    assert win.canvas.hit_ann(100, 150) is None              # gesperrt: nicht anklickbar
    svg = str(tmp_path / "a.svg")
    win.export_svg(path=svg)
    txt = open(svg, encoding="utf-8").read()
    assert 'inkscape:label="Zeichnung"' in txt and 'inkscape:label="Markierungen"' in txt and "Maße" not in txt
    import xml.dom.minidom
    xml.dom.minidom.parse(svg)                               # gueltiges XML
    win.act_layers.setChecked(False)


def test_sheet_crop_rotate_adjust_size(app, win, tmp_path, monkeypatch):
    import cv2
    import numpy as np
    import ui_edit
    img = np.full((400, 600), 230, np.uint8)
    cv2.rectangle(img, (100, 100), (200, 180), 40, 4)
    p = tmp_path / "blatt.png"
    cv2.imwrite(str(p), img)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    win._ann_created(dict(type="rect", x=110, y=110, x2=190, y2=170, text="", nr=0, color="#e11d48", size=2.0))
    win.start_area()
    win.canvas.sel_rects = [(50, 50, 350, 250)]
    win._area_changed()
    win.sheet_crop()
    wait(app, lambda: not win.running)
    assert win.payload["res"].a.shape == (200, 300) and win.anns[0]["x"] == 60
    win.sheet_rotate(1)                                      # 90 Grad im Uhrzeigersinn
    wait(app, lambda: not win.running)
    assert win.payload["res"].a.shape == (300, 200)
    a = win.anns[0]
    assert (a["x"], a["y"]) == (200 - 120, 60)               # (x, y) -> (h - y, x)
    monkeypatch.setattr(ui_edit.AdjustDialog, "exec", lambda d: (d.s_b.setValue(20), d.s_c.setValue(150), 1)[-1])
    win.sheet_adjust()
    wait(app, lambda: not win.running)
    assert win.cache["g_" + str(p)].max() == 255            # Papier heller
    monkeypatch.setattr(ui_edit.ImageSizeDialog, "exec", lambda d: (d.sp_dpi.setValue(d.dpi0 * 2), 1)[-1])
    dpi0 = win.dpi_value()
    win.sheet_size()
    wait(app, lambda: not win.running)
    assert win.payload["res"].a.shape == (600, 400) and win.dpi_value() == dpi0 * 2
    for _ in range(4):
        win.undo()
        wait(app, lambda: not win.running)
    assert win.payload["res"].a.shape == (400, 600) and win.anns[0]["x"] == 110 and win.dpi_value() == dpi0



def _scan_drawing():
    import cv2
    import numpy as np
    W, H = 1200, 850
    img = np.full((H, W), 255, np.uint8)
    cv2.rectangle(img, (40, 40), (W - 40, H - 40), 0, 3)
    cv2.rectangle(img, (W - 400, H - 180), (W - 40, H - 40), 0, 2)
    for i in range(6):
        cv2.line(img, (90, 110 + 90 * i), (760, 110 + 90 * i), 0, 2)
    cv2.circle(img, (950, 330), 110, 0, 2)
    return img


def test_scan_functions():
    """Hintergrund ausgleichen, Schraeglage erkennen, Blatt im Foto finden und entzerren."""
    import cv2
    import numpy as np
    import diffedit as de
    img = _scan_drawing()
    H, W = img.shape
    rot, fn = de.rotate_angle_images([img], -2.5)
    assert abs(de.skew_angle(rot[0]) - 2.5) < 0.2
    assert abs(de.line_angle(0, 0, 100, 5.24) - 3.0) < 0.01         # waagerecht nachgezeichnet
    assert abs(de.line_angle(0, 0, 5.24, -100) - 3.0) < 0.01        # senkrecht nachgezeichnet
    back, _ = de.rotate_angle_images(rot, 2.5)
    assert de.skew_angle(back[0]) is None or abs(de.skew_angle(back[0])) < 0.2
    yy, xx = np.mgrid[0:H, 0:W]
    shade = 190 + 40 * np.sin(xx / 140.0) * np.cos(yy / 210.0) - 50 * (xx / W)
    scan = np.clip(img / 255.0 * shade * np.where(np.abs(xx - yy - 150) < 3, 0.8, 1.0), 0, 255).astype(np.uint8)
    flat = de.flatten_background([scan], 50)[0]
    paper = img == 255
    assert (flat[paper] < 230).mean() < 0.01 and flat[~paper].mean() < 60   # Papier weiss, Linien bleiben
    tinted = de.flatten_background([cv2.cvtColor(scan, cv2.COLOR_GRAY2BGR)], 50, (200, 230, 255))[0]
    assert np.abs(np.median(tinted[paper], axis=0) - (200, 230, 255)).max() <= 2
    dst = np.float32([(160, 110), (1420, 60), (1480, 1050), (110, 1000)])
    m = cv2.getPerspectiveTransform(np.float32([(0, 0), (W, 0), (W, H), (0, H)]), dst)
    photo = cv2.warpPerspective(img, m, (1600, 1150), dst=np.full((1150, 1600), 70, np.uint8),
                                borderMode=cv2.BORDER_TRANSPARENT)
    assert de.scan_hint(photo)[0] == "photo" and de.scan_hint(img) is None
    assert de.scan_hint(rot[0])[0] == "skew"
    q = de.find_sheet_quad(photo)
    assert np.abs(q - dst).max() < 8
    size, mm_px = de.warp_size(q, "A4")
    assert size[0] > size[1] and abs(size[0] / size[1] - 297 / 210) < 0.01 and mm_px
    out, f = de.warp_quad([photo], q, de.warp_size(q)[0])
    assert (np.abs(cv2.resize(out[0], (W, H)).astype(int) - img) > 128).mean() < 0.05
    x, y = f(*q[2])
    assert abs(x - out[0].shape[1]) < 2 and abs(y - out[0].shape[0]) < 2


def test_sheet_scan_cleanup(app, win, tmp_path, monkeypatch):
    """Scan aufbereiten im Programm: gerade (Dialog und Linie), entzerren mit Format, Hintergrund; alles rueckgaengig."""
    import cv2
    import numpy as np
    import diffedit as de
    import ui_edit
    img = de.rotate_angle_images([_scan_drawing()], -2.0)[0][0]
    p = tmp_path / "schief.png"
    cv2.imwrite(str(p), img)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    assert win.act_straighten.isEnabled() and win.act_perspective.isEnabled() and win.act_background.isEnabled()
    wait(app, lambda: win.banner.isVisible(), 5)              # Hinweis "liegt schief" mit Knopf
    assert win.banner.btn_action.isVisible() and "schief" in win.banner.lbl.text()
    win._ann_created(dict(type="rect", x=300, y=300, x2=400, y2=380, text="", nr=0, color="#e11d48", size=2.0))
    shape0, dpi0 = win.payload["res"].a.shape, win.dpi_value()
    seen = {}
    monkeypatch.setattr(ui_edit.StraightenDialog, "exec", lambda d: (seen.setdefault("auto", d.auto), 1)[-1])
    win.sheet_straighten()
    wait(app, lambda: not win.running)
    assert abs(seen["auto"] - 2.0) < 0.2
    assert win.payload["res"].a.shape != shape0 and win.anns[0]["x"] != 300   # Markierung wandert mit
    assert abs(de.skew_angle(win.cache["g_" + str(p)]) or 0) < 0.2
    win.undo()
    wait(app, lambda: not win.running)
    monkeypatch.setattr(ui_edit.StraightenDialog, "exec", lambda d: ui_edit.StraightenDialog.LINE)
    win.sheet_straighten()                                    # "An Linie nachzeichnen" -> Werkzeug
    assert win.canvas.tool == "straighten"
    win.canvas.straightenLine.emit(0.0, 0.0, 1000.0, 34.9)    # Kante, 2 Grad im Uhrzeigersinn geneigt
    wait(app, lambda: not win.running)
    assert win.canvas.tool == "hand" and abs(de.skew_angle(win.cache["g_" + str(p)]) or 0) < 0.3
    win.undo()
    wait(app, lambda: not win.running)

    def persp(d):
        d.cb_fmt.setCurrentIndex(d.cb_fmt.findData("A4"))
        h, w = d.small.shape[:2]
        d._set_quad(np.float32([(0, 0), (w, 0), (w, h), (0, h)]))
        return 1
    monkeypatch.setattr(ui_edit.PerspectiveDialog, "exec", persp)
    win.sheet_perspective()
    wait(app, lambda: not win.running)
    h, w = win.payload["res"].a.shape
    assert abs(w * 25.4 / win.dpi_value() - 297) < 1 and abs(h * 25.4 / win.dpi_value() - 210) < 1   # A4 quer
    monkeypatch.setattr(ui_edit.BackgroundDialog, "exec", lambda d: (d.s_str.setValue(60), 1)[-1])
    win.sheet_background()
    wait(app, lambda: not win.running)
    for _ in range(2):
        win.undo()
        wait(app, lambda: not win.running)
    assert win.payload["res"].a.shape == shape0 and win.dpi_value() == dpi0 and win.anns[0]["x"] == 300


def test_mode_ui(app, win, pair, tmp_path):
    """Modus erkennbar und nur Passendes aktiv: Startseite, Ansehen, Vergleich (vor/nach Aenderungen suchen)."""
    import cv2
    assert not win.act_mode_chip.isVisible() and not win.act_legend.isEnabled()
    assert not any(a.isVisible() for a in win.tb_zoom_actions)            # Startseite: keine toten Knoepfe
    img = cv2.imread(pair[0])
    p = tmp_path / "Sehr_langer_Dateiname_einer_Zeichnung_mit_Revision_C_final.png"
    cv2.imwrite(str(p), img)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    assert win.act_mode_chip.isVisible() and win.mode_chip.text().startswith("Ansehen:")
    assert not win.act_compare_with_tb.isVisible() and not win.mode_actions["D"].isVisible()   # steht im Schild-Menue
    from PySide6.QtWidgets import QMenu
    m = QMenu()
    win._fill_chip_menu(m)
    assert any("vergleichen" in a.text() for a in m.actions())
    assert win.sec_sens.isHidden() and win.btn_swap.isHidden() and not win.btn_add_b.isHidden()
    assert win.act_straighten.isEnabled() and not win.act_find.isEnabled()
    win._set_file("B", pair[1])
    wait(app, lambda: not win.view_only and win.payload is not None and not win.running)
    t = win.mode_chip.text()
    assert t.startswith("Vergleich:") and "…" in t                       # langer Name gekuerzt, Modus lesbar
    assert not win.act_compare_with_tb.isVisible() and win.mode_actions["D"].isVisible()
    assert not win.sec_sens.isHidden() and win.btn_add_b.isHidden() and not win.act_straighten.isEnabled()
    assert not win.act_next.isEnabled() and not win.act_pages.isEnabled()  # vor dem Suchen / nur eine Seite
    win._param_changed()
    assert win.mode_chip.text().startswith("●")
    m = win.mode_chip.menu()
    win._fill_chip_menu(m)
    assert win.act_compare in m.actions()
    win.find_regs()
    wait(app, lambda: not win.running)
    assert win.act_next.isEnabled() and win.act_right.isChecked()         # Liste geht beim ersten Mal auf


def test_awkward_inputs(tmp_path):
    """Transparenz wird weisses Papier (nicht schwarz), 16 Bit/Graustufen werden 8-Bit-BGR; leere, kaputte und
    passwortgeschuetzte Dateien geben verstaendliche Meldungen, ein Passwort entsperrt die PDF."""
    import cv2
    import numpy as np
    import pymupdf
    import diffcore as dc
    import pdfopen
    img = np.full((60, 80), 255, np.uint8)
    cv2.line(img, (5, 30), (75, 30), 0, 3)
    rgba = np.dstack([np.zeros_like(img)] * 3 + [np.where(img < 128, 255, 0).astype(np.uint8)])
    cv2.imwrite(str(tmp_path / "t.png"), rgba)                 # schwarze Linie auf durchsichtigem Grund
    t = dc.read_image(str(tmp_path / "t.png"))
    assert t.shape == (60, 80, 3) and t[5, 5].tolist() == [255, 255, 255] and t[30, 40].max() < 30
    cv2.imwrite(str(tmp_path / "w.tif"), img.astype(np.uint16) * 257)
    w = dc.read_image(str(tmp_path / "w.tif"))
    assert w.dtype == np.uint8 and w.shape == (60, 80, 3) and w[5, 5, 0] == 255
    (tmp_path / "leer.png").write_bytes(b"")
    (tmp_path / "kaputt.pdf").write_bytes(b"%PDF-1.4 kaputt")
    for name, word in (("leer.png", "leer"), ("kaputt.pdf", "beschädigt")):
        with pytest.raises(dc.DiffError) as e:
            dc.read_image(str(tmp_path / name))
        assert word in str(e.value) and "Error" not in str(e.value).split("(")[0]
    d = pymupdf.open()
    d.new_page().insert_text((72, 72), "Geheim")
    pw = str(tmp_path / "pw.pdf")
    d.save(pw, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    d.close()
    assert pdfopen.needs_password(pw)
    with pytest.raises(dc.DiffError):
        dc.read_image(pw)
    assert not pdfopen.try_password(pw, "falsch") and pdfopen.try_password(pw, "u")
    assert not pdfopen.needs_password(pw) and dc.read_image(pw).shape[2] == 3


def test_xfdf_quotes(tmp_path):
    """Anfuehrungszeichen und <&> in Name, Text und Antworten zerstoeren die XFDF-Datei nicht."""
    import diffxfdf as dx
    a = dict(type="rect", x=10, y=10, x2=60, y2=40, text='Bohrung "Ø12" <prüfen> & Co', nr=0, color="#e11d48",
             size=2.0, author='Max "M." O\'Neil', id='id"1', replies=[dict(author='A "B"', date="", text='ok "so"')])
    p = str(tmp_path / "q.xfdf")
    dx.write_xfdf(p, [a], 200 / 72.0, 842)
    items = dx.parse_xfdf(p, 842)[0]                        # wirft bei kaputtem XML
    assert any('"Ø12"' in (i.get("text") or "") for i in items)
    assert any(i.get("author") == 'Max "M." O\'Neil' for i in items)

def test_searchable_pdf_and_vectorize(app, win, tmp_path, monkeypatch):
    import cv2
    import numpy as np
    import pymupdf
    import ezdxf
    import ui_edit
    img = np.full((600, 900), 255, np.uint8)
    cv2.putText(img, "BOHRUNG 25", (80, 200), cv2.FONT_HERSHEY_SIMPLEX, 2.2, 0, 5)
    cv2.rectangle(img, (60, 300), (600, 500), 0, 4)
    p = tmp_path / "scan.png"
    cv2.imwrite(str(p), img)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    out = str(tmp_path / "s.pdf")
    win._save_dialog = lambda *a: out
    win.export_searchable_pdf()
    wait(app, lambda: not win.running, timeout=120)
    with pymupdf.open(out) as d:
        assert d[0].search_for("BOHRUNG")                    # unsichtbarer Text ist durchsuchbar
    for ext in (".svg", ".pdf", ".dxf"):
        monkeypatch.setattr(ui_edit.VectorizeDialog, "exec",
                            lambda d, e=ext: (d.cb_fmt.setCurrentIndex(d.cb_fmt.findData(e)), 1)[-1])
        vo = str(tmp_path / ("v" + ext))
        win._save_dialog = lambda *a, v=vo: v
        win.vectorize_drawing()
        wait(app, lambda: not win.running)
    assert ezdxf.readfile(str(tmp_path / "v.dxf")).modelspace().query("LWPOLYLINE")
    with pymupdf.open(str(tmp_path / "v.pdf")) as d:
        assert len(d[0].get_drawings()) > 0


def test_zones_select_move_delete_and_align_off(app, win, pair):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    compare(app, win, *pair)
    win._add_zone(100, 100, 200, 150)
    c = win.canvas
    assert c.zones and c.hit_zone(150, 150) == 0
    c.zone_sel = None
    c._drag = None
    c.zone_sel = 0                                           # ziehen wie mit der Maus
    c._drag = ("zmove", (150, 150), tuple(c.zones[0]))
    c.zones[0] = (150, 120, 200, 150)
    c._moved = 3
    c.zoneSelected.emit(0)
    c.zoneEdited.emit(0, *c.zones[0])
    assert win.zones[0][:2] == (150 + win.origin[0], 120 + win.origin[1])
    win._ann_delete()                                        # Entf loescht die gewaehlte Zone
    assert win.zones == []
    win.undo()
    assert len(win.zones) == 1
    win.chk_align.setChecked(False)                          # ohne Ausrichtung vergleichen
    assert win.params().align == "off" and win.params().max_shift == 0
    win.start_compute()
    wait(app, lambda: not win.running)
    assert win.payload is not None
    win.chk_align.setChecked(True)


def test_redact_and_pixelate_burned_everywhere(app, win, tmp_path):
    import cv2
    import numpy as np
    import pymupdf
    img = np.full((600, 900), 255, np.uint8)
    cv2.putText(img, "GEHEIM 4711", (80, 200), cv2.FONT_HERSHEY_SIMPLEX, 2.2, 0, 5)
    cv2.rectangle(img, (500, 350), (800, 550), 0, 6)
    p = tmp_path / "scan.png"
    cv2.imwrite(str(p), img)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    win._ann_created(dict(type="redact", x=60, y=120, x2=560, y2=230, text="", nr=0, color="#000000", size=2.0))
    win._ann_created(dict(type="pixelate", x=480, y=330, x2=820, y2=570, text="", nr=0, color="#000000", size=4.0))
    win.grab()                                               # Anzeige (Mosaik) laeuft
    win.act_overlays.setChecked(False)                       # auch mit ausgeblendeten Markierungen eingebrannt
    out = win.export_render("A", False, legend=False)
    assert out[150:200, 100:500].max() < 10                  # schwarz
    win.anns[0]["fill"] = "paper"                             # mit Papierfarbe: weiss ausgemalt, Schrift weg
    out2 = win.export_render("A", False, legend=False)
    assert out2[150:200, 100:500].min() > 230
    win.anns[0]["fill"] = "black"
    gray = out[350:550, 500:800].min(axis=2)
    assert gray.min() > 100                                  # Mosaik: keine schwarzen Linien mehr
    win.act_overlays.setChecked(True)
    pdf = str(tmp_path / "s.pdf")
    win._save_dialog = lambda *a: pdf
    win.export_searchable_pdf()
    wait(app, lambda: not win.running, timeout=120)
    with pymupdf.open(pdf) as d:
        assert not d[0].search_for("GEHEIM")                 # kein Text unter der Schwaerzung
    ann_pdf = str(tmp_path / "a.pdf")
    win._save_dialog = lambda *a: ann_pdf
    win.export_annotated_pdf()
    wait(app, lambda: not win.running)
    with pymupdf.open(ann_pdf) as d:
        pix = d[0].get_pixmap(dpi=72)
    win.start_area()                                         # Kopieren ohne Papier
    win.canvas.sel_rects = [(450, 300, 850, 600)]
    win._area_changed()
    win.chk_float_lines.setChecked(True)
    bgra, _ = win._area_bgra(True)
    assert bgra[..., 3].min() == 0 and bgra[..., 3].max() == 255
    QApplication.clipboard().clear()


def test_documents_windows_settings_legend_measure(app, win, pair, tmp_path):
    import diffreport as rep
    import drawing_viewer as vw
    compare(app, win, *pair)
    n = len(vw.WINDOWS)
    win.open_recent({"a": pair[0], "b": None, "project": None})     # anderes Dokument: eigenes Fenster
    assert len(vw.WINDOWS) == n + 1 and win.path_b == pair[1]
    other = vw.WINDOWS[-1]
    wait(app, lambda: other.payload is not None and not other.running)
    assert other.view_only and other.anns == []
    other.close()
    win.act_legend.setChecked(False)                                  # Legende: Ansicht und Bild
    assert win.settings.value("legend") == "false"
    w0 = win.export_render("D", False).shape[1]
    win.act_legend.setChecked(True)
    assert win.export_render("D", False).shape[1] > w0
    win._ann_created(dict(type="measure", kind="dist", pts=[[100, 300], [700, 300]], x=100, y=300, x2=700, y2=300,
                          text="", nr=0, color="#2563eb", size=2.0))
    a = win.anns[-1]
    cx, cy, ang, ax, ay = rep.measure_label(a, win.canvas.shape)
    assert abs(ang) < 1e-6 and cy < 300 and abs(cx - 400) < 1        # mittig ueber der Masslinie
    from ui_canvas import apply_handle
    apply_handle(win.canvas.shape, a, "lbl", 450, 200)                # Wert verschieben
    assert rep.measure_label(a, win.canvas.shape)[:2] == (450, 200)
    win.cb_unit.setCurrentIndex(win.cb_unit.findData("cm"))
    win.sp_dec.setValue(1)
    assert rep.measure_text(a, win.canvas.mm_px).endswith(" cm") and "." in rep.measure_text(a, win.canvas.mm_px)
    win.cb_unit.setCurrentIndex(win.cb_unit.findData("mm"))
    win.sp_dec.setValue(2)
    regs = win.payload["regs"] or []
    win.find_regs()
    wait(app, lambda: not win.running)
    for r in win.payload["regs"]:                                     # geaenderter Text: Filter in Liste und Bild
        r["text_a"], r["text_b"] = ("25,4", "25,8") if r["nr"] == 1 else ("A", "A")
    win.cb_filter.setCurrentIndex(win.cb_filter.findData("text"))
    assert [r["nr"] for r in win._shown_regs()] == [1] and win.canvas.visible_nrs == {1}
    win.cb_filter.setCurrentIndex(win.cb_filter.findData("changes"))
    win.settings.setValue("keep_tool", "true")                       # alle Einstellungen zuruecksetzen
    win.settings.setValue("recent", "[]")
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.exec = lambda self: QMessageBox.StandardButton.Reset
    try:
        win.reset_all_settings()
    finally:
        del QMessageBox.exec
    assert win.settings.value("keep_tool") is None and win.settings.value("recent") == "[]"


def test_enabled_states_by_mode(app, win, pair):
    assert not win.act_ann_save.isEnabled() and not win.act_delete.isEnabled()      # nichts offen
    win._set_file("A", pair[0])
    wait(app, lambda: win.payload is not None and not win.running)
    assert win.view_only and not win.act_export_pdf.isEnabled() and not win.act_crop.isEnabled()
    assert win.act_adjust.isEnabled() and win.act_export_ocrpdf.isEnabled()
    win.close_document()
    compare(app, win, *pair)
    assert win.act_export_pdf.isEnabled() and not win.act_adjust.isEnabled() and win.act_export_ocrpdf.isEnabled()
    assert not win.act_align_reset.isEnabled()
    win.resize(1100, 800)                                            # schmal: Leiste oben nur Symbole
    for _ in range(10):
        app.processEvents()
    win._fit_toolbar()
    assert win._tb_text[0].toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
    from PySide6.QtWidgets import QToolButton                      # nichts verschwindet im Ueberlauf-Menue
    for w in (1100, 1280, 1440):
        win.resize(w, 800)
        for _ in range(10):
            app.processEvents()
        win._fit_toolbar()
        tb = win.main_toolbar
        detail = [(a.text() or type(tb.widgetForAction(a)).__name__, tb.widgetForAction(a).sizeHint().width())
                  for a in tb.actions() if a.isVisible() and tb.widgetForAction(a) is not None]
        assert tb.layout().sizeHint().width() <= tb.width(), (w, detail)


def test_pdf_comments_imported_and_pdf_layers(app, win, tmp_path):
    import pymupdf
    p = str(tmp_path / "kommentiert.pdf")
    d = pymupdf.open()
    pg = d.new_page(width=595, height=420)
    oc_mass = d.add_ocg("Bemaßung", on=True)
    pg.draw_rect(pymupdf.Rect(50, 50, 300, 200), width=2)
    pg.insert_text((60, 300), "100", fontsize=20, oc=oc_mass)
    an = pg.add_rect_annot(pymupdf.Rect(320, 60, 500, 180))
    an.set_colors(stroke=(1, 0, 0))
    an.set_info(title="Prüfer", content="bitte ändern")
    an.update()
    d.save(p)
    win._set_file("A", p)
    wait(app, lambda: win.payload is not None and not win.running)
    for _ in range(5):
        app.processEvents()
    assert [a["type"] for a in win.anns] == ["rect"] and win.anns[0]["author"] == "Prüfer"   # bearbeitbar
    k = win.dpi_value() / 72
    g = win.cache["g_" + p]
    assert g[int(120 * k), int(320 * k) + 2] > 200            # Kommentar nicht ins Bild gezeichnet
    assert win.pdf_layer_box.isVisibleTo(win) or not win.pdf_layer_box.isHidden()
    ink_before = int((win.payload["res"].a[int(280 * k):int(305 * k), int(55 * k):int(110 * k)] > 0).sum())
    assert ink_before > 0
    win._pdf_layer_toggled("Bemaßung", False)                  # PDF-Ebene ausblenden
    wait(app, lambda: not win.running)
    assert int((win.payload["res"].a[int(280 * k):int(305 * k), int(55 * k):int(110 * k)] > 0).sum()) == 0
    n = len(win.anns)
    win._auto_import_pdf_comments()                           # nicht doppelt
    assert len(win.anns) == n


def test_crop_frame_only_on_output(app, win, pair, tmp_path):
    import pymupdf
    compare(app, win, *pair)
    win._ann_created(dict(type="rect", x=300, y=300, x2=400, y2=380, text="", nr=0, color="#e11d48", size=2.0))
    h, w = win.canvas.shape
    full = win.export_render("D", True, legend=False)
    win.start_area()
    win.canvas.sel_rects = [(200, 200, 700, 600)]
    win._area_changed()
    assert win.area_buttons["crop"].isVisible()              # im Vergleich verfuegbar
    win.set_crop_frame()
    assert win.canvas.crop_frame == (200, 200, 700, 600) and win.payload["res"].a.shape == (h, w)   # nichts geloescht
    out = win.export_render("D", True, legend=False)
    assert out.shape[:2] == (400, 500)
    assert (out == full[200:600, 200:700]).all()
    win.canvas.frameEdited.emit(150, 200, 700, 650)          # Rahmen angepasst (wie mit der Maus)
    assert win.export_render("D", False, legend=False).shape[:2] == (450, 550)
    pdf = str(tmp_path / "z.pdf")
    win._save_dialog = lambda *a: pdf
    win.export_annotated_pdf()
    wait(app, lambda: not win.running)
    with pymupdf.open(pdf) as d:
        pg = d[0]                                           # Seite festhalten (sonst ungueltige Anmerkung)
        r = next(a for a in pg.annots() if a.type[1] == "Square").rect
        k = 72 / win.dpi_value()
        assert abs(r.x0 - 150 * k) < 3                          # Kommentar mit dem Zuschnitt verschoben
    win.undo()
    assert win.canvas.crop_frame == (200, 200, 700, 600)
    win.clear_crop_frame()
    assert win.export_render("D", False, legend=False).shape[:2] == (h, w)


def test_comment_replies_and_status_roundtrip(app, win, pair, tmp_path, monkeypatch):
    import pymupdf
    import diffxfdf as dx
    import diffreport as rep
    compare(app, win, *pair)
    win.settings.setValue("user_name", "Max")
    win._ann_created(dict(type="cloud", x=100, y=100, x2=400, y2=300, text="", nr=0, color="#e11d48", size=2.0))
    win.canvas._set_multi({0})
    assert not win.thread_box.isHidden()
    win.ed_comment.setPlainText("Maß prüfen")
    win.ed_reply.setText("Ist geprüft, passt.")
    win._add_reply()
    win.cb_state.setCurrentIndex(win.cb_state.findData("accepted"))
    a = win.anns[0]
    assert a["comment"] == "Maß prüfen" and a["replies"][0]["author"] == "Max" and a["states"] == {"Max": "accepted"}
    assert "💬1" in win.list_anns.item(0).text() and "Akzeptiert" in win.list_anns.item(0).text()
    pdf = str(tmp_path / "t.pdf")                              # PDF: Antworten als echte Unterhaltung (/IRT)
    win._save_dialog = lambda *a: pdf
    win.export_annotated_pdf()
    wait(app, lambda: not win.running)
    items, _ = dx.pdf_comments(pdf, 1)
    k = win.dpi_value() / 72
    back = dx.to_annotations(items, k)
    cloud = next(b for b in back if b["type"] in ("cloud", "rect"))
    assert cloud["replies"][0]["text"] == "Ist geprüft, passt." and cloud["states"] == {"Max": "accepted"}
    xf = str(tmp_path / "t.xfdf")                              # XFDF hin und zurueck
    dx.write_xfdf(xf, [a], k, 842)
    items, _ = dx.parse_xfdf(xf, 842)
    back = dx.to_annotations(items, k)
    assert len(back) == 1 and back[0]["replies"][0]["author"] == "Max" and back[0]["states"] == {"Max": "accepted"}


def test_measure_chain_sums_export_and_page_scale(app, win, pair, tmp_path):
    import csv
    compare(app, win, *pair)
    c = win.canvas
    c.measure_kind = "chain"
    c.measure = [(100, 100, None), (300, 100, None), (300, 250, None)]
    c.finish_measure()
    ms = [a for a in win.anns if a["type"] == "measure"]
    assert len(ms) == 2 and ms[0]["group"] == ms[1]["group"]          # Masskette: zwei verbundene Masse
    mm = c.mm_px
    assert "Längen: 2" in win.lbl_sums.text() and f"{350 * mm:.2f}" in win.lbl_sums.text()
    out = str(tmp_path / "m.csv")
    win._save_dialog = lambda *a: out
    win.export_measures()
    rows = list(csv.reader(open(out, encoding="utf-8-sig"), delimiter=";"))
    assert rows[1][1] == "Länge" and float(rows[1][2].replace(",", ".")) == pytest.approx(200 * mm, rel=1e-3)
    win.sp_scale.setValue(5.0)                                          # Massstab je Seite
    assert win.page_scales["1"] == 5.0                                  # Schluessel = Seite, nicht der Dateipfad
    win.page_scales["2"] = 2.0
    win._page_scale_loading = False
    win.sp_pa.setMaximum(2)
    win.sp_pa.setValue(2)
    assert win.scale_n() == 2.0
    win.sp_pa.setValue(1)
    assert win.scale_n() == 5.0


def test_markups_per_page_and_all_pages_pdf(app, win, tmp_path):
    import pymupdf
    p = str(tmp_path / "zwei.pdf")
    d = pymupdf.open()
    for i in range(2):
        pg = d.new_page(width=595, height=420)
        pg.draw_rect(pymupdf.Rect(50 + 40 * i, 50, 300, 200), width=2)
    d.save(p)
    win._set_file("A", p)
    wait(app, lambda: win.payload is not None and not win.running)
    win._ann_created(dict(type="rect", x=100, y=100, x2=300, y2=200, text="", nr=0, color="#e11d48", size=2.0))
    win.sp_pa.setValue(2)                                     # Seite 2: eigene (noch leere) Markierungen
    win.page_timer.stop()
    win.start_compute()
    wait(app, lambda: not win.running)
    assert win.anns == [] and "1 Markierungen" in win.list_pages.item(0).text()
    win._ann_created(dict(type="ellipse", x=50, y=50, x2=150, y2=120, text="", nr=0, color="#2563eb", size=2.0))
    win._ann_created(dict(type="ellipse", x=250, y=50, x2=350, y2=120, text="", nr=0, color="#2563eb", size=2.0))
    win.sp_pa.setValue(1)
    win.page_timer.stop()
    win.start_compute()
    wait(app, lambda: not win.running)
    assert [a["type"] for a in win.anns] == ["rect"]
    out = str(tmp_path / "alle.pdf")
    win._save_dialog = lambda *a: out
    assert win.act_export_all_ann.isVisible()
    win.export_all_pages("annpdf")
    wait(app, lambda: not win.running)
    with pymupdf.open(out) as r:
        assert r.page_count == 2
        p0, p1 = r[0], r[1]
        assert [a.type[1] for a in p0.annots()] == ["Square"] and len(list(p1.annots())) == 2
    proj = str(tmp_path / "s.zgmax")                          # Projekt: Markierungen aller Seiten
    win._save_dialog = lambda *a: proj
    assert win.project_save(True)
    data = load_project(proj)
    assert len(data["page_annotations"]["2"]) == 2 and len(data["annotations"]) == 1


def test_report_all_pages(app, win, tmp_path):
    import pymupdf
    paths = []
    for name, dx in (("a.pdf", 0), ("b.pdf", 30)):
        d = pymupdf.open()
        for i in range(2):
            pg = d.new_page(width=595, height=420)
            pg.draw_rect(pymupdf.Rect(50, 50, 300, 200), width=2)
            pg.draw_line((350 + dx * i, 100), (500, 300), width=2)
        p = str(tmp_path / name)
        d.save(p)
        paths.append(p)
    compare(app, win, *paths)
    out = str(tmp_path / "bericht.pdf")
    win._save_dialog = lambda *a: out
    assert win.act_export_all_report.isVisible()
    win.export_all_pages("report")
    wait(app, lambda: not win.running, timeout=120)
    with pymupdf.open(out) as r:
        assert r.page_count >= 2


def test_toolchest_and_custom_stamps(app, win, pair, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMenu
    import ui_widgets
    compare(app, win, *pair)
    win._set_tool("cloud")
    win._set_color_btn("#16a34a")
    win.s_asize.setValue(4.0)
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Wolke grün dick", True)))
    win.save_preset()
    win._set_tool("hand")
    win._set_color_btn("#e11d48")
    win.canvas.ann_size = 2.0
    from PySide6.QtWidgets import QMenu
    m = QMenu()
    win._fill_toolchest(m)
    act = next(a for a in m.actions() if a.text() == "Wolke grün dick")
    act.trigger()
    assert win.canvas.tool == "cloud" and win.canvas.ann_color == "#16a34a" and win.canvas.ann_size == 4.0
    def fake_exec(dlg):                                       # eigener Stempeltext wird gemerkt
        dlg.cb.setCurrentText("ZUR KENNTNIS")
        dlg.chk_keep.setChecked(True)
        return 1
    monkeypatch.setattr(ui_widgets.ApprovalDialog, "exec", fake_exec)
    assert win._approval_text("").startswith("ZUR KENNTNIS")
    import json
    assert "ZUR KENNTNIS" in json.loads(win.settings.value("stamps"))


def test_cad_snaps_and_coordinate_input(app, win, tmp_path):
    import cv2
    import numpy as np
    img = np.full((800, 1200), 255, np.uint8)
    cv2.rectangle(img, (200, 200), (800, 600), 0, 4)
    cv2.circle(img, (500, 400), 120, 0, 4)
    p = tmp_path / "cad.png"
    cv2.imwrite(str(p), img)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    c = win.canvas
    x, y, k = c.snap_point(506, 404)                       # Kreismittelpunkt
    assert k == "c" and abs(x - 500) < 1.5 and abs(y - 400) < 1.5
    x, y, k = c.snap_point(803, 597)                       # Ecke / Schnittpunkt
    assert k == "x" and abs(x - 800) <= 2 and abs(y - 600) <= 2
    c.coord_origin = (200.0, 600.0)                         # Nullpunkt links unten am Rahmen
    u = c.unit_factor()
    assert c.to_coords(200 + 10 * u, 600 - 5 * u) == pytest.approx((10, 5))
    win._set_tool("measure")
    c.measure_kind = "dist"
    c.measure = [(200.0, 600.0, None)]
    pt = c.parse_coord_input("50<0")                       # 50 mm nach rechts
    assert pt == pytest.approx((200 + 50 * u, 600))
    assert c.parse_coord_input("@10;20") == pytest.approx((200 + 10 * u, 600 - 20 * u))
    assert c.parse_coord_input("30;40") == pytest.approx((200 + 30 * u, 600 - 40 * u))
    c._open_coord_input("4")
    c.coord_editor.setText("40<90")
    c._coord_entered()
    m = win.anns[-1]
    assert m["type"] == "measure" and m["pts"][1] == pytest.approx([200, 600 - 40 * u])


def test_multipage_tiff(app, win, tmp_path):
    from PIL import Image
    from conftest import draw_sheet
    pa, pb = tmp_path / "a.tif", tmp_path / "b.tif"
    s1, s2 = Image.fromarray(draw_sheet(False)), Image.fromarray(draw_sheet(True))
    s1.save(pa, save_all=True, append_images=[s1])
    s1.save(pb, save_all=True, append_images=[s2])
    compare(app, win, str(pa), str(pb))
    assert win.n_pages_a == 2 and not win.sec_pages.isHidden()          # linke Leiste darf zu sein
    win.compare_all_pages()
    wait(app, lambda: not win.running)
    assert win.page_summary[1] == 0 and win.page_summary[2] > 0


def test_dxf_and_title_block(app, win, tmp_path):
    import ezdxf
    import pymupdf
    import diffcore as dc
    doc = ezdxf.new()
    msp = doc.modelspace()
    msp.add_line((0, 0), (200, 0))
    msp.add_circle((100, 60), 40)
    dxf = str(tmp_path / "t.dxf")
    doc.saveas(dxf)
    img = dc.read_image(dxf, dpi=100)
    assert img.shape[0] > 50 and (img < 128).any()
    pdf = str(tmp_path / "t.pdf")
    d = pymupdf.open()
    pg = d.new_page(width=842, height=595)
    pg.draw_line((50, 50), (700, 400))
    pg.insert_text((560, 520), "Maßstab 1:5   Zeichnungsnummer 4711-0815   Index C", fontsize=8)
    d.save(pdf)
    win._set_file("A", pdf)
    wait(app, lambda: win.payload is not None and not win.running)
    win.read_title_block()
    wait(app, lambda: not win.running and getattr(win, "title_info", None))
    assert win.title_info["number"] == "4711-0815" and win.title_info["scale_n"] == 5.0


def test_calibrate_from_measure_bar(app, win, pair, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    compare(app, win, *pair)
    win._calibrate()                                        # noch keine Messung -> Messen startet
    assert win.canvas.tool == "measure" and win._calib_pending
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *a, **k: (50.0, True))
    d = 400.0                                               # 400 px bei 200 dpi = 50,8 mm auf dem Blatt
    win.canvas.annCreated.emit(dict(type="measure", kind="dist", pts=[[0, 0], [d, 0]], x=0, y=0, x2=d, y2=0,
                                    text="", nr=0, color="#e11d48", size=2.0))
    wait(app, lambda: not win._calib_pending)
    assert win.scale_n() == pytest.approx(50.0 / 50.8, rel=1e-3)
    assert "Maßstab" in win.lbl_meas_scale.text()


def test_close_document_and_new_window(app, win, pair):
    import drawing_viewer as vw
    compare(app, win, *pair)
    win.close_document()
    assert win.payload is None and win.path_a is None and win.stack.currentWidget() is win.start
    w2 = win.new_window()
    assert w2 in vw.WINDOWS and w2 is not win
    w2._set_file("A", pair[1])
    wait(app, lambda: w2.payload is not None and not w2.running)
    assert w2.view_only
    w2.close()
    assert w2 not in vw.WINDOWS


def test_color_views_and_invert(app, win, tmp_path):
    import cv2
    import numpy as np
    from PIL import Image
    from conftest import draw_sheet
    paths = []
    for name, changed in (("a.png", False), ("b.png", True)):
        g = draw_sheet(changed)
        img = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        cv2.rectangle(img, (300, 300), (700, 600), (0, 0, 255), 6)            # rote Kontur = Farbe in der Datei
        p = tmp_path / name
        Image.fromarray(img[:, :, ::-1]).save(p, dpi=(200, 200))
        paths.append(str(p))
    compare(app, win, *paths)
    ca, cb = win.payload["color"]
    assert ca is not None and cb.shape[:2] == win.payload["res"].a.shape
    assert (cb[300:310, 400:600, 2] > 200).any() and (cb[300:310, 400:600, 0] < 80).any()   # rot bleibt rot
    win._set_mode("A")
    layer = win.canvas._layer("A", 0, 290, 320, 400, 600)
    assert (layer[:, :, 2].astype(int) - layer[:, :, 0] > 100).any()             # Anzeige farbig
    win._set_mode("D")
    assert win.canvas._layer("D", 0, 290, 320, 400, 600).ndim == 3
    win.act_invert.setChecked(True)
    win.grab()
    win._set_mode("Y")
    win.grab()
    win.act_invert.setChecked(False)
    img = win.export_render("B", False, legend=False)
    assert (img[:, :, 2].astype(int) - img[:, :, 0] > 100).any()               # Export Neu in Farbe


def test_selection_does_not_change_defaults(app, win, pair):
    compare(app, win, *pair)
    win._set_color_btn("#00aa00")                          # Vorgabe gruen
    win.s_asize.setValue(3.0)
    win._ann_created(dict(type="rect", x=10, y=10, x2=200, y2=200, text="", nr=0, color="#ff0000", size=6.0))
    win._ann_selected(0)
    assert win.btn_color.property("shown_color") == "#ff0000" and win.s_asize.value() == 6.0
    assert win.canvas.ann_color == "#00aa00" and win.canvas.ann_size == 3.0       # Vorgabe unveraendert
    win._set_tool("zoom")
    win._set_tool("hand")
    assert win.canvas.ann_selected is None
    assert win.btn_color.property("shown_color") == "#00aa00" and win.s_asize.value() == 3.0


def test_side_by_side_drag_across_middle(app, win, pair):
    from PySide6.QtCore import QPointF
    compare(app, win, *pair)
    win._set_mode("Y")
    c = win.canvas
    half = c.rect().width() // 2
    c._drag = None
    start = c._vp(QPointF(half - 40, 100))                # Ziehen beginnt links ...
    c._drag = ("pan", start, c.ox, c.oy)
    p_left = c._vp(QPointF(half - 10, 100))
    p_right = c._vp(QPointF(half + 10, 100))              # ... und geht ueber die Mitte nach rechts
    assert p_right.x() - p_left.x() == pytest.approx(20)  # kein Sprung um eine halbe Breite
    c._drag = None


def test_vector_offer_and_rejected_zones(app, win, tmp_path):
    import pymupdf
    import diffreport as rep
    paths = []
    for name, extra in (("a.pdf", False), ("b.pdf", True)):
        d = pymupdf.open()
        pg = d.new_page(width=600, height=400)
        for i in range(30):
            pg.draw_line((20 + i * 15, 30), (20 + i * 15, 350))
        if extra:
            pg.draw_circle((300, 200), 40)
        p = str(tmp_path / name)
        d.save(p)
        paths.append(p)
    compare(app, win, *paths)
    wait(app, lambda: win.banner.btn_action.isVisible())
    assert "Vektor" in win.banner.btn_action.text()
    win.banner.btn_action.click()
    wait(app, lambda: not win.running)
    assert win.chk_vec.isChecked()
    win.find_regs()
    wait(app, lambda: not win.running)
    rep.set_status(win.payload["regs"][0], "abgelehnt")
    n = len(win.zones)
    win.zones_from_rejected()
    assert len(win.zones) == n + 1


def test_view_switch_and_highlight(app, win, pair):
    compare(app, win, *pair)
    win.seg_buttons["B"].click()
    assert win.canvas.mode == "B" and win.chk_highlight.isVisible()
    win.chk_highlight.setChecked(True)
    assert win.canvas.mode == "N" and win.seg_buttons["B"].isChecked()
    win.seg_buttons["A"].click()
    assert win.canvas.mode == "R"                                  # Hervorheben bleibt beim Wechsel
    win.seg_buttons["K"].click()
    assert win.cb_blink.isVisible() and not win.chk_highlight.isVisible()


def test_bars_overlay_canvas(app, win, pair):
    """Options-, Such- und Hinweisleiste liegen ueber dem Bild: die Zeichnung bleibt stehen."""
    compare(app, win, *pair)
    app.processEvents()
    c = win.canvas
    size, view = c.size(), (c.scale, c.ox, c.oy)
    win._set_tool("measure")
    win.open_search()
    win.banner.show_msg("Test", "info")
    for _ in range(5):
        app.processEvents()
    assert win.options_bar.isVisible() and win.search_bar.isVisible() and win.banner.isVisible()
    assert win.canvas_host.bar_height() > 60
    assert c.size() == size and (c.scale, c.ox, c.oy) == view
    win._set_tool("hand")
    win.close_search()
    win.banner.hide()
    for _ in range(5):
        app.processEvents()
    assert win.canvas_host.bar_height() == 0 and c.size() == size
    win.close_document()
    app.processEvents()
    assert win.banner.parent() is not win.canvas_host.column    # Startseite: Leiste wieder im Layout


def test_manual_three_point_alignment(app, win, tmp_path):
    import cv2
    import numpy as np
    from PIL import Image
    from conftest import draw_sheet
    a = draw_sheet(False)
    M = np.float32([[1, 0, 9], [0, 1, -6]])                     # B um (9, -6) verschoben
    b = cv2.warpAffine(draw_sheet(False), M, (a.shape[1], a.shape[0]), borderValue=255)
    pa, pb = tmp_path / "a.png", tmp_path / "b.png"
    Image.fromarray(a).save(pa)
    Image.fromarray(b).save(pb)
    win.cb_align.setCurrentText("none")                         # Automatik aus: Versatz bleibt sichtbar
    for w in (win.s_maxs, win.s_move, win.s_obj):              # auch keine Feinausrichtung/Objektsuche
        w.set_silent(0)
    compare(app, win, str(pa), str(pb))
    before = int(win.payload["res"].oa.sum())
    assert before > 1000
    win.start_manual_align()
    assert win.canvas.mode == "Y" and win.canvas.tool == "align"
    win.canvas.snap = False
    for (x, y) in ((40, 40), (1560, 40), (40, 1060)):          # Rahmenecken in A und (verschoben) in B
        win.canvas.alignPoint.emit("A", x, y)
        win.canvas.alignPoint.emit("B", x + 9, y - 6)
    wait(app, lambda: not win.running and win.manual_tf is not None)
    wait(app, lambda: not win.running)
    assert int(win.payload["res"].oa.sum()) < before * 0.2
    assert win.canvas.tool == "hand"


def test_text_search_pdf(app, win, tmp_path):
    import pymupdf
    paths = []
    for name, txt in (("a.pdf", "Bohrung 25 H7"), ("b.pdf", "Bohrung 30 H7")):
        d = pymupdf.open()
        pg = d.new_page(width=600, height=400)
        for i in range(25):
            pg.draw_line((20 + i * 20, 30), (20 + i * 20, 350))
        pg.insert_text((300, 200), txt, fontsize=14)
        pg.insert_text((60, 380), "Bohrung entgratet", fontsize=10)
        p = str(tmp_path / name)
        d.save(p)
        paths.append(p)
    compare(app, win, *paths)
    win.open_search()
    win.ed_search.setText("bohrung")
    win.run_search()
    wait(app, lambda: not win.running and win.canvas.search_hits)
    assert len(win.canvas.search_hits) == 2
    xs = sorted(h[0] for h in win.canvas.search_hits)
    assert abs(xs[1] - 300 * 200 / 72) < 15                # Treffer liegt am Text (pt -> px bei 200 dpi)
    win.ed_search.setText("30 h7")                        # Begriff mit Leerzeichen, nur in Neu
    win.run_search()
    assert len(win.canvas.search_hits) == 1
    win.cb_search_in.setCurrentIndex(1)                   # in Alt: dort steht 25 H7
    wait(app, lambda: not win.running and win.lbl_search.text() == "Nicht gefunden")
    assert len(win.canvas.search_hits) == 0
    win.search_step(1)
    win.close_search()
    assert not win.canvas.search_hits


def test_text_search_ocr(app, win, tmp_path):
    import diffreport as rep
    import numpy as np
    from PIL import Image, ImageDraw
    if not rep.ocr_available():
        pytest.skip("Texterkennung nicht installiert")
    import diffcore as dc
    img = Image.new("L", (1800, 1200), 255)
    d = ImageDraw.Draw(img)
    d.rectangle((40, 40, 1760, 1160), outline=0, width=4)
    d.text((1300, 1050), "Maßstab 1:2  Index C", font=dc._font(30), fill=0)
    d.text((200, 300), "Bohrung Ø12 H7", font=dc._font(30), fill=0)
    p = tmp_path / "scan.png"
    img.save(p)
    win._set_file("A", str(p))
    wait(app, lambda: win.payload is not None and not win.running)
    win.open_search()
    win.ed_search.setText("Bohrung")
    win.run_search()
    wait(app, lambda: not win.running and win.canvas.search_hits)
    x0, y0, x1, y1 = win.canvas.search_hits[0]
    assert 180 < x0 < 260 and 280 < y0 < 340


def test_comments_pdf_and_xfdf_roundtrip(app, win, tmp_path, monkeypatch):
    import pymupdf
    from PySide6.QtWidgets import QFileDialog
    pdf = str(tmp_path / "zeichnung.pdf")
    d = pymupdf.open()
    pg = d.new_page(width=600, height=400)
    pg.draw_rect((50, 50, 550, 350))
    a = pg.add_rect_annot(pymupdf.Rect(100, 100, 200, 160))
    a.set_border(width=1.5, clouds=1)
    a.set_info(title="Prüfer", content="Wolke: Maß prüfen")
    a.update()
    a = pg.add_line_annot((300, 300), (400, 250))
    a.set_line_ends(0, pymupdf.PDF_ANNOT_LE_CLOSED_ARROW)
    a.update()
    a = pg.add_freetext_annot(pymupdf.Rect(350, 80, 520, 110), "Bohrung entgraten", fontsize=10)
    a.update()
    a = pg.add_text_annot((80, 320), "Bitte Toleranz klären")
    a.set_info(title="Max")
    a.update()
    d.save(pdf)
    win._set_file("A", pdf)
    wait(app, lambda: win.payload is not None and not win.running)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (pdf, ""))
    win.import_comments()
    types = sorted(x["type"] for x in win.anns)
    assert types == ["arrow", "cloud", "text", "text"], types
    k = 200 / 72
    cloud = next(x for x in win.anns if x["type"] == "cloud")
    assert abs(cloud["x"] - 100 * k) < 3 and abs(cloud["y"] - 100 * k) < 3 and cloud["author"] == "Prüfer"
    # Rundreise ueber XFDF
    xf = str(tmp_path / "k.xfdf")
    win._save_dialog = lambda *a: xf
    win.export_xfdf()
    before = [(x["type"], round(x["x"]), round(x["y"])) for x in win.anns]
    win.anns.clear()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (xf, ""))
    win.import_comments()
    after = [(x["type"], round(x["x"]), round(x["y"])) for x in win.anns]
    assert sorted(t for t, _, _ in after) == sorted(t for t, _, _ in before)
    for (t, x, y) in before:
        assert any(t2 == t and abs(x2 - x) <= 2 and abs(y2 - y) <= 2 for t2, x2, y2 in after), (t, x, y, after)


def test_ui_scale_setting(app, win):
    from ui_common import ui_scale_setting
    win.set_ui_scale(1.3)
    assert ui_scale_setting(win.settings) == 1.3 and win.banner.btn_action.isVisible()   # auch auf der Startseite
    win.settings.setValue("ui_scale", "kaputt")
    assert ui_scale_setting(win.settings) == 1.0


def test_english_ui():
    """Oberflaeche auf Englisch: alle Bedienelemente uebersetzt, Bericht und Liste englisch."""
    import subprocess
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    r = subprocess.run([sys.executable, os.path.join(here, "english_check.py")], capture_output=True, text=True,
                       timeout=300)
    assert "ENGLISH-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-2000:]


def test_line_filter_contour_list_and_renumber(app, win, pair, tmp_path):
    compare(app, win, *pair)
    n_all = int((win.payload["res"].a > 0).sum())
    assert not win.sec_lines.isHidden() and win.row_lines.isHidden()
    win.cb_lines.setCurrentIndex(win.cb_lines.findData("custom"))
    assert not win.row_lines.isHidden()
    win.sp_wmin.setValue(3)                                       # nur Linien ab 3 px: Raster und Schraffur weg
    assert "Linienfilter" in win.mode_chip.text() and "●" in win.btn_run.text()   # im Vergleich: mit Vergleichen
    win.start_compute()
    wait(app, lambda: not win.debounce.isActive() and not win.running)
    assert 0 < int((win.payload["res"].a > 0).sum()) < n_all
    path = str(tmp_path / "p.zgmax")
    win._save_dialog = lambda *a: path
    win.project_save(as_new=True)
    data = load_project(path)
    assert data["params"]["lines"] == "custom" and data["params"]["line_min"] == 3
    win.cb_lines.setCurrentIndex(0)
    win.start_compute()
    wait(app, lambda: not win.debounce.isActive() and not win.running)
    assert int((win.payload["res"].a > 0).sum()) == n_all
    win.find_regs()
    wait(app, lambda: not win.running)
    regs = win.payload["regs"]
    assert regs and all("contour" in r for r in regs)
    win.cb_filter.setCurrentIndex(win.cb_filter.findData("geo"))
    shown = win._shown_regs()
    assert all(r["contour"] or r.get("dim") for r in shown) and win.table.rowCount() == len(shown)
    win.cb_filter.setCurrentIndex(win.cb_filter.findData("all"))
    win.table.selectRow(0)
    win._reg_delete()
    assert min(r["nr"] for r in win.payload["regs"]) > 1 or len(regs) == 0
    win.renumber_regs()
    assert sorted(r["nr"] for r in win.payload["regs"]) == list(range(1, len(win.payload["regs"]) + 1))


def test_view_only_line_filter(app, win, pair):
    win._set_file("A", pair[0])
    wait(app, lambda: win.payload is not None and not win.running)
    assert win.view_only and not win.sec_lines.isHidden()
    n_all = int((win.payload["res"].a > 0).sum())
    win.cb_lines.setCurrentIndex(win.cb_lines.findData("custom"))
    win.sp_wmax.setValue(1)                                       # nur dünne Linien: Schraffur bleibt
    wait(app, lambda: not win.debounce.isActive() and not win.running)
    assert 0 < int((win.payload["res"].a > 0).sum()) < n_all


def test_deselect_region(app, win, pair):
    compare(app, win, *pair)
    win.find_regs()
    wait(app, lambda: not win.running)
    win._select_region_nr(win.payload["regs"][0]["nr"])
    assert win.canvas.selected is not None
    win.canvas.show_regs = False                                  # Rahmen ausgeblendet: Klick ins Leere hebt auf
    win.canvas._click(5, 5)
    assert win.canvas.selected is None and not win.table.selectionModel().selectedRows()


def test_undo_change_list(app, win, pair):
    compare(app, win, *pair)
    win.find_regs()
    wait(app, lambda: not win.running)
    n = len(win.payload["regs"])
    assert n >= 2
    win.table.selectRow(0)
    win._reg_delete()
    assert len(win.payload["regs"]) == n - 1
    win.renumber_regs()
    win.undo()
    win.undo()
    assert len(win.payload["regs"]) == n and win.table.rowCount() > 0
    win.redo()
    assert len(win.payload["regs"]) == n - 1
    win._select_region_nr(win.payload["regs"][0]["nr"])
    win.review_set("abgelehnt")
    assert win.payload["regs"][0]["status"] == "abgelehnt"
    win.undo()
    assert win.payload["regs"][0].get("status") != "abgelehnt"
    win.start_compute()                                           # neu verglichen: alte Liste kommt nicht zurück
    wait(app, lambda: not win.running)
    win.undo()
    assert win.payload["regs"] == [] or win.payload["regs_done"] is False


def test_line_filter_vector_pdf_and_hint(app, win, tmp_path):
    from test_core import _pdf_two_weights
    p = str(tmp_path / "w.pdf")
    _pdf_two_weights(p)
    win._set_file("A", p)
    wait(app, lambda: win.payload is not None and not win.running)
    a0 = win.payload["res"].a > 0
    win.cb_lines.setCurrentIndex(win.cb_lines.findData("contours"))
    wait(app, lambda: not win.debounce.isActive() and not win.running)
    a = win.payload["res"].a > 0
    assert win.payload["band"][0] >= 2
    col = a0[:, int(60 * 200 / 72)]                           # duenne senkrechte Linie: weg, dicke bleiben
    assert col.sum() > 0 and a[:, int(60 * 200 / 72) - 3: int(60 * 200 / 72) + 4].sum() < col.sum()
    assert a.sum() > 0.3 * a0.sum()


def test_line_filter_hint_single_weight(app, win, tmp_path):
    from PIL import Image
    import numpy as np
    img = np.full((400, 600), 255, np.uint8)
    img[100:102, 50:550] = 0
    img[200:202, 50:550] = 0
    p = str(tmp_path / "eins.png")
    Image.fromarray(img).save(p)
    win._set_file("A", p)
    wait(app, lambda: win.payload is not None and not win.running)
    win.cb_lines.setCurrentIndex(win.cb_lines.findData("contours"))
    wait(app, lambda: not win.debounce.isActive() and not win.running)
    assert win.banner.isVisible() and "Strichstärken" in win.banner.lbl.text()


def test_shift_constrain_and_copy_view(app, win, pair):
    compare(app, win, *pair)
    c = win.canvas
    c.tool = "line"
    x, y = c._shift_constrain((100, 100), 200, 110)               # fast waagerecht -> waagerecht
    assert abs(y - 100) < 1e-6 and x > 190
    x, y = c._shift_constrain((100, 100), 190, 180)               # fast diagonal -> 45 Grad
    assert abs((x - 100) - (y - 100)) < 1e-6
    c.tool = "ellipse"
    assert c._shift_constrain((0, 0), 50, -20) == (50, -50)       # Kreis
    win.act_legend.setChecked(True)
    win.copy_view()
    img = QApplication.clipboard().image()
    assert not img.isNull() and img.width() >= c.width() and img.height() >= c.height()


def test_page_navigation_and_review_per_page(app, win, tmp_path):
    import pymupdf
    paths = []
    for name, dx in (("a.pdf", 0), ("b.pdf", 30)):
        d = pymupdf.open()
        for i in range(3):
            pg = d.new_page(width=595, height=420)
            pg.draw_rect(pymupdf.Rect(50, 50, 300, 200), width=2)
            pg.draw_circle((400 + dx * (i + 1), 300), 30, width=2)     # je Seite eine Aenderung
        d.save(str(tmp_path / name))
        paths.append(str(tmp_path / name))
    compare(app, win, *paths)
    assert win.act_page_box.isVisible() and win.lbl_page_tb.text() == "/ 3"
    assert not win.act_page_prev.isEnabled() and win.act_page_next.isEnabled()
    win.find_regs()
    wait(app, lambda: not win.running)
    win._select_region_nr(win.payload["regs"][0]["nr"])
    win.review_set("abgelehnt")
    assert "offen" in win.list_pages.item(0).text()
    win.page_step(1)                                                    # Bild ab
    assert win.sp_pa.value() == 2 and win.sp_page_tb.value() == 2
    win.page_timer.stop()
    win.start_compute()
    wait(app, lambda: not win.running)
    assert not win.payload["regs_done"]
    win.sp_page_tb.setValue(1)                                          # Seitenfeld oben
    assert win.sp_pa.value() == 1
    win.page_timer.stop()
    win.start_compute()
    wait(app, lambda: not win.running)
    assert any(r.get("status") == "abgelehnt" for r in win.payload["regs"])   # Pruefstand der Seite 1 zurueck


def test_project_container_embeds_drawings(app, win, pair, tmp_path):
    import shutil
    import zipfile
    work = tmp_path / "work"
    work.mkdir()
    pa, pb = (str(work / os.path.basename(p)) for p in pair)
    shutil.copy(pair[0], pa)
    shutil.copy(pair[1], pb)
    compare(app, win, pa, pb)
    win._ann_created(dict(type="rect", x=100, y=100, x2=300, y2=200, text="", nr=0, color="#e11d48", size=2.0))
    assert win.act_embed.isChecked()                                # Standard: einbetten
    proj = str(tmp_path / "versand.zgmax")
    win._save_dialog = lambda *a: proj
    assert win.project_save(as_new=True)
    with zipfile.ZipFile(proj) as z:
        names = z.namelist()
        data = json.loads(z.read("projekt.json"))
    assert "projekt.json" in names and len([n for n in names if n.startswith("dateien/")]) == 2
    import version
    assert data["app_version"] == version.VERSION
    shutil.rmtree(work)                                             # Empfaenger hat die Zeichnungen nicht
    win._dirty = False
    win.close_document()
    win.project_open(proj)
    wait(app, lambda: win.payload is not None and not win.running)
    assert os.path.isfile(win.path_a) and os.path.basename(win.path_a) == "alt.png"
    assert len(win.anns) == 1
    win.act_embed.setChecked(False)                                 # aus: reines JSON wie bisher
    proj2 = str(tmp_path / "klein.zgmax")
    win._save_dialog = lambda *a: proj2
    assert win.project_save(as_new=True)
    assert not zipfile.is_zipfile(proj2) and json.load(open(proj2, encoding="utf-8"))["format"] == "zgmax"


def test_whats_new_after_update(app, win, monkeypatch):
    from PySide6.QtWidgets import QDialog
    shown = []
    monkeypatch.setattr(QDialog, "exec", lambda self: shown.append(self.windowTitle()) or 0)
    import version
    win.settings.setValue("last_version", "0.1")              # aelter als jede echte Version
    win._announce_update()
    assert win.banner.isVisible() and win.banner.btn_action.isVisible()
    win.banner.btn_action.click()
    assert shown and version.VERSION in shown[0]
    assert win.settings.value("last_version") == version.VERSION
    # alte Nummerierung (2.x = heute 0.5-0.7) gilt als aelter als 0.8
    assert version.version_key("2.2") < version.version_key("0.8")


def test_view_bookmarks(app, win, pair, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    compare(app, win, *pair)
    c = win.canvas
    c.zoom_to(2.0, 500, 520)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Kreis", True))
    win.view_bookmark_add()
    win.act_fit.trigger()
    assert abs(c.scale - 2.0) > 0.5
    win.view_goto(0)
    cx, cy = c.to_img(QPointF(c.width() / 2, c.height() / 2))
    assert abs(c.scale - 2.0) < 0.05 and abs(cx - 500) < 3 and abs(cy - 520) < 3
    win._fill_views_menu(win.menu_views)
    assert "Kreis" in [a.text() for a in win.menu_views.actions()]
    path = str(tmp_path / "v.zgmax")
    win._save_dialog = lambda *a: path
    win.project_save(True)
    assert load_project(path)["page_views"]["1"][0]["name"] == "Kreis"
    win.view_delete(0)
    assert win.page_views["1"] == []


def test_print_area_to_scale(app, win, pair, tmp_path):
    import numpy as np
    from PySide6.QtGui import QImage
    from PySide6.QtPrintSupport import QPrinter
    import pymupdf
    compare(app, win, *pair)
    win.canvas.sel_rects = [(100, 100, 500, 400)]                  # Bereich 400 x 300 px bei 200 dpi
    assert win._print_box("area") == (100, 100, 500, 400)
    win.canvas.zoom_to(2.0, 800, 550)
    vb = win._print_box("view")
    assert vb[2] - vb[0] <= win.canvas.width() / 2 + 2
    out = win.export_render("D", True, False)[100:400, 100:500]
    out = np.ascontiguousarray(out)                 # Zeilenabstand des zusammenhaengenden Arrays (sonst Lesen ausserhalb)
    img = QImage(out.data, 400, 300, out.strides[0], QImage.Format.Format_BGR888).copy()
    pdf = str(tmp_path / "druck.pdf")
    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    pr.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    pr.setOutputFileName(pdf)
    win._print_to(pr, img, 1.0, "100 %")
    with pymupdf.open(pdf) as d:
        text = d[0].get_text()
        assert d.page_count == 1
        if text.strip():                                # Windows (offscreen) schreibt die Schrift als Umrisse
            assert "100 %" in text
        imgs = d[0].get_image_info()
        assert imgs and abs((imgs[0]["bbox"][2] - imgs[0]["bbox"][0]) * 25.4 / 72 - 400 * 25.4 / 200) < 1.0   # 50,8 mm


def test_lost_mouse_release_does_not_stick(app, win, pair):
    """Schluckt ein Dialog das Loslassen, darf keine angefangene Markierung am Mauszeiger kleben."""
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    compare(app, win, *pair)
    c = win.canvas
    win._set_tool("rect")
    pos = QPointF(200, 200)
    press = QMouseEvent(QEvent.Type.MouseButtonPress, pos, c.mapToGlobal(pos), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    c.mousePressEvent(press)
    assert c._drag is not None
    n = len(win.anns)
    pos2 = QPointF(260, 240)
    move = QMouseEvent(QEvent.Type.MouseMove, pos2, c.mapToGlobal(pos2), Qt.MouseButton.NoButton,
                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    c.mouseMoveEvent(move)
    assert c._drag is None and c._ann_prev is None and len(win.anns) == n


def test_manual_menu_reference_up_to_date():
    """Jeder Menuebefehl steht in beiden Anleitungen (Abschnitt wird mit packaging/menu_reference.py erzeugt)."""
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, os.path.join(root, "packaging", "menu_reference.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_review_start_finish_and_protocol(app, win, pair, tmp_path, monkeypatch):
    """Pruefen starten (suchen + erste Aenderung), Pruefung abschliessen mit Protokoll, Pruefsumme, Projekt."""
    from PySide6.QtWidgets import QDialog
    import diffreport as rep
    compare(app, win, *pair)
    win.review_start()
    wait(app, lambda: not win.running)
    assert win.payload["regs_done"] and win.canvas.selected is not None
    assert win.banner.isVisible() and "N = nächste" in win.banner.lbl.text()
    win.review_set("ok")
    win.review_set("abgelehnt")
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    win.settings.setValue("user_name", "Erika Muster")
    pdf = str(tmp_path / "protokoll.pdf")
    win._save_dialog = lambda *a: pdf
    win.review_finish()
    rec = win.current_protocol()
    assert rec and rec["reviewer"] == "Erika Muster" and rep.protocol_valid(rec)
    assert os.path.isfile(pdf) and win.lbl_protocol.isVisible() and "Erika" in win.lbl_protocol.text()
    import pymupdf
    with pymupdf.open(pdf) as d:
        assert rec["hash"][:20] in d[0].get_text().replace("\n", "")
    win._select_region_nr(win.payload["regs"][0]["nr"])          # Stand nach Abschluss geaendert
    win.review_set("abgelehnt" if win.payload["regs"][0].get("status") != "abgelehnt" else "ok")
    assert "seitdem geändert" in win.lbl_protocol.text()
    proj = str(tmp_path / "p.zgmax")
    win._save_dialog = lambda *a: proj
    win.project_save(True)
    data = load_project(proj)
    assert data["protocols"][0]["hash"] == rec["hash"]
    data["protocols"][0]["reviewer"] = "Jemand anders"            # Manipulation wird erkannt
    assert not rep.protocol_valid(data["protocols"][0])


def test_dim_table_and_tolerance(app, win, pair, tmp_path):
    import diffreport as rep
    assert rep.parse_tolerance("Ø20g6") == "g6" and rep.parse_tolerance("40 +0,2/-0,1") == "+0,2/-0,1"
    assert rep.parse_tolerance("12,5 ±0,1") == "±0,1" and rep.parse_tolerance("M8x1,25") == ""
    compare(app, win, *pair)
    win.find_regs()
    wait(app, lambda: not win.running)
    r = win.payload["regs"][0]
    r["text_a"], r["text_b"] = "25 H7", "30 H8"
    rep.dim_changes(win.payload["regs"])
    rows = rep.dim_rows(win.payload["regs"], win.canvas.mm_px)
    assert len(rows) == 1 and rows[0]["tol_a"] == "H7" and rows[0]["tol_b"] == "H8" and rows[0]["tol_changed"]
    for name in ("m.pdf", "m.csv"):
        out = str(tmp_path / name)
        win._save_dialog = lambda *a, out=out: out
        win.export_dim_table()
        assert os.path.getsize(out) > 100
    assert "H8" in open(str(tmp_path / "m.csv"), encoding="utf-8-sig").read()


def test_list_search(app, win, pair):
    compare(app, win, *pair)
    win.find_regs()
    wait(app, lambda: not win.running)
    n = win.table.rowCount()
    nr = win.payload["regs"][-1]["nr"]
    win.ed_reg_search.setText(f"#{nr}")
    assert win.table.rowCount() == 1 and win.table.item(0, 1).text() == str(nr)
    win.ed_reg_search.clear()
    assert win.table.rowCount() == n
    for t, txt in (("text", "Bohrung prüfen"), ("rect", "")):
        win._ann_created(dict(type=t, x=100, y=100, x2=300, y2=200, text=txt, nr=0, color="#e11d48", size=2.0))
    win.ed_ann_search.setText("bohrung")
    assert not win.list_anns.item(0).isHidden() and win.list_anns.item(1).isHidden()
    win.ed_ann_search.clear()
    assert not win.list_anns.item(1).isHidden()


def test_intro_first_start(app, win):
    assert win.start.intro.isVisibleTo(win.start)                 # erster Start (leere Einstellungen)
    btn = [b for b in win.start.intro.findChildren(QPushButton) if b.text() == "Verstanden"][0]
    btn.click()
    assert not win.start.intro.isVisibleTo(win.start) and win.settings.value("intro_done") == "true"
    win.show_intro()
    assert win.start.intro.isVisibleTo(win.start)


def test_batch_folder_compare(app, win, tmp_path, monkeypatch):
    """Ordnervergleich: geaenderte, gleiche und nur einseitig vorhandene Blaetter; Revisionskennung ignorieren."""
    from PIL import Image
    from conftest import draw_sheet
    from ui_dialogs import BatchDialog
    import diffpipe as dp
    da, db, out = tmp_path / "eigen", tmp_path / "lieferant", tmp_path / "out"
    for d in (da, db):
        d.mkdir()
    for name, d, changed in (("1000_A.png", da, False), ("1000_B.png", db, True), ("2000.png", da, False),
                             ("2000.png", db, False), ("3000.png", da, False), ("4000.png", db, False)):
        Image.fromarray(draw_sheet(changed)).save(d / name, dpi=(200, 200))
    pairs, oa, ob = dp.batch_pairs(str(da), str(db), {".png"}, ignore_index=True)
    assert len(pairs) == 2 and oa == ["3000.png"] and ob == ["4000.png"]
    dlg = BatchDialog(win)
    for e, v in zip(dlg.ed, (da, db, out)):
        e.setText(str(v))
    dlg.chk_idx.setChecked(True)
    dlg.chk_img.setChecked(True)
    dlg.start()
    wait(app, lambda: dlg.btn_go.isEnabled(), 120)
    states = {r["name"].split("  ")[0]: r["state"] for r in dlg.results}
    assert states["1000_A.png"] == "changed" and states["2000.png"] == "same"
    assert states["3000.png"] == "only_a" and states["4000.png"] == "only_b"
    assert (out / "uebersicht.pdf").is_file() and (out / "uebersicht.csv").is_file()
    assert (out / "1000_A_diff.png").is_file() and not (out / "2000_diff.png").exists()
    dlg.close()


def test_start_icons_follow_theme(app, win):
    """Dunkles Farbschema: Symbole der Startseite werden hell neu gezeichnet (vorher dunkel auf dunkel)."""
    def brightness():
        img = win.start.card_a.btn.icon().pixmap(32, 32).toImage()
        px = [img.pixelColor(x, y) for x in range(img.width()) for y in range(img.height())]
        ink = [c.lightness() for c in px if c.alpha() > 128]
        return sum(ink) / max(1, len(ink))
    win.set_theme("light")
    light = brightness()
    win.set_theme("dark")
    dark = brightness()
    win.set_theme("light")
    assert dark > light + 80


def test_change_width_filter_and_delete_key(app, win, tmp_path):
    """Aenderungen nach Strichbreite ausklammern (Zeichnung bleibt) und Entf/Backspace loescht die gewaehlte Aenderung
    auch aus dem Bild bzw. im Pruefrundgang; danach geht es mit der naechsten weiter."""
    import cv2
    import numpy as np
    from PySide6.QtTest import QTest
    a = np.full((600, 900), 255, np.uint8)
    cv2.rectangle(a, (100, 100), (400, 400), 0, 6)               # dicke Kontur
    cv2.line(a, (500, 150), (850, 150), 0, 1)                    # duenne Masslinie
    b = a.copy()
    cv2.circle(b, (250, 250), 60, 0, 6)                          # neu: dicke Bohrung
    cv2.line(b, (500, 300), (850, 300), 0, 1)                    # neu: duenne Linie
    pa, pb = str(tmp_path / "a.png"), str(tmp_path / "b.png")
    cv2.imwrite(pa, a)
    cv2.imwrite(pb, b)
    compare(app, win, pa, pb)
    win.find_regs()
    wait(app, lambda: not win.running)
    shown = lambda: [r for r in win._shown_regs()]               # noqa: E731
    sws = sorted(r["sw"] for r in shown())
    assert len(sws) == 2 and sws[0] < 3 < sws[1]
    win.s_regw_min.spin.setValue(4)
    assert len(shown()) == 1 and shown()[0]["sw"] > 4 and win.canvas.visible_nrs == {shown()[0]["nr"]}
    win.s_regw_min.spin.setValue(0)
    win.s_regw_max.spin.setValue(3)
    assert len(shown()) == 1 and shown()[0]["sw"] < 3
    win.s_regw_max.spin.setValue(0)
    assert win.payload["res"].ob.any()                            # Zeichnung/Vergleich unveraendert
    win.review_start()
    wait(app, lambda: not win.running)
    first = win.canvas.selected
    assert first is not None
    win.canvas.setFocus()
    QTest.keyClick(win.canvas, Qt.Key.Key_Backspace)              # Mac-Taste "delete"
    app.processEvents()
    nrs = [r["nr"] for r in win.payload["regs"]]
    assert first not in nrs and win.canvas.selected in nrs        # geloescht, naechste gewaehlt
    win.undo()
    assert first in [r["nr"] for r in win.payload["regs"]]


def test_pasted_image_options_and_copy_view_menu(app, win, pair):
    """Eingefuegtes Bild: keine Farb-/Werkzeugleiste. Kontextmenue ohne Auswahl bietet "In die Zwischenablage (wie
    angezeigt)"; im Speichern-Menue steht es direkt nach "Als Bild speichern"."""
    from PySide6.QtGui import QImage, QColor
    from PySide6.QtWidgets import QMenu
    compare(app, win, *pair)
    img = QImage(40, 30, QImage.Format.Format_RGB32)
    img.fill(QColor("red"))
    QApplication.clipboard().setImage(img)
    try:
        win.paste()
        app.processEvents()
        assert win.anns[-1]["type"] == "image" and win.canvas.ann_selected == len(win.anns) - 1
        assert win.opt_ann.isHidden() and win.chk_keep_tool.isHidden()
    finally:
        QApplication.clipboard().clear()
    win._set_tool("hand")
    win.canvas.ann_selected = None
    import drawing_viewer as vw
    seen = []

    class Menu(QMenu):                                            # zeigt nichts an, merkt sich die Eintraege
        def exec(self, *a):
            seen.extend(self.actions())
    orig, vw.QMenu = vw.QMenu, Menu
    try:
        win._canvas_menu(win.mapToGlobal(win.rect().center()))
    finally:
        vw.QMenu = orig
    assert win.act_copy_view in seen
    menu = [a for a in win.findChildren(QMenu) if win.act_export_img in a.actions()][0].actions()
    assert menu.index(win.act_copy_view) == menu.index(win.act_export_img) + 1


def test_no_banner_after_compare(app, win, pair):
    """Nach dem Vergleich kein blauer Hinweisbalken (nur Statusleiste); "Pruefen starten" bleibt in Liste und Menue."""
    compare(app, win, *pair)
    for _ in range(20):
        app.processEvents()
    assert not win.banner.isVisible()
    assert "Prüfen starten" in win.statusBar().currentMessage() or win.act_review_start.isEnabled()


def _sharp_pdf(tmp_path, name="t.pdf", rot=0.0, dx=0.0, dy=0.0, extra=False):
    """Testzeichnung als PDF; B-Fassung: um rot Grad gedreht und um dx/dy verschoben, extra = zusaetzliche Linie."""
    import math
    import pymupdf
    pa = str(tmp_path / name)
    d = pymupdf.open()
    pg = d.new_page(width=842, height=595)
    c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    T = lambda x, y: (421 + (x - 421) * c - (y - 297) * s_ + dx, 297 + (x - 421) * s_ + (y - 297) * c + dy)  # noqa: E731
    m = pymupdf.Matrix(1, 1).prerotate(rot)
    for i in range(8):
        pg.insert_text(T(60, 80 + i * 12), f"Hinweis {i}: Bohrung 6 H7", fontsize=6, morph=(pymupdf.Point(T(60, 80 + i * 12)), m))
    rnd = __import__("random").Random(7)                          # unregelmaessig: Ausrichtung rastet eindeutig ein
    for _ in range(60):
        x, y = rnd.uniform(40, 800), rnd.uniform(140, 560)
        pg.draw_line(T(x, y), T(x + rnd.uniform(-120, 120), y + rnd.uniform(-90, 90)), width=rnd.choice((0.4, 0.7, 1.2)))
    for i in range(12):
        pg.draw_circle(T(500 + 25 * (i % 4), 60 + 25 * (i // 4)), 8, width=0.5)
    if extra:
        pg.draw_line(T(100, 120), T(400, 120), width=0.8)
    d.save(pa)
    d.close()
    return pa


def _sharp_wait(app, c, timeout=10):
    import time
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents()
        c.repaint()
        if not c._sharp_todo and not c._sharp_timer.isActive() and not c._sharp_rest.isActive():
            break
        time.sleep(0.02)


def _sharp_check(c, kind, max_err):
    """Kachel mit der meisten Tinte, auf Bildaufloesung verkleinert, liegt deckungsgleich auf dem normalen Bild:
    beste Verschiebung (0, 0), mittlere Abweichung klein."""
    import cv2
    import numpy as np
    import ui_canvas_sharp as ucs
    tiles = [(k, t) for k, t in c._sharp_tiles.items() if k[0] == kind and t["img"] is not None]
    assert tiles, kind
    k, t = max(tiles, key=lambda kt: (255 - c.sharp_array(kt[1]["img"])).sum())
    q = k[1]
    assert q == 4.0                                               # ganzzahlige Stufe: Kachel = 64 Bildpixel
    n = ucs.TILE // 4
    x0, y0 = k[2] * n, k[3] * n
    small = cv2.resize(c.sharp_array(t["img"]), (n, n), interpolation=cv2.INTER_AREA).astype(int)
    h, w = c.shape
    best = None
    for sy in range(-2, 3):
        for sx in range(-2, 3):
            if x0 + sx < 0 or y0 + sy < 0 or x0 + sx + n > w or y0 + sy + n > h:
                continue
            ref = c._layer(kind, 0, y0 + sy, y0 + sy + n, x0 + sx, x0 + sx + n).astype(int)
            e = np.abs(small - ref).mean()
            if best is None or e < best[0]:
                best = (e, sx, sy)
    assert best[1:] == (0, 0) and best[0] < max_err, (kind, best)


def test_sharp_pdf_zoom(app, win, tmp_path):
    """Stark gezoomte PDF: sichtbarer Ausschnitt wird aus der Datei in Kacheln scharf nachgerendert (nur Anzeige),
    deckungsgleich mit dem normalen Bild."""
    import ui_canvas_sharp as ucs
    pa = _sharp_pdf(tmp_path)
    win._set_file("A", pa)
    wait(app, lambda: win.payload is not None and not win.running)
    c = win.canvas
    assert c.vector_src and c.vector_src["path"] == pa and c.vector_src_b is None
    c.zoom_to(4.0, 300, 220)
    _sharp_wait(app, c)
    tiles = {k: t for k, t in c._sharp_tiles.items() if t["img"] is not None}
    assert tiles and all(k[1] >= ucs.SHARP_FROM for k in tiles)
    assert max(t["img"].width() for t in tiles.values()) >= ucs.TILE   # Bildschirmaufloesung, nicht die 200 dpi
    _sharp_check(c, "A", 8)
    c.invert = True                                                # dunkle Ansicht: umgekehrte Kachel bei Bedarf
    c.repaint()
    assert any(t["inv"] is not None for t in tiles.values())
    c.invert = False
    # Verschieben: vorhandene Kacheln bleiben, nur neue kommen dazu
    before = set(c._sharp_tiles)
    c.pan(-1500, 0)
    _sharp_wait(app, c)
    assert before & set(c._sharp_tiles) and set(c._sharp_tiles) - before
    win.cb_lines.setCurrentIndex(win.cb_lines.findData("contours"))
    win.start_compute()
    wait(app, lambda: not win.running)
    assert c.vector_src is None and not c._sharp_tiles             # Linienfilter: Bild weicht von der PDF ab


def test_compare_keeps_new_line_next_to_shifted(app, win, tmp_path):
    """Neue Linie neben verschobenem/gedrehtem Inhalt: Sie bleibt als "nur B" an ihrer Stelle. Frueher verschob die
    Objekt-Suche den ganzen Unterschiedsbereich mit und die Linie fehlte im Ergebnis oder lag versetzt."""
    import numpy as np
    pa = _sharp_pdf(tmp_path, "a.pdf")
    pb = _sharp_pdf(tmp_path, "b.pdf", rot=0.4, dx=9, dy=-6, extra=True)
    compare(app, win, pa, pb)
    r = win.payload["res"]
    s = r.ob.shape[1] / 842                                          # Pixel je Punkt
    y = round(120 * s)
    band = r.ob[y - 4:y + 5, round(110 * s):round(390 * s)]
    assert band.any(axis=0).mean() > 0.9                             # fast ueber die ganze Laenge vorhanden
    assert not r.ob[y - 40:y - 8, round(110 * s):round(390 * s)].any(axis=0).mean() > 0.3   # nicht versetzt


def test_sharp_pdf_compare(app, win, tmp_path):
    """Vergleich zweier PDF: Neu (B, verschoben und leicht gedreht ausgerichtet), Ueberlagerungen und Schieber
    werden ebenfalls scharf gerendert und liegen auf dem normalen Bild."""
    import numpy as np
    pa = _sharp_pdf(tmp_path, "a.pdf")
    pb = _sharp_pdf(tmp_path, "b.pdf", rot=0.4, dx=9, dy=-6, extra=True)
    compare(app, win, pa, pb)
    c = win.canvas
    assert c.vector_src and c.vector_src_b and c.vector_src_b["T"] != ((1, 0, 0), (0, 1, 0))
    for mode, err in (("B", 10), ("D", 45), ("O", 45), ("N", 45), ("R", 45)):
        win._set_mode(mode)
        c.zoom_to(4.0, 600, 500)
        _sharp_wait(app, c)
        _sharp_check(c, mode, err)
    win._set_mode("D")                 # nichts geht verloren: Kachel mit "nur B" zeigt blau oder das normale Bild
    c.zoom_to(4.0, 600, 500)
    _sharp_wait(app, c)
    blue = 0
    for k, t in c._sharp_tiles.items():
        if k[0] != "D":
            continue
        x0, y0 = k[2] * 64, k[3] * 64
        if c.res.ob[y0:y0 + 64, x0:x0 + 64].sum() > 6:
            blue += 1
            assert t["parts"] is None or 4 in np.unique(t["parts"][1])
    assert blue and any(t["parts"] is not None for k, t in c._sharp_tiles.items() if k[0] == "D")
    win._set_mode("S")                                             # Schieber: A links, B rechts
    c.zoom_to(4.0, 600, 500)
    _sharp_wait(app, c)
    kinds = {k[0] for k in c._sharp_tiles}
    assert {"A", "B"} <= kinds
    for mode in ("Y", "K"):                                        # Nebeneinander, Blinken: A und B scharf
        c._sharp_tiles.clear()
        win._set_mode(mode)
        c.zoom_to(4.0, 600, 500)
        _sharp_wait(app, c)
        if mode == "K":
            c.blink_b = not c.blink_b
            c.repaint()
            _sharp_wait(app, c)
        assert {"A", "B"} <= {k[0] for k in c._sharp_tiles}, mode


def test_sharp_off_after_edit(app, win, tmp_path):
    """Ausschnitt verschoben: kein scharfes Nachrendern mehr (es zeigte den alten Inhalt an der alten Stelle);
    nach Rueckgaengig wieder an. Lupe und schwebender Ausschnitt fordern keine Kacheln an."""
    pa = _sharp_pdf(tmp_path)
    win._set_file("A", pa)
    wait(app, lambda: win.payload is not None and not win.running)
    c = win.canvas
    src = c.vector_src
    assert src
    c.zoom_to(4.0, 300, 220)
    _sharp_wait(app, c)
    assert c._sharp_tiles
    win._apply_move((100, 200, 400, 400), 50, 30, False)
    assert win._edit_ver == 1 and c.vector_src is None and not c._sharp_tiles
    c.repaint()
    assert not c._sharp_todo
    win.undo()
    assert win._edit_ver == 0 and c.vector_src == src
    win._sel_move(100, 200, 300, 200)                               # schwebender Ausschnitt: nur Rasterbild
    c._sharp_tiles.clear()
    c.repaint()
    assert not c._sharp_todo
    c.float = None
    c._sharp_drawonly = True
    c.repaint()
    assert not c._sharp_todo
    c._sharp_drawonly = False


def test_sharp_reopens_changed_file(app, win, tmp_path):
    """Datei auf der Platte geaendert und neu geladen: Quelle traegt den neuen Stand, Kacheln kommen neu."""
    import os
    pa = _sharp_pdf(tmp_path)
    win._set_file("A", pa)
    wait(app, lambda: win.payload is not None and not win.running)
    st = win.canvas.vector_src["stamp"]
    assert st == (os.stat(pa).st_mtime_ns, os.stat(pa).st_size)


def test_revision_table_check():
    """Revisionstabelle: neuer Eintrag erkannt, fehlender Eintrag und unpassender Index als Warnung."""
    import diffreport as rep
    A = [(100, 50, 140, 60, "A"), (150, 50, 230, 60, "01.02.2025"), (240, 50, 400, 60, "Erstausgabe"),
         (100, 70, 140, 80, "B"), (150, 70, 230, 80, "10.06.2026 Bohrung geändert")]
    B = A + [(100, 90, 140, 100, "C"), (150, 90, 230, 100, "20.10.2026"), (240, 90, 400, 100, "Nut ergänzt")]
    ea, eb = rep.revision_entries(A), rep.revision_entries(B)
    assert [e["index"] for e in ea] == ["A", "B"] and eb[-1]["text"] == "Nut ergänzt"
    new, notes = rep.revision_check(ea, eb, "B", "C", 3)
    assert [e["index"] for e in new] == ["C"] and not any("WARNUNG" in n for n in notes)
    new, notes = rep.revision_check(ea, ea, "B", "B", 3)            # geaendert, aber kein neuer Eintrag
    assert not new and any("keinen neuen Eintrag" in n for n in notes)
    new, notes = rep.revision_check(ea, eb, "B", "B", 3)            # neuester Eintrag C, Schriftfeld noch B
    assert any("passt nicht" in n for n in notes)
    assert rep.revision_check([], [], "?", "?", 0)[1] == [rep.tr("Keine Revisionstabelle erkannt.")]


def test_big_sheet_hint(app, win, tmp_path):
    """Sehr grosses Blatt: Hinweis mit Knopf fuer geringere Aufloesung (PDF), Neuberechnung mit dieser dpi."""
    import pymupdf
    import diffpipe as dp
    pa = str(tmp_path / "a0.pdf")
    d = pymupdf.open()
    d.new_page(width=3370, height=2384).insert_text((100, 100), "A0", fontsize=40)
    d.save(pa)
    d.close()
    assert dp.lighter_dpi(pa, 1, 400) == 200 and dp.lighter_dpi(pa, 1, 200) is None
    win.sp_dpi.setValue(400)
    win._set_file("A", pa, compute=False)
    assert win.banner.isVisible() and win.banner.btn_action.isVisible() and "200" in win.banner.btn_action.text()


def test_ocr_wrapper_single_threaded(monkeypatch):
    """Texterkennung: zusammenhaengendes Bild; am Mac dabei einfaediges OpenCV (Absturz auf Apple-Chip), auf anderen
    Systemen bleibt die Zahl der Rechenkerne unangetastet (Umstellen waehrend fremder Berechnungen stuerzt ab)."""
    import cv2
    import numpy as np
    import diffreport as rep
    for single in (True, False):
        monkeypatch.setattr(rep._SafeOcr, "SINGLE", single)
        seen = []
        eng = rep._SafeOcr(lambda img: (seen.append((cv2.getNumThreads(), img.flags["C_CONTIGUOUS"])), (None, 0))[1])
        before = cv2.getNumThreads()
        eng(np.zeros((40, 80), np.uint8)[:, ::2])                 # nicht zusammenhaengend
        assert seen == [(1 if single else before, True)] and cv2.getNumThreads() == before


def test_changed_text_reuses_read_text(app, win, pair, monkeypatch):
    """„Geaenderten Text finden“ liest Text und Masse in einem Schritt; Text der Textsuche wird wiederverwendet (nur
    senkrechte Lagen werden noch erkannt), schon gelesene Aenderungen werden nicht erneut gelesen."""
    import diffreport as rep
    monkeypatch.setattr(rep, "ocr_available", lambda: True)
    monkeypatch.setattr(win, "ensure_ocr", lambda *a: True)
    calls = []
    monkeypatch.setattr(rep, "ocr_any_orientation", lambda img, min_score=0.55, rots=(0, 1, 3): calls.append(rots) or [])
    compare(app, win, *pair)
    win.find_regs()
    wait(app, lambda: not win.running)
    regs = [r for r in win.payload["regs"] if r["typ"] != "verschoben"]
    r0 = regs[0]
    for side, txt in (("A", "Ø20 H7"), ("B", "Ø22 H7")):        # wie von der Textsuche gelesen (Datei-Koordinaten)
        ox, oy = win.origin
        win.cache[win._text_key(side)[0]] = [(r0["x"] + ox, r0["y"] + oy, r0["x"] + ox + 30, r0["y"] + oy + 10, txt)]
    win.run_text()
    wait(app, lambda: not win.running)
    assert calls and all(c == (1, 3) for c in calls)            # waagerecht kam aus dem Cache
    assert r0["text_a"] == "Ø20 H7" and r0["text_b"] == "Ø22 H7" and r0["dim"]
    n = len(calls)
    win.run_text()                                              # zweiter Lauf: nichts mehr zu lesen
    wait(app, lambda: not win.running)
    assert len(calls) == n
    assert not hasattr(win, "act_dims")


def test_background_text_recognition(app, win, pair):
    """Nach dem Laden liest ein eigener Prozess den Text beider Zeichnungen; die Textsuche nimmt ihn ohne neuen Lauf."""
    import diffreport as rep
    import ocrservice
    if not rep.ocr_available():
        pytest.skip("Texterkennung nicht installiert")
    compare(app, win, *pair)
    win.settings.setValue("bg_text", True)
    for p in pair:                                               # wie mit ausgeblendeten PDF-Ebenen: andere Fassung
        win.cache["gk_" + str(p)] = ("andere Fassung",)
    try:
        win._bg_text_start()
        keys = set(win._bg_keys)
        assert len(keys) == 6                                     # Alt und Neu, je waagerecht, senkrecht, schraeg
        assert win.lbl_bg_text.isVisibleTo(win) and "%" in win.lbl_bg_text.text()
        wait(app, lambda: (win._bg_text_poll() or True) and not win._bg_keys, timeout=180)
        assert not win.lbl_bg_text.isVisibleTo(win)
        for side in ("A", "B"):
            assert ocrservice.vkey(win._text_key(side)[0]) in win.cache
            assert ocrservice.skey(win._text_key(side)[0]) in win.cache
        for side in ("A", "B"):
            lines = win.cache[win._text_key(side)[0]]
            assert any("MASS" in l[4].upper() for l in lines), lines
        win.open_search()
        win.ed_search.setText("MASS")
        win.run_search()
        assert not win.running and win.canvas.search_hits         # sofort, ohne Lesen im Programm
        assert all(win.cache["gk_" + str(p)] == ("andere Fassung",) for p in pair)   # Vergleichsbild unberuehrt
        win.find_regs()
        wait(app, lambda: not win.running)
        calls = []
        orig = rep.ocr_any_orientation
        rep.ocr_any_orientation = lambda *a, **k: calls.append(1) or orig(*a, **k)
        try:
            win.run_text()                                        # alles schon gelesen: keine eigene Erkennung
            wait(app, lambda: not win.running)
        finally:
            rep.ocr_any_orientation = orig
        assert not calls
    finally:
        win.settings.setValue("bg_text", False)
        ocrservice.stop()


def test_autosave_no_false_restore_prompt(app, win, pair, monkeypatch):
    """Keine Wiederherstellen-Frage ohne Grund: ohne Markierungen keine Sicherung, nach dem Schliessen kommt keine
    zurueck, alte Sicherungen ohne Inhalt werden still entfernt, beim Beenden verschwinden alle dieses Laufs."""
    import glob
    import json as _json
    import ui_features
    from ui_common import app_data_dir
    compare(app, win, *pair)
    win._dirty = True
    win.autosave()
    assert not os.path.exists(win._autosave_path())               # nur Ansicht geaendert: nichts zu sichern
    win.anns.append({"type": "text", "x": 10, "y": 10, "text": "Hinweis"})
    win.autosave()
    assert os.path.exists(win._autosave_path())
    win._closed = True                                             # wie nach closeEvent
    win.clear_autosave()
    win.autosave()
    assert not os.path.exists(win._autosave_path())
    win._closed = False
    win.autosave()
    ui_features.FeaturesMixin.clear_process_autosaves()             # normales Beenden
    assert not glob.glob(os.path.join(app_data_dir(), f"wiederherstellen-{os.getpid()}-*"))
    empty = os.path.join(app_data_dir(), "wiederherstellen-999999999-1.zgmax")   # Prozess laeuft nicht mehr
    with open(empty, "w", encoding="utf-8") as f:
        _json.dump({"annotations": [], "zones": [], "regions": None}, f)
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a) or QMessageBox.StandardButton.No)
    monkeypatch.setattr(ui_features.FeaturesMixin, "_autosave_checked", False, raising=False)
    win.check_autosave()
    assert not asked and not os.path.exists(empty)


def test_settings_dialog(app, win):
    """Einstellungen an einer Stelle: Darstellung, Name, Texterkennung im Hintergrund, alle Einstellungen."""
    from ui_dialogs import SettingsDialog
    d = SettingsDialog(win)
    d.cb_theme.setCurrentIndex(d.cb_theme.findData("dark"))
    d.ed_name.setText("Erika Muster")
    d.chk_expert.setChecked(not win.act_expert.isChecked())
    want = d.chk_expert.isChecked()
    d.accept()
    assert win.theme_mode == "dark" and win.settings.value("user_name") == "Erika Muster"
    assert win.act_expert.isChecked() == want
    win.set_theme("auto")
    win.act_expert.setChecked(False)
    texts = [a.text() for m in win.menuBar().actions() for a in m.menu().actions()]
    assert tr_("Einstellungen …") in texts and tr_("Darstellung") not in texts


def tr_(s):
    from i18n import tr
    return tr(s)


def test_cloud_and_shapes_share_button(app, win):
    """Wolke, Rahmen, Ellipse ... teilen sich einen Knopf; er zeigt das zuletzt gewaehlte Werkzeug und merkt es sich."""
    b = win.group_buttons["cloud"]
    assert all(win.group_buttons[k] is b for k in ("rect", "ellipse", "line", "polyline", "polygon"))
    win._set_tool("ellipse")
    assert b.defaultAction() is win.tool_actions["ellipse"]
    assert win.settings.value("palette_cloud") == "ellipse"
    win._set_tool("cloud")


def test_search_reads_in_process_without_touching_compare_image(app, win, pair):
    """Ohne Hintergrund: die Suche laesst den Erkennungsprozess die Seite selbst laden (nur waagerecht, einmal) und
    ersetzt das Bild des Vergleichs nicht."""
    import diffreport as rep
    import ocrservice
    if not rep.ocr_available():
        pytest.skip("Texterkennung nicht installiert")
    compare(app, win, *pair)
    for p in pair:
        win.cache["gk_" + str(p)] = ("andere Fassung",)
    try:
        win.open_search()
        win.cb_search_in.setCurrentIndex(win.cb_search_in.findData("B"))
        win.ed_search.setText("MASS")
        win.run_search()
        wait(app, lambda: not win.running and win.canvas.search_hits, timeout=120)
        key = win._text_key("B")[0]
        assert key in win.cache and ocrservice.vkey(key) not in win.cache      # nur waagerecht
        assert win.cache["gk_" + str(pair[1])] == ("andere Fassung",)
    finally:
        ocrservice.stop()


def test_index_check_uses_read_text(app, win, pair, monkeypatch):
    """„Index und Revisionstabelle pruefen“ nimmt den schon gelesenen Text (Hintergrund, Textsuche) und erkennt
    nichts mehr selbst."""
    import diffreport as rep
    monkeypatch.setattr(rep, "ocr_available", lambda: True)
    monkeypatch.setattr(win, "ensure_ocr", lambda *a: True)
    for name in ("ocr_image", "ocr_lines", "ocr_any_orientation"):
        monkeypatch.setattr(rep, name, lambda *a, **k: (_ for _ in ()).throw(AssertionError("Texterkennung")))
    compare(app, win, *pair)
    ox, oy = win.origin
    for side, idx, rows in (("A", "A", ["A 01.10.2026 Erstausgabe"]),
                            ("B", "B", ["A 01.10.2026 Erstausgabe", "B 20.10.2026 Kreis ergaenzt"])):
        ln = [(1400 + ox, 1000 + oy, 1420 + ox, 1020 + oy, idx)]
        ln += [(900 + ox, 800 + i * 30 + oy, 1300 + ox, 820 + i * 30 + oy, t) for i, t in enumerate(rows)]
        win.cache[win._text_key(side)[0]] = ln
    win.run_index()
    wait(app, lambda: not win.running)
    info = win.index_info
    assert info["index_a"] == "A" and info["index_b"] == "B"
    assert [e["index"] for e in info["revisions_new"]] == ["B"]


def test_drop_targets_when_open(app, win, pair, tmp_path):
    """Datei hineinziehen, waehrend schon etwas offen ist: Ziele statt sofort neues Fenster; A/B ersetzen."""
    import shutil
    c = tmp_path / "rev_c.png"
    shutil.copy(pair[1], c)
    win._set_file("A", pair[0])
    wait(app, lambda: win.payload is not None and not win.running)
    keys = [t[0] for t in win._drop_targets([str(c)])]
    assert keys == ["window", "replace", "A", "B"]
    win.drop_overlay.open([str(c)], win._drop_targets([str(c)]))
    assert win.drop_overlay.isVisible() and len(win.drop_overlay.cards) == 4
    win.drop_overlay.hide()
    win._drop_chosen("B", [str(c)])                               # Einzelansicht -> Vergleich mit der neuen Datei
    wait(app, lambda: not win.view_only and win.payload is not None and not win.running)
    assert win.path_a == pair[0] and win.path_b == str(c)
    win._drop_chosen("A", [pair[1]])                              # im Vergleich: A ersetzen
    wait(app, lambda: win.path_a == pair[1] and not win.running)
    assert win.path_b == str(c)
    assert [t[0] for t in win._drop_targets([pair[0], pair[1]])] == ["window", "replace"]


def test_text_search_all_pages(app, win, tmp_path, monkeypatch):
    """Suche ueber alle Seiten eines PDFs (4 Seiten): Treffer aller Seiten zaehlen (PDF-Text, Seite ohne Text ueber die
    Texterkennung), F3/Enter springt ueber Seitengrenzen, rueckwaerts auf den letzten Treffer der Seite."""
    import pymupdf
    import diffreport as rep
    import ocrservice
    p = str(tmp_path / "drei.pdf")
    d = pymupdf.open()
    for i, texts in enumerate((["Bohrung 25 H7", "Bohrung entgratet"], [], ["Schnitt A-A"], ["Bohrung 8"])):
        pg = d.new_page(width=600, height=400)
        for k in range(10):
            pg.draw_line((20 + k * 40, 30), (20 + k * 40, 350))
        for j, t in enumerate(texts):
            pg.insert_text((100 + 200 * j, 200), t, fontsize=14)
    d.save(p)
    d.close()
    win.settings.setValue("bg_text", False)                    # kein Lesen im Hintergrund
    monkeypatch.setattr(rep, "ocr_available", lambda: True)
    asked = []

    def fake_lines(key, src=None, **k):                         # Seite 2 hat keinen PDF-Text: „Texterkennung“
        asked.append(key[2])
        return [(300, 300, 500, 340, "Bohrung aus Scan")] if key[2] == 2 else []
    monkeypatch.setattr(ocrservice, "lines", fake_lines)
    win._set_file("A", p)
    wait(app, lambda: win.payload is not None and not win.running)
    win.open_search()
    assert not win.chk_search_all.isHidden()
    win.chk_search_all.setChecked(True)
    win.ed_search.setText("bohrung")
    win.run_search()
    wait(app, lambda: not win.running and win._search_counts is not None and win.canvas.search_hits)
    assert asked == [2]
    assert win._search_counts == {1: 2, 2: 1, 3: 0, 4: 1}
    assert win.lbl_search.text() == "1 von 2 auf Seite 1 · 4 auf 3 Seiten"
    win.search_step(1)
    assert win.canvas.search_cur == 1 and win.sp_pa.value() == 1
    win.search_step(1)                                          # Ende der Seite: weiter auf Seite 2
    wait(app, lambda: win.sp_pa.value() == 2 and not win.running and not win.page_timer.isActive()
         and win.canvas.search_hits)
    assert win.lbl_search.text() == "1 von 1 auf Seite 2 · 4 auf 3 Seiten"
    win.search_step(1)                                          # Seite 3 ohne Treffer wird uebersprungen
    wait(app, lambda: win.sp_pa.value() == 4 and not win.running and not win.page_timer.isActive()
         and win.canvas.search_hits)
    win.search_step(1)                                          # im Kreis zurueck auf Seite 1
    wait(app, lambda: win.sp_pa.value() == 1 and not win.running and not win.page_timer.isActive()
         and win.canvas.search_hits)
    assert win.canvas.search_cur == 0
    win.search_step(-1)                                         # rueckwaerts: letzter Treffer von Seite 4
    wait(app, lambda: win.sp_pa.value() == 4 and not win.running and not win.page_timer.isActive()
         and win.canvas.search_hits)
    win.search_step(-1)                                         # Seite 4 hat nur einen Treffer -> Seite 2
    wait(app, lambda: win.sp_pa.value() == 2 and not win.running and not win.page_timer.isActive()
         and win.canvas.search_hits)
    win.search_step(-1)
    wait(app, lambda: win.sp_pa.value() == 1 and not win.running and not win.page_timer.isActive()
         and win.canvas.search_hits)
    assert win.canvas.search_cur == 1                           # letzter Treffer der Seite
    win.chk_search_all.setChecked(False)                        # nur die Seite: Treffer im Kreis auf Seite 1
    win.canvas.search_cur = 1
    win.search_step(1)
    assert win.canvas.search_cur == 0 and win.sp_pa.value() == 1
    assert win.lbl_search.text() == "1 von 2"
    win.close_search()
    one = str(tmp_path / "eine.pdf")                            # einseitige Datei: kein Haken
    d = pymupdf.open()
    d.new_page().insert_text((100, 100), "Bohrung", fontsize=14)
    d.save(one)
    d.close()
    win._set_file("A", one)
    wait(app, lambda: win.path_a == one and win.payload is not None and not win.running)
    win.open_search()
    assert win.chk_search_all.isHidden()


def test_disabled_menu_items_greyed(app):
    """Windows/Linux zeichnen Menues selbst (nicht das System wie am Mac): deaktivierte Eintraege muessen grau sein,
    in beiden Farbschemata."""
    from PySide6.QtWidgets import QMenu
    from ui_theme import apply_theme
    try:
        for mode in ("light", "dark"):
            apply_theme(app, mode)
            m = QMenu()
            on, off = m.addAction("Aktiv XXXX"), m.addAction("Inaktiv XXXX")
            off.setEnabled(False)
            m.popup(m.pos())
            app.processEvents()
            img = m.grab().toImage()

            def ink(act):
                g = m.actionGeometry(act)
                vals = [img.pixelColor(x, y).lightness() for x in range(g.left() + 5, g.right() - 5)
                        for y in range(g.top() + 2, g.bottom() - 2)]
                return min(vals) if mode == "light" else max(vals)     # Schrift: dunkelster bzw. hellster Punkt
            assert abs(ink(on) - ink(off)) > 60, (mode, ink(on), ink(off))
            m.close()
    finally:
        apply_theme(app, "auto")


def test_quickstart_preview_and_handover(app, tmp_path, monkeypatch):
    """Schneller Start: Sofortvorschau zeigt das Bild ohne Rechenkern; ein zweiter Aufruf gibt seine Dateien an das
    laufende Programm (und endet), statt selbst zu starten."""
    import subprocess
    import sys
    import cv2
    import numpy as np
    import quickstart as qs
    img = np.full((300, 400, 3), 255, np.uint8)
    cv2.line(img, (20, 20), (380, 280), (0, 0, 0), 3)
    p = tmp_path / "bild.png"
    cv2.imwrite(str(p), img)
    pv = qs.preview(str(p))
    try:
        from PySide6.QtWidgets import QLabel
        lbl = pv.findChild(QLabel)
        assert pv.isVisible() and lbl.pixmap() is not None and not lbl.pixmap().isNull()
    finally:
        pv.close()
    assert qs.preview(str(tmp_path / "fehlt.png")) is None
    name = f"zgmax-test-{os.getpid()}"
    monkeypatch.setattr(qs, "SERVER", name)
    got = []
    srv = qs.serve(got.append)
    assert srv is not None
    try:
        env = dict(os.environ, USER=name[6:], USERNAME=name[6:], QT_QPA_PLATFORM="offscreen")
        env.pop("ZGMAX_EIGENE_INSTANZ", None)
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import quickstart as qs; "
                "from PySide6.QtCore import QCoreApplication; a = QCoreApplication([]); "
                "print('OK' if qs.hand_over(sys.argv[2:]) else 'NEIN')")
        prog = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "programm")
        proc = subprocess.Popen([sys.executable, "-c", code, prog, str(p)], env=env, stdout=subprocess.PIPE, text=True)
        wait(app, lambda: proc.poll() is not None, timeout=30)
        assert proc.stdout.read().strip() == "OK" and got == [[str(p)]]
    finally:
        srv.close()
    # ohne laufendes Programm: nicht uebergeben
    monkeypatch.setattr(qs, "SERVER", name + "-keins")
    assert qs.hand_over([str(p)], timeout=100) is False


def test_cache_released_and_jobs_deleted(app, win, pair, tmp_path):
    """Nach dem Wechsel einer Datei bleiben die Bilder der alten nicht im Speicher; beendete Berechnungen werden
    geloescht statt bis zum Fensterende gesammelt."""
    import shutil
    from ui_widgets import Job
    c = tmp_path / "rev_c.png"
    shutil.copy(pair[1], c)
    compare(app, win, *pair)
    assert "g_" + pair[1] in win.cache
    win._set_file("B", str(c))
    wait(app, lambda: win.path_b == str(c) and not win.running)
    assert "g_" + pair[1] not in win.cache and "gk_" + pair[1] not in win.cache
    assert "g_" + pair[0] in win.cache and "g_" + str(c) in win.cache
    for _ in range(5):
        app.processEvents()
    assert len(win.findChildren(Job)) <= 1                        # fruehere Jobs sind weg


def test_window_geometry_remembered(app, win):
    """Fensterlage merken und wiederherstellen; eine Lage ausserhalb aller Bildschirme wird verworfen."""
    import quickstart as qs
    st = win.settings
    win.setGeometry(120, 90, 1100, 700)
    qs.save_window(win, st)
    assert qs.saved_window(st) == (120, 90, 1100, 700, False)
    st.setValue("win_x", 90000)                                   # Monitor abgesteckt
    assert qs.saved_window(st) is None
    for k in "xywh":
        st.remove("win_" + k)
    assert qs.saved_window(st) is None


def test_project_embedded_files_stay_in_data_dir(app, tmp_path, pair):
    """Eingebettete Zeichnungen einer (fremden) Projektdatei landen immer unter <Daten>/projektdateien - auch wenn
    die Pruefsumme in der Datei einen Pfad vortaeuscht; alte entpackte Ordner werden aufgeraeumt."""
    import json as _json
    import time as _time
    import zipfile
    import ui_project as up
    from ui_common import app_data_dir
    root = os.path.realpath(os.path.join(app_data_dir(), "projektdateien"))
    evil = tmp_path / "boese.zgmax"
    with zipfile.ZipFile(evil, "w") as z:
        z.write(pair[0], "dateien/A_alt.png")
        z.writestr(up.PROJECT_JSON, _json.dumps({"format": "zgmax", "files": {
            "a": "alt.png", "a_embedded": "dateien/A_alt.png", "a_sha256": "../../../../raus"}}))
    _data, emb = up.read_project(str(evil))
    out = os.path.realpath(emb["a"])
    assert out.startswith(root + os.sep) and os.path.isfile(out)
    assert not os.path.exists(os.path.join(os.path.dirname(app_data_dir()), "raus"))
    old = os.path.join(root, "0123456789abcdef")
    os.makedirs(old, exist_ok=True)
    open(os.path.join(old, "x.png"), "wb").close()
    t = _time.time() - 40 * 86400
    os.utime(old, (t, t))
    assert up.prune_project_files(keep={os.path.dirname(emb["a"])}) >= 1
    assert not os.path.exists(old) and os.path.isfile(emb["a"])


def test_text_store_by_content_not_name(app, win, pair, tmp_path, monkeypatch):
    """Gelesener Text wird dauerhaft gemerkt und am INHALT der Datei erkannt: umbenannt = Text sofort da, andere
    Datei unter gleichem Namen = kein fremder Text; die Ablage haelt ihre Obergrenze ein."""
    import shutil
    import ocrservice
    import textstore
    calls = []
    monkeypatch.setattr(ocrservice, "lines", lambda key, *a, **k: calls.append(key) or [(10, 10, 90, 30, "MASS 25,4")])
    monkeypatch.setattr("diffreport.ocr_available", lambda: True)
    win._set_file("A", pair[0])
    wait(app, lambda: win.payload is not None and not win.running)
    win.open_search()
    win.ed_search.setText("MASS")
    win.run_search()
    wait(app, lambda: not win.running and win.canvas.search_hits)
    assert len(calls) == 1                                        # einmal gelesen ...
    fid = textstore.file_id(pair[0])
    assert textstore.load(fid, 1, 0)["h"][0][4] == "MASS 25,4"    # ... und dauerhaft gemerkt
    renamed = tmp_path / "ganz_anderer_name.png"
    shutil.copy(pair[0], renamed)
    win.close_document()
    win._set_file("A", str(renamed))                              # umbenannt: Text ohne Erkennung da
    wait(app, lambda: win.payload is not None and not win.running)
    assert any(l[4] == "MASS 25,4" for l in win.text_layer("A")) and len(calls) == 1
    other = tmp_path / "x" / os.path.basename(pair[0])            # gleicher Name, anderer Inhalt: nichts uebernehmen
    other.parent.mkdir()
    shutil.copy(pair[1], other)
    win.close_document()
    win._set_file("A", str(other))
    wait(app, lambda: win.payload is not None and not win.running)
    assert win.text_layer("A") is None
    for i in range(12):                                           # Obergrenze: Aeltestes fliegt raus
        textstore.save(f"{i:040x}", 1, 0, "h", [[0, 0, 1, 1, "x"]])
    assert textstore.prune(max_files=5) >= 8
    assert len(os.listdir(textstore._dir())) <= 5
    assert not textstore.import_("../boese.json.gz", {"ver": textstore.VER, "h": []})   # fremder Name: abgelehnt


def test_project_carries_read_text(app, win, pair, tmp_path):
    """Der gelesene Text wandert mit dem Projekt: nach dem Oeffnen auf einem Rechner ohne diesen Text ist er da."""
    import shutil
    import textstore
    compare(app, win, *pair)
    key = win._text_key("B")[0]
    win._store_push(key, [(10, 10, 90, 30, "MASS 25,4")])
    proj = tmp_path / "p.zgmax"
    win._save_dialog = lambda *a, **k: str(proj)
    assert win.project_save(as_new=True)
    shutil.rmtree(textstore._dir())                               # wie ein anderer Rechner
    assert textstore.load(*win._store_ref(key)) == {}
    win.close_document()
    win.project_open(str(proj))
    wait(app, lambda: win.payload is not None and not win.running)
    assert textstore.load(*win._store_ref(key))["h"][0][4] == "MASS 25,4"
    assert any(l[4] == "MASS 25,4" for l in win.text_layer("B"))
