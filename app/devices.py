"""E-readers, by brand and model

This module does not depend on the graphical interface.

A device known by k2pdfopt is designated by its k2pdfopt code. The others are
described by their screen; Kindle and Kobo readers do not use all of it to show a
PDF, in the same proportions as on their models known by k2pdfopt.
"""
from dataclasses import dataclass

OTHER = "other"
BRANDS = [
    "Kindle",
    "Kobo",
    "PocketBook",
    "Vivlio",
    "Tolino",
    "Nook",
    "Boox",
    "reMarkable",
    "Supernote",
    OTHER,
]

# used part of the width and of the height of the screen
USED_AREA = {"Kindle": (0.948, 0.942), "Kobo": (1, 0.909)}

# inches: width, height, pixels per inch
SCREENS = {
    "5": (600, 800, 200),
    "6 low": (600, 800, 167),
    "6 medium": (758, 1024, 212),
    "6": (1072, 1448, 300),
    "6.13": (824, 1648, 300),
    "6.8 medium": (1080, 1440, 265),
    "6.8": (1236, 1648, 300),
    "7": (1264, 1680, 300),
    "7 paperwhite": (1272, 1696, 300),
    "7.3": (954, 1696, 264),
    "7.8": (1404, 1872, 300),
    "8": (1440, 1920, 300),
    "9.7": (825, 1200, 150),
    "10.2": (1860, 2480, 300),
    "10.3 medium": (1404, 1872, 227),
    "10.3": (1860, 2480, 300),
    "10.7": (1920, 2560, 300),
    "11": (1980, 2640, 300),
    "11.8": (1620, 2160, 229),
    "13.3 medium": (1650, 2200, 207),
    "13.3": (2400, 3200, 300),
}


@dataclass(frozen=True)
class Device:
    """An e-reader. `name` is empty when only its size is known."""

    identifier: str
    brand: str
    name: str
    screen: str
    has_color: bool = False
    is_known_by_k2pdfopt: bool = False

    @property
    def inches(self):
        """Diagonal of the screen"""
        return float(self.screen.split()[0])

    @property
    def width(self):
        """Width of the screen in pixels"""
        return SCREENS[self.screen][0]

    @property
    def height(self):
        """Height of the screen in pixels"""
        return SCREENS[self.screen][1]

    @property
    def dpi(self):
        """Pixels per inch"""
        return SCREENS[self.screen][2]


