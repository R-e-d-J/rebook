# ReBook 3

ReBook turns a scientific article into a PDF which is comfortable to read on an e-reader. Drop an article, check the preview, convert.

![ReBook](./screenshot.png)

## What it does

- Reflows the text of articles in one or two columns, books and scanned documents, or keeps the layout
- Shows each page as it will look on your e-reader
- Finds headers and footers and leaves them out; you can also leave out margins and blocks with the mouse
- Keeps the figures and tables you select whole, instead of cutting them into pieces, and turns the wide ones sideways if you want, to make them larger
- Starts a new screen at the lines you choose
- Converts the whole article or only some pages
- Adapts the result to about a hundred e-readers (Kindle, Kobo, PocketBook, Vivlio, Tolino, Nook, Boox, reMarkable, Supernote), in color if the screen allows it
- Explains how to use it in a short help
- Speaks English, French, Spanish, Portuguese and Simplified Chinese

The conversion itself is done by [k2pdfopt](https://www.willus.com/k2pdfopt/).

## Installation

ReBook needs Python 3.10 or later and, on a Mac, macOS 14 or later.

1. Download or clone this project.
2. Download [k2pdfopt](https://www.willus.com/k2pdfopt/download/) and put it in the project's folder. On a recent Mac, choose the version for Apple processors.
3. In a terminal, go to the project's folder and run:

```
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Use

```
source .venv/bin/activate
python3 rebook.py
```

The converted file is written next to the original, unless you choose another folder. The original is never changed.

## Add a language

The texts are in `gui/locales`. Copy `en.json`, name it after the language code (for example `nl.json`) and translate the texts. The language then appears in the application.

## Tests

```
python3 -m pytest
```

The tests which need k2pdfopt are skipped if it can't run on your computer.

## Credits

ReBook 3 follows ReBook 2, which was largely inspired by [Pu Wang's rebook](https://github.com/pwang7/rebook/). ReBook is under the MIT licence; k2pdfopt has its own licence.
