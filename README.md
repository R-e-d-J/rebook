# Rebook 2

ReBook2 is a OOP rewriting of *rebook* whitch is a Tcl/Tk based GUI for the PDF conversion tool, k2pdfopt.
ReBook2 is ***largely*** inspired by ***Pu Wang's rebook***.

![./](./ReBook_2.png)

#### Advantages of ReBook2

- rebook totally rewritten in the *Object Oriented Programming* paradigm (and other code improvement)
- GUI rethought
- run in a virtual environnement
- cropboxes and OCR CPU bugs (from rebook) fixed
- support crop-margin and cropboxes
- support multiple saved settings files
- support more devices
- support DJVU file
- better Tesseract support (i.e. more options)
- advanced options availables
- more options and more precise tuning possibilities
- …

Rebook2 depends on python3 and Tcl/Tk 8.6 (Tck/Tk with version lower than 8.6 doesn't work).

## Installation
Download or clone the git projet.
With your terminal go in the projet's folder and create a virtual environnement:

```
python3 -m venv /path/to/new/virtual/environment
```

Then check activate it

```
source /path/to/new/virtual/environment/bin/activate
```

And install the dependancies

```
pip install -r requirements.txt
```

To check if the dependencies are correctly installed, just run

```
python3 -m tkinter
```

To run rebook, put k2pdfopt binary and rebook.py into the same directory and run `python3 rebook2.py`

The converted file is written to the output folder, or next to the original if no folder is chosen.

## Tests

```
python3 -m pytest
```

The tests open windows for a short time. Those which need k2pdfopt are skipped if it can't run on your computer.

## New interface (step 1)

`python3 rebook_qt.py` starts the new interface: drop an article, check the blue lines which leave out the headers and footers found automatically (on every page, or only on the current one), draw rectangles to leave out blocks, choose the pages, check the preview, convert. It needs Python 3.10 or later and, on a Mac, macOS 14 or later. The previous interface is still available with `python3 rebook2.py`.

The texts are in `gui/locales`. To add a language, copy `en.json`, name it after the language code (for example `nl.json`) and translate the texts.

ReBook2 is still under development so, please report any issue.



#### Informations

ReBook 2 was developed and tested on a Mid 2014 MacBook Pro - macOS Big Sur 11.5.2
