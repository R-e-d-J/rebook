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
- A short help explains the steps and shows the versions of ReBook and k2pdfopt.
- French, English, Spanish, Portuguese and Simplified Chinese; one
  JSON file per language (`gui/locales`).
- `app/` does not depend on the interface; `gui/` contains Qt code only.

## Steps

1. **Done** – open, choose, preview, convert, in several languages.
2. **Done** – leave out margins with the mouse, on every page or page by page, and
   blocks inside a page (at most 32 different areas, a limit of k2pdfopt). Headers and
   footers are found automatically from what is printed, not from the words, so scans
   are supported (`app/margins.py`). Choose the pages. The Tkinter interface is removed.
   Keep a figure whole: a menu asks what to do with each rectangle. k2pdfopt only keeps
   an area whole if it is alone on its page, so it receives a temporary copy of the
   article in which the page is repeated for each figure, just after its text
   (`profiles.keep_whole`).
   Turn a wide figure: up to a third larger. It needs other options than the text, so
   the article is converted in several parts, then put together (`profiles.parts`).
   Start a new screen: a click on a line of text. A mark is painted above this line in
   the temporary copy; k2pdfopt breaks the page there and removes the mark (`-bpm1`).
   Its color is one which the article does not use, otherwise the lines of a figure
   would be taken for marks (`gui/page_bands.py`).
   Some files declare pages larger or smaller than what is shown, and the versions of
   k2pdfopt do not measure from the same place. So k2pdfopt always receives a copy
   reduced to the visible area, otherwise the areas are shifted (`app/converter.py`).
3. Dropped – the whole article in landscape, and k2pdfopt options for experts.
4. To do – Mac application with an ARM k2pdfopt, then Windows.

## Not available

DjVu files, OCR settings and the settings files of ReBook 2.
