from datetime import UTC, datetime

import pytest

from src.archive import earlier, parse_archive


def test_ria(monkeypatch):
    raw = '<div data-next-url="/services/next"><div class="list-item"><a class="list-item__title" href="/20261219/article.html">News</a><div class="list-item__info-item">19 Dec, 17:20</div></div></div>'
    monkeypatch.setattr("src.archive.fetch", lambda url: raw.encode())
    rows, link = earlier("РИА Новости", datetime.now().astimezone())
    assert link == "/services/next"
    assert rows[0].published.astimezone(UTC).hour == 14
    with pytest.raises(ValueError):
        earlier("РИА Новости", datetime.now(), "https://example.org/")


def test_bad_archive():
    with pytest.raises(ValueError):
        parse_archive(
            b'<article></article><article><h2><a href="/">Test</a></h2></article>',
            "Хабр",
        )


@pytest.mark.parametrize("target", [18, 17, 16, 15])
def test_archive_seek(monkeypatch, target):
    def page(url):
        n = int(url.split("page")[1].strip("/")) if "page" in url else 1
        return f'<article><h2><a href="/ru/articles/{n}/">Title</a></h2><time datetime="2026-12-{21 - n:02}T00:00:00Z"/></article>'.encode()

    monkeypatch.setattr("src.archive.fetch", page)
    rows, cursor = earlier("Хабр", datetime(2026, 12, target, 12, tzinfo=UTC))
    assert rows[0].published.astimezone(UTC).day == target
    older, _ = earlier("Хабр", datetime.now(), cursor)
    assert older[0].published < rows[0].published


def test_period(library):
    assert not library.select(since=datetime(2026, 12, 19).date())
    assert len(library.select(since=datetime(2026, 12, 18).date())) == 2
