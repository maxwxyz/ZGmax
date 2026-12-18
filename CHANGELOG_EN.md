# ZGmax – Change history

## Version 1.3 of 2026-12-18

- Zooming far into PDF/SVG: after “Move region” or clearing a selection, the sharp view sometimes still showed the old content at the old place. Fixed; the magnifier no longer makes the view redraw constantly, and shown/hidden PDF layers and a changed file are picked up correctly.
- Sharp PDF view is faster: it is built in small tiles without holding up the program. Panning only renders newly visible parts; while zooming the previous sharp view stays until the new one is ready.
- Sharp PDF zoom now also when comparing: New (B), blink, side by side, slider and the overlays show lines and text sharply from the files when zoomed far in, in the usual colors. Where the result places B slightly differently, the normal image stays – nothing is lost.
- Compare: new lines, dimensions or symbols right next to a moved object were sometimes missing from the result or shown in the wrong place. They now stay blue where they are; the moved object is shown green at its old and new position.

## Version 1.2 of 2026-11-20

- More robust text recognition: every recognition (also title block, text per change, tables, chart axes) runs in its own process. If it crashes, the program keeps running and reports the skipped places.
- The window opens at the position and size of the last time.
- Security: embedded drawings from project files are always stored in the data folder; old unpacked copies are removed after 30 days.
- Recognised text is remembered permanently and identified by the content of the file: the same drawing is searchable at once the next time, also when renamed; the store tidies itself and travels with the project.
- Read title block, As table and Copy text use the text already read (horizontal, vertical, skewed) instead of recognising again.
- After editing a drawing (rotating, deskewing …) the text search searches the displayed image instead of the text of the original file.
- Safer saving: exports are written completely first and then replace the target file; if saving fails (file open, no space, no permission), the old file stays unchanged and there is a clear message. Overwriting the drawing that is currently open asks for confirmation.
- All menu commands now have a short explanation (tooltip, status bar, menu reference).
- Start page: putting a drawing into a field no longer starts anything early – the comparison runs as soon as both fields are filled. Dragging a file in shows the targets “View only”, “Old drawing (A)” and “New drawing (B)”.
- Starting with the new drawing and adding the old one later gives the right roles (old = A, new = B).
- Redactions apply to every output: also “Copy as shown”, the multi-page report, PDF comments, the CSV list, the dimension table and “As table”.
- If a newly chosen file cannot be loaded, saving and reports are locked until the result shown belongs to the selected files again.
- The multi-page report uses the reviewed state per page (status, comments, zones, scale); pages not reviewed are marked as automatic.
- Different page counts: “Compare all pages” reports added or removed pages.
- Review record: detects later changes to dimension, position, type and to the files themselves.
- Closing and recovery also take markups and review states of other pages into account.
- The same file as old and new (e.g. two pages) compares and saves correctly.
- Single PDF: changing the resolution reloads the drawing, so measurements are right again.
- Folder comparison: files with the same name in other formats or subfolders no longer displace each other, neither when pairing nor in the output files; the command line reports partial failures via its exit code.
- Projects: vector comparison is restored reliably when opening; embedded drawings are checked against their checksum; size limits when opening; per-page scales survive on another computer.
- “Save as image” delivers what is shown in side-by-side, slider and blink views; printing an area is correct with a crop frame too.
- Excel output: text with a leading “=” stays text. The hint about a very large sheet stays until it has been read.
- Text recognition: a hanging recognition process is ended after the time limit and no longer blocks anything.

## Version 1.1 of 2026-11-18

- Faster start by double-click: the image appears at once as a preview while the program loads.
- If ZGmax is already running, another double-click opens the file there in a new window – without starting the program a second time.
- Faster start, loading and comparison: background text recognition only starts when the program is idle, pauses while loading and comparing, and starts without a second program interface.
- Windows: additionally an installer (without admin rights for the current user only, otherwise optionally for all users; selectable file types; update by installing over it). The portable app stays.
- Digitise chart: window opens at once (analysis in the background), zoom around the mouse as in the main window, sharp view for PDF, grid can be hidden, dashed and dash-dot curves, reversed axes (e.g. 7 → 5) correct also in Excel, Excel with live polynomial formulas; fixed: the second point of the y axis was not taken.
- Table from selection recognises merged cells (horizontal, vertical, mixed); preview and Excel show them merged.
- Markups: matching resize cursors on the handles, handles at the side midpoints (scale in one direction only) and a rotation handle (Shift = 15° steps) – also in image, PDF, SVG and XFDF export.
- More robust alignment: two starting points, the better one wins – prevents a comparison from being many pixels off depending on the computer.
- Windows and Linux: unavailable commands appear grey again in menus and buttons (as on the Mac).
- Less memory: images of previously opened files are released when A or B is replaced.
- Fixed: stamps aborted the “PDF with annotations” export; crashes on Linux and Windows when text recognition and another calculation ran at the same time.

