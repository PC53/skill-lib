"""Build an EPUB 3 with Media Overlays (word-level SMIL) from an EPUB, Whisper word timestamps and its narration.
Usage: make_overlay.py book.epub asr_dir narration.m4a out.epub
       make_overlay.py --check book.epub     (fail fast, before narrating, if a chapter can't be wrapped)"""
import json, posixpath, re, subprocess, sys, zipfile
from datetime import datetime, timezone
from html import unescape
from html.entities import name2codepoint
from pathlib import Path
from urllib.parse import quote, unquote
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from align import align

XHTML = "http://www.w3.org/1999/xhtml"
OPF = "http://www.idpf.org/2007/opf"
EPUB_NS = "http://www.idpf.org/2007/ops"
SMIL = "http://www.w3.org/ns/SMIL"
for p, u in [("", XHTML), ("epub", EPUB_NS), ("svg", "http://www.w3.org/2000/svg"),
             ("xlink", "http://www.w3.org/1999/xlink"), ("dc", "http://purl.org/dc/elements/1.1/"),
             ("opf", OPF), ("dcterms", "http://purl.org/dc/terms/"),
             ("xsi", "http://www.w3.org/2001/XMLSchema-instance")]:
    ET.register_namespace(p, u)
SKIP = {f"{{{XHTML}}}{t}" for t in ("script", "style")}
ACTIVE = "-epub-media-overlay-active"


def _split(text):
    """Split text into (leading whitespace, [word spans]); each span's tail is the whitespace after it."""
    toks = re.findall(r"\s+|\S+", text or "")
    lead = toks.pop(0) if toks and toks[0].isspace() else ""
    spans = []
    for t in toks:
        if t.isspace():
            spans[-1].tail = t
        else:
            s = ET.Element(f"{{{XHTML}}}span")
            s.text = t
            spans.append(s)
    return lead, spans


def _wrap(el, made):
    if el.tag in SKIP or not isinstance(el.tag, str) or not el.tag.startswith(f"{{{XHTML}}}"):
        return  # svg/math subtrees are left alone
    kids = list(el)
    for c in kids:
        _wrap(c, made)
    el.text, spans = _split(el.text)
    for n, s in enumerate(spans):
        el.insert(n, s)
        made.add(s)
    idx = len(spans)
    for c in kids:
        idx += 1
        c.tail, spans = _split(c.tail)
        for s in spans:
            el.insert(idx, s)
            made.add(s)
            idx += 1


def wrap_doc(data):
    """Return (xhtml root, [(span id, word)]) with every word of the body wrapped in an id'd span, in document order."""
    # XHTML in the wild uses HTML entity names (&nbsp;) that an XML parser has no DTD for: make them numeric
    data = re.sub(rb"&([A-Za-z][A-Za-z0-9]*);", lambda m: f"&#{name2codepoint[m[1].decode()]};".encode()
                  if m[1].decode() in name2codepoint and m[1] not in (b"amp", b"lt", b"gt", b"quot") else m[0], data)
    root = ET.fromstring(data)
    body = root.find(f"{{{XHTML}}}body")
    for el in body.iter(f"{{{XHTML}}}strike"):  # obsolete in EPUB 3
        el.tag = f"{{{XHTML}}}s"
    made = set()
    _wrap(body, made)
    ws = []
    for el in body.iter():
        if el in made:
            el.set("id", f"w{len(ws)}")
            ws.append((el.get("id"), el.text))
    return root, ws


