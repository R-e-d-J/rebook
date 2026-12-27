# New interface: design

**Goal.** Anyone, including people who are not at ease with computers, can turn a
scientific article into a file which is comfortable to read on an e-reader, without
knowing k2pdfopt.

**Principle.** Drop an article, check the preview, convert.

## Decisions

- PySide6 (Qt): Mac, Windows and Linux, drag and drop, PDF display. Swift would be
  limited to the Mac; Tkinter lacks drag and drop and PDF display.
- One article at a time.
- Four document types replace the k2pdfopt options (`app/profiles.py`).
- The e-reader is chosen by brand, then model; unlisted ones by the size of their
  screen. No resolution is shown. Color screens get a color result (`app/devices.py`).
- The preview really converts the shown page, with the same options as the conversion.
- The e-reader, folder, language and other choices are remembered.
- French, English, Spanish, Portuguese and Simplified Chinese; one JSON file per language (`gui/locales`).
- `app/` does not depend on the interface; `gui/` contains Qt code only.

## Steps

1. **Done** – open, choose, preview, convert, in French and English.
2. **Done** – leave out margins with the mouse, on every page or page by page, and blocks inside a page (at most 32 different areas, a limit of k2pdfopt). Headers and footers are found automatically from
   what is printed, not from the words, so scans are supported (`app/margins.py`). To do: advanced settings; existing settings files. The Tkinter
   interface can then be removed.
3. Mac application with an ARM k2pdfopt, then Windows.

## Not available yet

DjVu files and OCR settings: use `rebook2.py`.