## Version 1.0 of 2026-11-04

- Digitise chart: the curves of a diagram (e.g. spring curves) as a value table and function – axes calibrate themselves by text recognition, curves are traced across crossings, coloured curves separated; output as CSV or Excel with a ready-made chart, as polynomial or smooth curve.
- Table from a selection: cells from lines or text position, editable, copy (directly for Excel), save as CSV or Excel, also joined across several pages.
- Copy text: the text of a selection in reading order, first shown in a small window for editing.
- Text search across all pages of a PDF or multi-page TIFF; Enter/F3 jumps to the next page with a hit.
- More robust text recognition: also skewed and upside-down text; a second drawing and the search no longer wait behind long passes of the first.
- Vectorise: circles and arcs as true circles and arcs (DXF, SVG, PDF) – dimensionally usable in CAD.
- Arrow: arrowhead at the end (default), at the start, at both ends or none – also in PDF, SVG and XFDF.
- Dragging a file into an open window shows targets: new window, open instead, replace Old (A) or New (B) or compare with it.

## Version 0.9 of 2026-11-03

- Text recognition in the background: after opening, a separate low-priority process reads the text in all orientations (including vertical dimensions), also with hidden PDF layers. Text search, “Find changed text” and “Check index and revision table” are then ready immediately and recognise nothing themselves; “Text: 60 %” at the bottom right shows the progress. Can be switched off in the settings.
- Faster text recognition of whole pages (several tiles at once, tiles without text are skipped); a crash of the text recognition no longer closes the program.
- “Find changed text” and “Find changed dimensions” are one function: text and dimension values in one pass, button directly above the list of changes. Text already read is reused, changes already read are not read again.
- Faster comparison: A1 at 200 dpi 2.2 s → 1.45 s, A0 at 300 dpi 3.8 s → 2.2 s (better use of all processor cores, faster filters).
- PDF and SVG stay sharp when zooming in strongly: the visible section is drawn directly from the file.
- “Check index and revision table”: finds new entries in the revision table and warns if an entry is missing or does not match the index.
- Very large sheets (e.g. A0 at 400 dpi): note when opening, for PDF/SVG/DXF with a button for a lower resolution.
- New “Settings …” window (Ctrl+,): appearance, language, size, name, background text recognition and all settings in one place.
- Tidier interface: review buttons only after “Start review”, short consistent hints in the right panel, cloud and shapes share one tool button, “Compare with …” is in the “Viewing: file ▾” chip, very narrow windows combine the views into “Compare ▾”.
- Small things: no hint in the status bar after a comparison, shorter summary line, easier-to-read markup totals (“Lengths: 2 (Σ 350 mm) · Clouds: 1”).
- Fixed: on start the program sometimes asked to restore a session although it had been closed normally (especially on Windows).
- Text recognition safeguarded against a crash on Macs with Apple chips (“Read title block”).

## Version 0.8 of 2026-10-26

- Match areas (A ↔ B): the frame in B only has to fit roughly; the program finds the spot itself – first at the same scale (shift, small rotation), a different scale only if needed. No more distorted results.
- Dragging a corner with Shift keeps the aspect ratio (e.g. pasted images).
- Crop and comparison region are shown in the mode chip and can be removed there or via right-click.
- Version number in the window title; About window with copyright.
- Fixed: projects with only one drawing stayed on the start page after opening.
- macOS: “About ZGmax” appears again (own window with the app icon).
- Markups: the size set last applies to the next arrows, numbers etc. (also after a restart).

## Version 0.7 of 2026-10-25

