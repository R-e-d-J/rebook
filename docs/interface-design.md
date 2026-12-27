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
  screen. No resolution is shown. Colors are kept if the screen and the
  article have some; the user can decide otherwise for an article.
- The preview really converts the shown page, with the same options as the conversion.
- The e-reader, folder, language and other choices are remembered.
- French, English, Spanish, Portuguese and Simplified Chinese; one
  JSON file per language (`gui/locales`).
- `app/` does not depend on the interface; `gui/` contains Qt code only.

## Steps

1. **Done** – open, choose, preview, convert, in several languages.
2. **Done** – leave out margins with the mouse, on every page or page by page, and
   blocks inside a page (at most 32 different areas, a limit of k2pdfopt). Headers and
   footers are found automatically from what is printed, not from the words, so scans
   are supported (`app/margins.py`). Choose the pages. The Tkinter interface is removed.
3. To do – landscape and additional k2pdfopt options for experts.
4. To do – Mac application with an ARM k2pdfopt, then Windows.

## Not available

DjVu files, OCR settings and the settings files of ReBook 2.
