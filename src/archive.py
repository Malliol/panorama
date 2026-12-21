"""Постраничный доступ к открытым архивам двух источников."""

import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .model import Article
from .network import fetch

MSK = timezone(timedelta(hours=3))


def parse_archive(raw, source):
    doc = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
    habr = source == "Хабр"
    rows = []
    for node in doc.select("article" if habr else ".list-item"):
        link = node.select_one("h2 a" if habr else ".list-item__title")
        if not link:
            continue
        try:
            url = urljoin(
                "https://habr.com/" if habr else "https://ria.ru/", link["href"]
            )
            if habr:
                stamp = datetime.fromisoformat(
                    node.select_one("time")["datetime"]
                ).astimezone()
                topic = node.select_one(".tm-publication-hub__link")
            else:
                day = re.search(r"/(\d{8})/", url)[1]
                clock = re.search(
                    r"\d{1,2}:\d\d", node.select_one(".list-item__info-item").get_text()
                )[0]
                stamp = (
                    datetime.strptime(day + clock, "%Y%m%d%H:%M")
                    .replace(tzinfo=MSK)
                    .astimezone()
                )
                topic = node.select_one(".list-tag__text")
            img = node.select_one(
                ".tm-article-body img,.list-item__image img,.tm-article-snippet__cover img"
            )
            pic = img.get("data-src") or img.get("src", "") if img else ""
            rows.append(
                Article(
                    title=link.get_text(" ", strip=True),
                    url=url,
                    source=source,
                    published=stamp,
                    category=topic.get_text(strip=True) if topic else "Новости",
                    image=pic if pic.startswith("https://") else None,
                )
            )
        except (TypeError, AttributeError, ValueError, KeyError):
            continue
    if not rows:
        raise ValueError("Архив не вернул публикаций")
    more = doc.select_one("[data-next-url]")
    return rows, more.get("data-next-url", "") if more else ""


def earlier(source, before, cursor=""):
    if source == "РИА Новости":
        path = cursor or "/services/archive/more.html?date=" + before.astimezone(
            MSK
        ).strftime("%Y%m%dT%H%M%S")
        if not path.startswith("/services/"):
            raise ValueError("Адрес архива")
        return parse_archive(fetch("https://ria.ru" + path), source)

    def page(number):
        url = "https://habr.com/ru/articles/" + (f"page{number}/" if number > 1 else "")
        return parse_archive(fetch(url), source)[0]

    if cursor:
        n = int(cursor)
        rows = page(n)
    else:
        low = n = 1
        rows = page(n)
        while min(a.published for a in rows) > before and n < 512:
            low = n + 1
            n *= 2
            rows = page(n)
        while low < n:
            mid = (low + n) // 2
            batch = page(mid)
            if min(a.published for a in batch) > before:
                low = mid + 1
            else:
                n, rows = mid, batch
    return rows, str(n + 1)
