"""Чтение RSS и страниц источников."""

import html
import re
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup
from pydantic import HttpUrl, ValidationError

from .model import Article

FEEDS = {
    "Хабр": "https://habr.com/ru/rss/articles/",
    "РИА Новости": "https://ria.ru/export/rss2/archive/index.xml",
}


def clean(raw):
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", raw)
    raw = re.sub(r"(?i)</(?:p|li|h\d|div)>|<br\s*/?>", "\n", raw)
    return "\n\n".join(
        s
        for line in html.unescape(re.sub(r"<[^>]*>", "", raw)).splitlines()
        if (s := " ".join(line.split()))
    )


def fetch(url, image=False):
    with requests.get(str(url), timeout=(5, 12), stream=True) as r:
        r.raise_for_status()
        if image and not r.headers.get("Content-Type", "").startswith("image/"):
            raise ValueError("Не изображение")
        data = bytearray()
        for part in r.iter_content(65536):
            data.extend(part)
            if len(data) > 8 * 1024 * 1024:
                raise ValueError("Файл слишком большой")
        return bytes(data)


def parse_feed(raw, source):
    rows = []
    for item in ElementTree.fromstring(raw).iter("item"):
        description = item.findtext("description") or ""
        img = BeautifulSoup(description, "html.parser").find("img")
        enclosure = item.find("enclosure")
        cover = (
            enclosure.get("url")
            if enclosure is not None and enclosure.get("type", "").startswith("image/")
            else (img.get("src") if img else None)
        )
        try:
            rows.append(
                Article(
                    title=(item.findtext("title") or "").strip(),
                    url=(item.findtext("link") or "").split("?utm_")[0].strip(),
                    source=source,
                    category=item.findtext("category") or "Новости",
                    author=item.findtext("author") or item.findtext("{*}creator") or "",
                    published=parsedate_to_datetime(
                        item.findtext("pubDate") or ""
                    ).astimezone(),
                    text=clean(description),
                    image=cover if cover and cover.startswith("https://") else None,
                )
            )
        except (ValueError, TypeError, ValidationError):
            continue
    if not rows:
        raise ValueError("Нет корректных записей RSS")
    return rows


def read_page(a, raw):
    doc = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
    root = doc.select_one("#post-content-body,.article__body") or doc.select_one(
        "article"
    )
    if not root:
        raise ValueError("Текст не найден")
    for el in root.select(
        "script,style,aside,.article__article,.article__anchor,.article__summary,[data-type=article]"
    ):
        el.decompose()
    author = doc.select_one(".tm-user-info__username,[rel=author],meta[name=author]")
    image = root.select_one("img[data-src],img[src]") or doc.select_one(
        'meta[property="og:image"]'
    )
    cover = a.image
    if image and not cover:
        url = urljoin(
            a.key,
            image.get("data-src") or image.get("src") or image.get("content") or "",
        )
        if url.startswith("https://"):
            cover = url
    # Сохраняем позиции иллюстраций в очищенном тексте.
    links = []
    for img in root.select("img"):
        src = img.get("data-src") or img.get("src")
        if not src or img.get("width") in {"0", "1"}:
            continue
        url = urljoin(a.key, src)
        if url.startswith("https://") and url not in links:
            try:
                HttpUrl(url)
            except ValueError:
                continue
            links.append(url)
            img.replace_with("\n\ue001\n")
    parts = clean(str(root)).split("\ue001")
    text = parts[0].strip()
    photos = []
    for url, part in zip(links, parts[1:]):
        photos.append((len(text), url))
        text = (text + "\n\n" + part.strip()).strip()
    if not photos and cover:
        photos.append((0, cover))
    if not text:
        raise ValueError("Пустая статья")
    return Article.model_validate(
        {
            **a.model_dump(),
            "text": text,
            "full": True,
            "photos": photos,
            "image": cover,
            "author": a.author
            or (
                (author.get("content") or author.get_text(strip=True)) if author else ""
            ),
        }
    )
