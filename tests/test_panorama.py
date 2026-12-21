import json

import pytest
from pydantic import ValidationError

from src.model import Article, Library, Note, check_date, interest
from src.network import clean, fetch, parse_feed, read_page


@pytest.mark.parametrize("value", ["29.02.2025", "1.12.2026", "32.01.2026", "слово"])
def test_invalid_date(value):
    with pytest.raises(ValueError):
        check_date(value)


def test_leap_year():
    assert check_date("29.02.2024") == "29.02.2024"


def test_source_filter(library):
    assert len(library.select("Хабр")) == 1


def test_search(library):
    assert library.select(query="ПРОЕКТ")[0].source == "Хабр"


def test_search_text(library):
    assert len(library.select(query="данных")) == 2


def test_date_filter(library):
    assert not library.select(date="19.12.2026")


def test_seen(library):
    for k in [*library.articles, next(iter(library.articles))]:
        library.seen(k)
    assert [a.key for a in library.select(mode="history")] == list(library.articles)


def test_full_survives_refresh(library, article):
    library.merge([article.model_copy(update={"full": True}), article])
    assert len(library.articles) == 2 and library.articles[article.key].full


def test_tags():
    assert Note(tags=[" Наука ", "", "наука"]).tags == ["наука"]


def test_bad_url(article):
    with pytest.raises(ValidationError):
        Article.model_validate({**article.model_dump(), "url": "file:///bad"})


def test_stats(library, article):
    library.notes[article.key] = Note(tags=["Новости"])
    assert library.stats() == ({"18.12.2026": 1}, {"Наука": 1})
    assert library.stats(True)[1] == {"новости": 1}


def test_save(library, tmp_path):
    p = tmp_path / "d" / "lib.json"
    assert not Library.load(p).articles
    library.save(p)
    assert Library.load(p) == library


@pytest.mark.parametrize("ext", [".json", ".md"])
def test_export(library, article, tmp_path, ext):
    library.notes[article.key] = Note(note="Прочитать")
    path = tmp_path / ("out" + ext)
    library.export(path)
    text = path.read_text("utf8")
    assert "Прочитать" in text and "Другое" not in text
    if ext == ".json":
        assert json.loads(text)[0]["article"]["url"] == article.key


@pytest.mark.parametrize(
    "text,word,score",
    [("Мир! мир, привет", "мир", 66.67), ("", "мир", 0), ("мировой", "мир", 0)],
)
def test_interest(text, word, score):
    assert interest(text, word) == score


def test_cleanup():
    assert clean("<script>bad()</script><p>A &amp; B</p><p>C</p>") == "A & B\n\nC"


def test_parse():
    raw = """<rss><channel><item/><item><title>A</title><link>https://example.org/1?utm_x=y</link><pubDate>Mon, 21 Dec 2026 00:16:40 +0300</pubDate><enclosure type="image/jpeg" url="https://example.org/i.jpg"/></item></channel></rss>"""
    rows = parse_feed(raw, "Хабр")
    assert len(rows) == 1 and rows[0].key == "https://example.org/1" and rows[0].image


def test_empty_feed():
    with pytest.raises(ValueError):
        parse_feed("<rss/>", "РИА Новости")


def test_read(article):
    a = read_page(
        article,
        b'<article><p>Article</p><img src="/1.png"><aside>Ads</aside></article>',
    )
    assert (
        a.text == "Article" and a.full and str(a.image) == "https://example.org/1.png"
    )


@pytest.mark.parametrize("page", [b"<article></article>", b"<body></body>"])
def test_missing_page(article, page):
    with pytest.raises(ValueError):
        read_page(article, page)


@pytest.mark.parametrize("size,image", [(20, False), (9000000, False), (1, True)])
def test_fetch(monkeypatch, size, image):
    from unittest.mock import MagicMock

    req = MagicMock()
    resp = req.return_value.__enter__.return_value
    resp.headers = {"Content-Type": "text/plain"}
    resp.iter_content.return_value = [b"x" * size]
    monkeypatch.setattr("src.network.requests.get", req)
    if image or size > 8000000:
        with pytest.raises(ValueError):
            fetch("https://example.org", image)
    else:
        assert len(fetch("https://example.org")) == size


def test_inline_images(article):
    result = read_page(
        article,
        b'<article><p>First</p><img src="/1.png"><p>Second</p><img src="/2.jpg"><p>Third</p></article>',
    )
    assert result.text == "First\n\nSecond\n\nThird"
    assert [offset for offset, url in result.photos] == [5, 13]


def test_invalid_images(article):
    a = article.model_copy(update={"image": article.url})
    result = read_page(
        a,
        b'<article>Text<img width="1" src="/track"><img src="https://invalid host.com/x"></article>',
    )
    assert result.photos == [(0, a.image)]