def toc_titles(z, opf, items, base):
    """Map spine file path -> TOC label, from an EPUB 3 nav or an EPUB 2 NCX. Only the first label per file is kept."""
    nav = next((i for i in items.values() if _is_nav(i)), None)
    ncx = items.get(opf.find(".//{*}spine").get("toc"))
    titles = {}

    def add(toc, src, label):
        path = posixpath.normpath(posixpath.join(posixpath.dirname(toc), unquote(src.split("#")[0])))
        label = " ".join(re.sub(r"<[^>]+>", "", label).split())
        if label:
            titles.setdefault(path, label)

    try:
        if nav is not None:
            toc = posixpath.join(base, unquote(nav.get("href")))
            html = z.read(toc).decode("utf-8", "replace")
            for src, label in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
                add(toc, src, label)
        elif ncx is not None:
            toc = posixpath.join(base, unquote(ncx.get("href")))
            for np in ET.fromstring(z.read(toc)).iterfind(".//{*}navPoint"):
                add(toc, np.find("{*}content").get("src"), "".join(np.find("{*}navLabel/{*}text").itertext()))
    except Exception:  # a broken TOC only costs the navigation menu
        pass
    return titles


def clock(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:06.3f}"


def _package(zin):
    """(opf path, opf dir, parsed opf, manifest items by id, spine items in reading order)"""
    opf_path = ET.fromstring(zin.read("META-INF/container.xml")).find(".//{*}rootfile").get("full-path")
    opf = ET.fromstring(zin.read(opf_path))
    items = {i.get("id"): i for i in opf.iterfind(".//{*}manifest/{*}item")}
    spine = [items[r.get("idref")] for r in opf.iterfind(".//{*}spine/{*}itemref") if r.get("idref") in items]
    return opf_path, posixpath.dirname(opf_path), opf, items, spine


def _is_nav(item):
    return "nav" in (item.get("properties") or "").split()


def check(epub):
    """Raise if any chapter can't be turned into an overlay; return the word count."""
    with zipfile.ZipFile(epub) as z:
        _, base, _, _, spine = _package(z)
        n = sum(len(wrap_doc(z.read(posixpath.normpath(posixpath.join(base, unquote(it.get("href"))))))[1])
                for it in spine if not _is_nav(it))
    if not n:
        raise ValueError("this EPUB has no text to narrate")
    return n


