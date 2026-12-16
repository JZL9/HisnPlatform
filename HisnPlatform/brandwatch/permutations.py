"""Lookalike candidates for a domain (F2b): typos, homoglyphs, TLD swaps, hyphen and word tricks."""
import unicodedata

TLDS = ("sa", "com.sa", "com", "net", "org", "co", "info", "online")
KEYBOARD = {
    "q": "wa", "w": "qes", "e": "wrd", "r": "etf", "t": "ryg", "y": "tuh", "u": "yij", "i": "uok", "o": "ipl",
    "p": "o", "a": "qsz", "s": "adwx", "d": "sfe", "f": "dgr", "g": "fht", "h": "gjy", "j": "hku", "k": "jli",
    "l": "ko", "z": "ax", "x": "zsc", "c": "xvd", "v": "cbf", "b": "vng", "n": "bmh", "m": "n",
}
# Latin look-alikes, plus Cyrillic letters that render like Latin ones (sent as punycode).
HOMOGLYPHS = {
    "o": ("0", "о"), "l": ("1", "i"), "i": ("1", "l", "і"), "e": ("3", "е"), "a": ("а",), "c": ("с",),
    "p": ("р",), "s": ("5",), "m": ("rn",), "w": ("vv",), "g": ("q",), "b": ("d",), "d": ("b",),
}
WORDS = ("login", "secure", "pay", "support", "sa", "ksa", "online", "portal")
MAX_CANDIDATES = 400


def split(domain):
    domain = domain.lower().strip(".")
    for tld in sorted(TLDS, key=len, reverse=True):
        if domain.endswith("." + tld):
            return domain[: -len(tld) - 1].rsplit(".", 1)[-1], tld
    label, _, tld = domain.rpartition(".")
    return label.rsplit(".", 1)[-1], tld


def _labels(label):
    out = set()
    for i in range(len(label)):
        out.add(label[:i] + label[i + 1:])                       # omission
        out.add(label[:i] + label[i] + label[i:])                # repetition
        if i + 1 < len(label):
            out.add(label[:i] + label[i + 1] + label[i] + label[i + 2:])  # swap
        for near in KEYBOARD.get(label[i], ""):
            out.add(label[:i] + near + label[i + 1:])            # fat finger
        for glyph in HOMOGLYPHS.get(label[i], ()):
            out.add(label[:i] + glyph + label[i + 1:])
        if 0 < i < len(label) and label[i - 1] != "-" and label[i] != "-":
            out.add(label[:i] + "-" + label[i:])                 # hyphen inserted
    out.add(label.replace("-", ""))
    for word in WORDS:
        out.update({f"{label}-{word}", f"{word}-{label}", f"{label}{word}"})
    return {item for item in out if item and item != label and not item.startswith("-") and not item.endswith("-")}


def to_ascii(name):
    try:
        return name.encode("idna").decode("ascii")
    except UnicodeError:
        return ""


def candidates(domain):
    """Registrable lookalike names (ASCII/punycode), most likely first, capped."""
    label, tld = split(domain)
    original = f"{label}.{tld}"
    names = []
    for other in TLDS:
        if other != tld:
            names.append(f"{label}.{other}")
    for variant in sorted(_labels(label), key=lambda v: (abs(len(v) - len(label)), v)):
        names.append(f"{variant}.{tld}")
    for variant in sorted(_labels(label))[:60]:
        for other in ("com", "sa", "com.sa"):
            if other != tld:
                names.append(f"{variant}.{other}")
    seen, out = set(), []
    for name in names:
        ascii_name = to_ascii(unicodedata.normalize("NFC", name))
        if ascii_name and ascii_name != original and ascii_name not in seen and len(ascii_name) <= 253:
            seen.add(ascii_name)
            out.append(ascii_name)
    return out[:MAX_CANDIDATES]
