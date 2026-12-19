"""Build a reflowable EPUB from the same accepted chapters as the verified TXT."""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import book_completion


CONTAINER = """<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="EPUB/book.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""


def page(language: str, title: str, content: str) -> str:
    return f"""<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"
xml:lang="{language}" lang="{language}"><head><title>{escape(title)}</title></head>
<body><h1>{escape(title)}</h1>{content}</body></html>"""


def render(workspace: Path, state: dict, receipt: dict) -> bytes:
    novel = state["novel"]
    title = novel["title"]
    language = novel.get("language", "zh")
    version = receipt["version"]
    modified = datetime.fromtimestamp((workspace / book_completion.REVIEW_PATH).stat().st_mtime,
                                      timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    files = {"META-INF/container.xml": CONTAINER}
    manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>']
    spine, links = [], []
    chapters = book_completion.accepted_chapters(workspace, state, novel["final_chapter"])
    for number, heading, body, _ in chapters:
        name = f"chapter-{number:03d}"
        manifest.append(f'<item id="{name}" href="{name}.xhtml" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="{name}"/>')
        links.append(f'<li><a href="{name}.xhtml">{escape(heading)}</a></li>')
        paragraphs = "".join(f"<p>{escape(line)}</p>" for line in body.splitlines() if line.strip())
        files[f"EPUB/{name}.xhtml"] = page(language, heading, paragraphs)
    label = "Contents" if language == "en" else "目录"
    nav = f'<nav epub:type="toc"><h2>{label}</h2><ol>{"".join(links)}</ol></nav>'
    files["EPUB/nav.xhtml"] = page(language, title, nav)
    files["EPUB/book.opf"] = f"""<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">urn:sha256:{version}</dc:identifier><dc:title>{escape(title)}</dc:title>
<dc:language>{language}</dc:language><meta property="dcterms:modified">{modified}</meta>
</metadata><manifest>{"".join(manifest)}</manifest><spine>{"".join(spine)}</spine></package>"""
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr(ZipInfo("mimetype"), b"application/epub+zip", compress_type=ZIP_STORED)
        for path, xml in files.items():
            try:
                ElementTree.fromstring(xml)
            except ElementTree.ParseError as error:
                raise ValueError(f"invalid XML text in {path}: {error}") from error
            archive.writestr(ZipInfo(path), xml.encode("utf-8"), compress_type=ZIP_DEFLATED)
    return data.getvalue()


def export(workspace: Path, state: dict, output: Path | None) -> dict:
    # read_state has already removed any stale completion receipt.
    receipt = state["novel"].get("completion")
    if not receipt or state["director"]["status"] != "completed":
        raise ValueError("EPUB requires a current finish-book receipt")
    dest = output or (workspace / receipt["path"]).with_suffix(".epub")
    if dest.suffix.lower() != ".epub" or dest.is_symlink():
        raise ValueError("choose a regular .epub file")
    data = render(workspace, state, receipt)
    if not book_completion.current(workspace, state):
        raise ValueError("reviewed manuscript changed during EPUB export")
    if dest.exists():
        if dest.read_bytes() != data:
            raise ValueError("preserve the existing EPUB and choose a new --output")
    else:
        with dest.open("xb") as stream:
            stream.write(data)
    return {"path": str(dest), "version": receipt["version"], "sha256": hashlib.sha256(data).hexdigest()}