def _build():
    known, color = {"is_known_by_k2pdfopt": True}, {"has_color": True}
    models = {
        "Kindle": [
            ("kindle-2026", "Kindle, Kindle Aluminum (2026)", "6"),
            ("kindle-2024", "Kindle (2024)", "6"),
            ("kindle-2022", "Kindle (2022)", "6"),
            ("kindle-10", "Kindle (2014 – 2019)", "6 low"),
            ("k2", "Kindle 1 – 5 (2007 – 2012)", "6 low", known),
            ("kindle-paperwhite-2026", "Paperwhite, Paperwhite Signature (2026)", "7"),
            (
                "kindle-paperwhite-2024",
                "Paperwhite, Paperwhite Signature (2024)",
                "7 paperwhite",
            ),
            (
                "kindle-paperwhite-2021",
                "Paperwhite, Paperwhite Signature (2021)",
                "6.8",
            ),
            ("kindle-paperwhite-2018", "Paperwhite (2018)", "6"),
            ("kp3", "Paperwhite (2015)", "6", known),
            ("kp2", "Paperwhite (2013)", "6 medium", known),
            ("kpw", "Paperwhite (2012)", "6 medium", known),
            (
                "kindle-colorsoft",
                "Colorsoft, Colorsoft Signature (2024 – 2026)",
                "7",
                color,
            ),
            ("kindle-scribe-colorsoft", "Scribe Colorsoft", "11", color),
            ("kindle-scribe-11", "Scribe 11″ (2025)", "11"),
            ("kindle-scribe-10", "Scribe 10.2″ (2022 – 2024)", "10.2"),
            ("kindle-oasis-2019", "Oasis (2019)", "7"),
            ("ko2", "Oasis (2017)", "7", known),
            ("kv", "Voyage, Oasis (2016)", "6", known),
            ("dx", "DX", "9.7", known),
        ],
        "Kobo": [
            ("kobo-clara-colour", "Clara Colour (2024)", "6", color),
            ("kobo-clara-bw", "Clara BW", "6"),
            ("kobo-clara-2e", "Clara 2E", "6"),
            ("koc", "Clara HD", "6", known),
            ("kobo-libra-colour", "Libra Colour (2024)", "7", color),
            ("kobo-libra-2", "Libra 2", "7"),
            ("kol", "Libra H2O", "7", known),
            ("kobo-sage", "Sage", "8"),
            ("kof", "Forma", "8", known),
            ("kobo-elipsa", "Elipsa, Elipsa 2E", "10.3 medium"),
            ("kobo-nia", "Nia", "6 medium"),
            ("kobo-aura-2", "Aura Edition 2", "6 medium"),
            ("kba", "Aura", "6 medium", known),
            ("kao", "Aura One", "7.8", known),
            ("kbhd", "Aura HD", "6.8 medium", known),
            ("kobo-h2o-2", "Aura H2O Edition 2", "6.8 medium"),
            ("kbh2o", "Aura H2O", "6.8 medium", known),
            ("kghd", "Glo HD", "6", known),
            ("kbg", "Glo", "6 medium", known),
            ("kobo-touch-2", "Touch 2.0", "6 low"),
            ("kbt", "Touch", "6 low", known),
            ("kbm", "Mini", "5", known),
        ],
        "PocketBook": [
            ("pocketbook-verse-pro-color", "Verse Pro Color", "6", color),
            ("pocketbook-verse-pro", "Verse Pro", "6"),
            ("pocketbook-verse", "Verse, Verse Lite", "6 medium"),
            ("pocketbook-verta-color", "Verta Color", "6", color),
            ("pocketbook-verta", "Verta", "6"),
            ("pocketbook-era-color", "Era Color", "7", color),
            ("pocketbook-era", "Era, Era Lite", "7"),
            ("pocketbook-inkpad-color", "InkPad Color, Color 2, Color 3", "7.8", color),
            ("pocketbook-inkpad", "InkPad 3, 3 Pro, 4", "7.8"),
            ("pocketbook-inkpad-lite", "InkPad Lite", "9.7"),
            ("pocketbook-inkpad-eo", "InkPad Eo, Eo 2", "10.3", color),
            ("pocketbook-color-note", "Color Note", "10.3 medium", color),
            ("pocketbook-inkpad-x", "InkPad X, X Pro, One", "10.3 medium"),
            ("pocketbook-color", "Color", "6", color),
            ("pocketbook-touch-hd", "Touch HD 2, HD 3", "6"),
            ("pocketbook-touch-lux", "Touch Lux 4, Lux 5", "6 medium"),
            ("pocketbook-basic-lux", "Basic Lux 2, 3, 4, Basic 4", "6 medium"),
            ("pb2", "Basic 2, Basic 3", "6 low", known),
        ],
        "Vivlio": [
            ("vivlio-light-hd-color", "Light HD Color", "6", color),
            ("vivlio-light-hd", "Light HD", "6"),
            ("vivlio-light", "Light, Light Zen", "6 medium"),
            ("vivlio-inkpad-color", "InkPad Color 3", "7.8", color),
            ("vivlio-inkpad", "InkPad 4", "7.8"),
        ],
        "Tolino": [
            ("tolino-shine-color", "shine color", "6", color),
            ("tolino-shine", "shine 3, 4, 5", "6"),
            ("tolino-vision-color", "vision color", "7", color),
            ("tolino-vision", "vision 5, 6", "7"),
            ("tolino-epos-2", "epos 2, 3", "8"),
            ("tolino-epos", "epos (2017)", "7.8"),
            ("tolino-page-2", "page 2", "6 medium"),
        ],
        "Nook": [
            ("nook-glowlight-4-plus", "GlowLight 4 Plus", "7.8"),
            ("nook-glowlight-4", "GlowLight 4", "6"),
            ("nook-glowlight-4e", "GlowLight 4e", "6 medium"),
            ("nook-glowlight-plus", "GlowLight Plus 7.8″ (2019)", "7.8"),
            ("nook-glowlight-3", "GlowLight 3", "6"),
            ("nookst", "Simple Touch", "6 low", known),
        ],
        "Boox": [
            ("boox-go-color-7", "Go Color 7", "7", color),
            ("boox-go-7", "Go 7, Page, Leaf", "7"),
            ("boox-go-6", "Go 6, Poke 3, Poke 5", "6"),
            ("boox-palma-2-pro", "Palma 2 Pro", "6.13", color),
            ("boox-palma", "Palma, Palma 2, Palma 3", "6.13"),
            ("boox-go-10", "Go 10.3", "10.3"),
            ("boox-note-air-c", "Note Air 3 C, 4 C, 5 C, 6 C", "10.3", color),
            ("boox-note-air", "Note Air, Air 2, Air 3", "10.3 medium"),
            ("boox-tab-mini-c", "Tab Mini C", "7.8", color),
            ("boox-tab-ultra-c", "Tab Ultra C, C Pro", "10.3", color),
            ("boox-tab-x-c", "Tab X C", "13.3", color),
            ("boox-note-max", "Note Max", "13.3"),
            ("boox-tab-x", "Tab X, Max Lumi", "13.3 medium"),
        ],
        "reMarkable": [
            ("remarkable-paper-pro", "Paper Pro", "11.8", color),
            ("remarkable-paper-pro-move", "Paper Pro Move", "7.3", color),
            ("remarkable-paper-pure", "Paper Pure", "10.3 medium"),
            ("remarkable-2", "reMarkable 1, 2", "10.3 medium"),
        ],
        "Supernote": [
            ("supernote-nomad", "Nomad", "7.8"),
            ("supernote-manta", "Manta", "10.7"),
        ],
        OTHER: [
            (OTHER + "-" + size, "", size)
            for size in ("6", "6.8", "7", "7.8", "8", "10.3", "11", "13.3")
        ]
        + [
            (OTHER + "-" + size + "-color", "", size, color)
            for size in ("6", "7", "7.8", "10.3", "11", "13.3")
        ],
    }
    return [
        Device(identifier, brand, name, screen, **(details[0] if details else {}))
        for brand in BRANDS
        for identifier, name, screen, *details in models[brand]
    ]


DEVICES = _build()


def models(brand):
    """Devices of a brand"""
    return [device for device in DEVICES if device.brand == brand]


def find(identifier):
    """Device with this identifier, or None"""
    for device in DEVICES:
        if device.identifier == identifier:
            return device
    return None


def options(identifier):
    """k2pdfopt arguments which adapt the result to a device"""
    device = find(identifier)
    if device.is_known_by_k2pdfopt:
        args = ["-dev", identifier]
    else:
        width, height = USED_AREA.get(device.brand, (1, 1))
        args = [
            "-w",
            "%dp" % round(device.width * width),
            "-h",
            "%dp" % round(device.height * height),
            "-dpi",
            str(device.dpi),
        ]
    return args + (["-c"] if device.has_color else [])