- Dark theme: the folder icons on the start page ("Choose file") are clearly visible again after switching.
- Build optionally without the test run (--ohne-tests); GitHub workflow lets you choose platform and tests; Windows build on GitHub fixed.
- Changes: the slider “Leave out fine or thick lines” hides changes by the stroke width of the line; the drawing stays complete.
- Del/Backspace deletes the selected change in the drawing and during the review too (the next one is shown, Ctrl+Z brings it back).
- Pasted image: no color and tool bar any more; “Keep tool” only while drawing.
- Context menu in the drawing: “Copy to clipboard (as shown)”; in the Save menu right after “Save as image”.
- “Start review” is a normal button (no longer highlighted).
- No blue message bar after a comparison any more, and the Options panel no longer opens by itself.
- Review: Next/Previous follow exactly the list (also with stroke width, search, “Contours and dimensions”).
- Changed dimensions: vertically written dimensions in reading direction – value before tolerance (PDF text and text recognition).
- Match areas no longer distorts: an equally sized section around the center is compared, alignment as usual.
- New tool “Tick” (under Number): green ticks to tick off checked dimensions.
- Box, ellipse and polygon can be filled (also in PDF, SVG and XFDF).
- Redact without the useless size; “With background color”, for areas “Lines only (without background)”; the marker shows its yellow color.
- Save menu per mode: when viewing without report/list/dimension table, when comparing without “Save edited drawing”.
- Opening/pasting an image from the clipboard no longer fails when there is no image.
- Help → Open file types with ZGmax: open PDF, images, DXF and projects in ZGmax on double-click (Windows, macOS, Linux; also the portable app).

## Version 0.6 of 2026-10-25

- Comparison: paper flattening for scans, exact character check for similar digits (e.g. 41.8 → 43.2), suggestion of the exact vector comparison for PDFs, turn rejected hits into zones.
- Manual alignment with two or three points.
- Text recognition German/English (umlauts, ß, °, ±); text search in PDF text or via text recognition, hits also in the new drawing.
- Read comments from XFDF and PDF annotations and save them as XFDF; replies and review status per person (as in Acrobat and Bluebeam).
- English user interface (system language) and English manuals; adjustable interface size.
- Measuring: dimensions drawn like dimensioning, dimension chains, sums and counts, measurements as CSV, scale and calibration per page, CAD snap to centers, corners, intersections and end points, origin and coordinate input.
- Drawing tools: pen, ellipse, line, polyline, polygon, text directly in the drawing; tool chest with presets and custom stamps.
- Layers, drawing editing (move an area), searchable PDF, vectorize (SVG, PDF, DXF), redaction.
- Crop as an adjustable frame for outputs; show and hide single markups.
- Multi-page files: markups and review state per page, page list with counts, page selector at the top and Page Up/Down, PDF with annotations and change report across all pages.
- Clean up scans: background, straighten, rectify a photo of a sheet.
- Line filter: contours only, thin lines only or a custom stroke width – when viewing and comparing; for vector PDFs using the real stroke widths.
- Change list: “Contours and dimensions” filter, undo also for delete, status and comments, renumber, Backspace deletes; report, CSV and image contain only the entries of the list.
- Handling: double-click a tool = keep tool; Shift = move horizontally/vertically, line in 45° steps, circle, square; snapping to other markups; copy the view as shown to the clipboard; back to the drawing from the start page.
- Project as a container: the drawings are embedded in the .zgmax file and can be sent along with it; program version stored in the project.
- Save views (View → Saved views, Ctrl+D) and jump back with one click; print to scale also for the visible area or a selected area, with footer.
- Manuals: new section “All menu commands”, generated automatically from the menus; the menu item “View drawing” is now called “Open single drawing”.
- “Start review”: one button finds the changes, shows the first open one and shows the keys; introduction in three steps at the first start.
- Complete review: reviewer, result (approved, with conditions, not approved) and remark as a review record with checksum in the project and as PDF.
- Dimension changes as table (PDF/CSV) with dimension old → new, tolerance old/new (ISO fit, ±, deviations), position and review status.
- Compare folders: own release against a supplier data set, all pages, subfolders, revision letter in the name can be ignored; overview (changed, identical, only old/new) as table, PDF and CSV.
- Search fields above the change list and the markup list.
- Manuals with pictures, table of contents as a side bar and a German/English switch that stays in the same section.
- Versions with change history (Help → What's new).
- License AGPL-3.0.
- Fixed: menu icons in light mode, overlapping check boxes in lists, a selected change could not be deselected, “Comparing …” shown when only viewing, a started markup stuck to the mouse pointer after a cancelled dialog, “Fit to paper” when printing with the English interface; the area selection button “Delete” is now called “Remove markups”; arrows (→) appeared as “?” in PDF reports; the top bar overflowed with long file names.

## Version 0.5 of 2026-10-22

- Baseline: viewer and comparison with alignment, tile fine alignment, moved blocks and objects, change list with review status, markups, measuring, project, PDF report, batch and revisions, command line.