def main(epub, asr_dir, audio, out):
    zin = zipfile.ZipFile(epub)
    opf_path, base, opf, items, spine = _package(zin)
    P = lambda *a: posixpath.join(base, *a)  # new files sit beside the package file, wherever that is
    titles = toc_titles(zin, opf, items, base)

    docs, words = [], []  # docs: (item, path, element tree root, [(span id, word)])
    for it in spine:
        path = posixpath.normpath(posixpath.join(base, unquote(it.get("href"))))
        raw = zin.read(path)
        if b"<svg" in raw and "svg" not in (it.get("properties") or "").split():
            it.set("properties", " ".join((it.get("properties") or "").split() + ["svg"]))
        if _is_nav(it):
            continue
        root, ws = wrap_doc(raw)
        if ws:
            docs.append((it, path, root, ws))
            words += [w for _, w in ws]
    heard = [w for f in sorted(Path(asr_dir).glob("*.json")) for w in json.loads(f.read_text())]
    times = align(words, heard)
    total = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", audio]))
    ends = times[1:] + [total]

    manifest = opf.find(f"{{{OPF}}}manifest")
    meta = opf.find(f"{{{OPF}}}metadata")
    for el in meta.iter():  # EPUB 2 opf:role / opf:scheme / opf:file-as attributes are not allowed in EPUB 3
        for k in [k for k in el.attrib if k.startswith(f"{{{OPF}}}")]:
            del el.attrib[k]
    out_files, n, smil_total = {}, 0, 0.0
    for k, (it, path, root, ws) in enumerate(docs):
        head = root.find(f"{{{XHTML}}}head")
        ET.SubElement(head, f"{{{XHTML}}}link", rel="stylesheet", type="text/css",
                      href=quote(posixpath.relpath(P("overlay.css"), posixpath.dirname(path) or ".")))
        out_files[path] = b"<?xml version='1.0' encoding='utf-8'?>\n<!DOCTYPE html>\n" + ET.tostring(root, encoding="utf-8")
        pars = []
        rel_doc = quote(posixpath.relpath(path, P("smil")))
        for sid, _ in ws:
            b, e = times[n], max(ends[n], times[n] + 0.02)
            pars.append(f'<par id="p{n}"><text src="{rel_doc}#{sid}"/>'
                        f'<audio src="../audio/narration.m4a" clipBegin="{b:.3f}s" clipEnd="{e:.3f}s"/></par>')
            n += 1
        first = times[n - len(ws)]
        smil_id = f"smil{k}"
        out_files[P("smil", f"{smil_id}.smil")] = (
            f'<?xml version="1.0" encoding="utf-8"?>\n<smil xmlns="{SMIL}" xmlns:epub="{EPUB_NS}" version="3.0">'
            f'<body><seq id="s{k}" epub:textref="{rel_doc}" epub:type="bodymatter chapter">{"".join(pars)}</seq></body></smil>'
        ).encode()
        it.set("media-overlay", smil_id)
        it.set("media-type", "application/xhtml+xml")  # overlays need XHTML content documents; some sources declare text/html
        ET.SubElement(manifest, f"{{{OPF}}}item", id=smil_id, href=f"smil/{smil_id}.smil", **{"media-type": "application/smil+xml"})
        dur = round(ends[n - 1] - first, 3)
        smil_total += dur
        ET.SubElement(meta, f"{{{OPF}}}meta", property="media:duration", refines=f"#{smil_id}").text = clock(dur)

    # EPUB 3 package bits: version, modified date, overlay metadata, audio/css/nav manifest items
    opf.set("version", "3.0")
    if not any(m.get("property") == "dcterms:modified" for m in meta):
        ET.SubElement(meta, f"{{{OPF}}}meta", property="dcterms:modified").text = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ET.SubElement(meta, f"{{{OPF}}}meta", property="media:duration").text = clock(smil_total)
    ET.SubElement(meta, f"{{{OPF}}}meta", property="media:active-class").text = ACTIVE
    new_items = [("narration", "audio/narration.m4a", "audio/mp4", None), ("overlaycss", "overlay.css", "text/css", None)]
    if not any(_is_nav(i) for i in items.values()):  # an EPUB 2 source has no nav document; EPUB 3 requires one
        new_items.append(("nav", "nav.xhtml", "application/xhtml+xml", "nav"))
        paths = {d[1] for d in docs}
        entries = [(p, t) for p, t in titles.items() if p in paths] or [(d[1], f"Part {k + 1}") for k, d in enumerate(docs)]
        toc = "".join(f'<li><a href="{quote(posixpath.relpath(p, base or "."))}">{escape(unescape(t))}</a></li>' for p, t in entries)
        out_files[P("nav.xhtml")] = (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="{XHTML}" xmlns:epub="{EPUB_NS}">'
                                     f'<head><title>Contents</title></head><body><nav epub:type="toc"><ol>{toc}</ol></nav></body></html>').encode()
    for id_, href, mt, props in new_items:
        a = {"id": id_, "href": href, "media-type": mt}
        if props:
            a["properties"] = props
        ET.SubElement(manifest, f"{{{OPF}}}item", **a)
    out_files[P("overlay.css")] = f".{ACTIVE} {{ background: #ffe08a; color: #000; }}\n".encode()
    out_files[opf_path] = b"<?xml version='1.0' encoding='utf-8'?>\n" + ET.tostring(opf, encoding="utf-8")

    with zipfile.ZipFile(out, "w") as z:
        z.writestr("mimetype", zin.read("mimetype"), zipfile.ZIP_STORED)  # must be first and uncompressed
        for info in zin.infolist():
            if info.filename != "mimetype" and info.filename not in out_files and not info.is_dir():
                z.writestr(info.filename, zin.read(info.filename), zipfile.ZIP_DEFLATED)
        for name, data in out_files.items():
            z.writestr(name, data, zipfile.ZIP_DEFLATED)
        z.write(audio, P("audio", "narration.m4a"), zipfile.ZIP_STORED)  # stored so a player can serve byte ranges straight from the zip
    print(f"wrote {out}: {n} words, {len(docs)} overlays")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--check"]:
        print(f"ok: {check(sys.argv[2])} words")
    else:
        main(*sys.argv[1:5])
