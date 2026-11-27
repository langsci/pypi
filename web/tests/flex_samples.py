"""Small synthetic FLEx text exports for the tests of /flex2cldf (the same builder as tests/test_flex.py of the package)."""

def item(kind, lang, text):
    return f'<item type="{kind}" lang="{lang}">{text}</item>'


def morph(kind, txt, gls=None, lang="nv", gloss_lang="en"):
    kind_attribute = f' type="{kind}"' if kind else ""
    gloss = item("gls", gloss_lang, gls) if gls is not None else ""
    return f"<morph{kind_attribute}>{item('txt', lang, txt)}{item('cf', lang, txt)}{gloss}</morph>"


def word(*morphs, txt=None, gls=None):
    text = item("txt", "nv", txt) if txt else ""
    gloss = item("gls", "en", gls) if gls else ""
    inner = f"<morphemes>{''.join(morphs)}</morphemes>" if morphs else ""
    return f"<word>{text}{gloss}{inner}</word>"


def punct(mark):
    return f'<word>{item("punct", "nv", mark)}</word>'


def phrase(words, translation=None, segnum=None, notes=(), segnum_lang="en"):
    items = ""
    if segnum is not None:
        items += item("segnum", segnum_lang, segnum)
    if translation is not None:
        items += item("gls", "en", translation)
    items += "".join(item("note", "en", note) for note in notes)
    return f"<phrase>{items}<words>{''.join(words)}</words></phrase>"


def text(*phrases, title="Jaguar", abbreviation=None):
    abbr = item("title-abbreviation", "en", abbreviation) if abbreviation else ""
    body = "".join(phrases)
    return f'<interlinear-text>{item("title", "en", title)}{abbr}<paragraphs><paragraph><phrases>{body}</phrases></paragraph></paragraphs></interlinear-text>'


def flextext(*texts):
    return f'<?xml version="1.0" encoding="utf-8"?><document version="2">{"".join(texts)}</document>'


