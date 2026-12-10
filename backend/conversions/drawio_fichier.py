"""Lecture des fichiers draw.io : .drawio, .dio, .xml, et images .png / .svg exportées avec le schéma inclus.

Commun aux conversions draw.io → Markdown et draw.io → Mapline, et à l'extraction du schéma d'une image.
"""
from __future__ import annotations

import base64
import io
import re
import zlib
from urllib.parse import unquote
from xml.etree import ElementTree

DRAWIO_EXTENSIONS = {".drawio", ".dio", ".xml"}
IMAGE_EXTENSIONS = {".png", ".svg"}


class NotADrawioFile(ValueError):
    """Le fichier ne convient pas : le message s'adresse à la personne, `technique` garde le détail (repliable)."""

    def __init__(self, message: str, technique: str | None = None) -> None:
        super().__init__(message)
        self.technique = technique


def _xml_from_png(content: bytes) -> str:
    from PIL import Image

    try:
        with Image.open(io.BytesIO(content)) as image:
            text_chunks = getattr(image, "text", {}) or {}
    except OSError as exc:
        raise NotADrawioFile("Cette image est abîmée ou n'est pas un vrai fichier PNG.", str(exc)) from exc
    value = text_chunks.get("mxfile")
    if not value:
        raise NotADrawioFile("Cette image ne contient pas de schéma draw.io (exportez-la depuis draw.io en cochant « Inclure une copie du schéma »).")
    return unquote(value) if value.lstrip().startswith("%3C") else value


def _xml_from_svg(content: bytes) -> str:
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise NotADrawioFile("Ce fichier SVG est abîmé ou incomplet.", str(exc)) from exc
    # The XML parser already decodes the attribute: no second unescaping.
    embedded = (root.get("content") or "").strip()
    if embedded and not embedded.startswith("<"):
        try:  # some exports hold the file in base64
            embedded = base64.b64decode(embedded, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            pass
    if not embedded or "mxfile" not in embedded and "mxGraphModel" not in embedded:
        raise NotADrawioFile("Ce SVG ne contient pas de schéma draw.io (exportez-le depuis draw.io en cochant « Inclure une copie du schéma »).")
    return embedded


def xml_from_file(content: bytes, extension: str) -> str:
    """Le XML draw.io (<mxfile> ou <mxGraphModel>) d'un fichier, quelle que soit sa forme."""
    if extension == ".png":
        return _xml_from_png(content)
    if extension == ".svg":
        return _xml_from_svg(content)
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise NotADrawioFile("Ce fichier n'est pas un schéma draw.io (texte illisible).") from exc


PAGE_MAX = 50 * 1024 * 1024  # une page draw.io décompressée : au-delà, fichier piégé (« bombe de décompression »)


def _decompress(text: str) -> str:
    """draw.io's compressed pages: URI-encoded, raw-deflated, then base64 (capped at PAGE_MAX once inflated)."""
    inflater = zlib.decompressobj(-15)
    data = inflater.decompress(base64.b64decode(text), PAGE_MAX)
    if inflater.unconsumed_tail:
        raise NotADrawioFile("Une page de ce schéma draw.io est démesurée une fois décompressée (plus de 50 Mo) : "
                             "il est peut-être piégé ou abîmé.")
    return unquote(data.decode("utf-8"))


def graph_models(xml_text: str) -> list[tuple[str, ElementTree.Element]]:
    """(nom de la page, <mxGraphModel>) de chaque page lisible ; les noms par défaut sont « Page-N »."""
    try:
        root = ElementTree.fromstring(xml_text)
        if root.tag == "mxGraphModel":
            return [("Page-1", root)]
        if root.tag != "mxfile":
            raise NotADrawioFile("Ce fichier XML n'est pas un schéma draw.io.")
        models = []
        for index, diagram in enumerate(root.findall("diagram"), start=1):
            name = diagram.get("name") or f"Page-{index}"
            model = diagram.find("mxGraphModel")
            if model is None and (diagram.text or "").strip():
                model = ElementTree.fromstring(_decompress(diagram.text.strip()))
            if model is not None and model.tag == "mxGraphModel":
                models.append((name, model))
    except NotADrawioFile:
        raise
    except (ElementTree.ParseError, zlib.error, ValueError) as exc:
        raise NotADrawioFile("Ce schéma draw.io est abîmé ou incomplet : ouvrez-le dans draw.io, enregistrez-le à nouveau, "
                             "puis réessayez.", str(exc)) from exc
    if not models:
        raise NotADrawioFile("Aucune page trouvée dans ce schéma draw.io.")
    return models


def read_models(content: bytes, extension: str) -> list[tuple[str, ElementTree.Element]]:
    return graph_models(xml_from_file(content, extension))


def looks_like_drawio_image(content: bytes, extension: str) -> bool:
    if extension == ".svg":
        return b"content=" in content[:20000] and (b"mxfile" in content[:200000] or b"mxGraphModel" in content[:200000])
    if extension == ".png":
        return b"mxfile" in content[:500000] or b"mxGraphModel" in content[:500000]
    return False


def default_page_name(name: str) -> bool:
    return re.fullmatch(r"Page-\d+", name) is not None
