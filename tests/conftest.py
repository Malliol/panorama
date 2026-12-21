import pytest

from src.model import Article, Library


@pytest.fixture
def article():
    return Article(
        title="Новый проект",
        url="https://example.org/1",
        source="Хабр",
        published="2026-12-18T12:00:00+05:00",
        category="Наука",
        text="Статья о данных",
    )


@pytest.fixture
def library(article):
    lib = Library()
    lib.merge(
        [
            article,
            article.model_copy(
                update={
                    "title": "Другое",
                    "source": "РИА Новости",
                    "url": type(article.url)("https://example.org/2"),
                }
            ),
        ]
    )
    yield lib
    lib.notes.clear()
    lib.articles.clear()
