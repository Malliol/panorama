"""Данные, фильтры, статистика и хранение. Модуль не зависит от tkinter."""

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field, HttpUrl, field_validator


class Article(BaseModel):
    title: str = Field(min_length=1, max_length=600)
    url: HttpUrl
    source: str
    category: str = "Новости"
    author: str = ""
    published: datetime
    text: str = ""
    image: HttpUrl | None = None
    full: bool = False
    photos: list[tuple[int, HttpUrl]] | None = None

    @property
    def key(self):
        return str(self.url)

    @property
    def day(self):
        return self.published.strftime("%d.%m.%Y")


class Note(BaseModel):
    tags: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=4000)

    @field_validator("tags")
    @classmethod
    def normalize(cls, tags):
        return list(dict.fromkeys(t.strip().lower() for t in tags if t.strip()))


def check_date(value):
    if value:
        if not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", value):
            raise ValueError("Нужна дата ДД.ММ.ГГГГ")
        datetime.strptime(value, "%d.%m.%Y")
    return value


def interest(text, query):
    """Доля слов, совпавших с поисковыми словами, в процентах."""
    keys = set(re.findall(r"\w+", query.lower()))
    words = re.findall(r"\w+", text.lower())
    return round(100 * sum(w in keys for w in words) / max(len(words), 1), 2)


class Library(BaseModel):
    articles: dict[str, Article] = Field(default_factory=dict)
    notes: dict[str, Note] = Field(default_factory=dict)
    cursors: dict[str, str] = Field(default_factory=dict)
    history: list[str] = Field(default_factory=list)

    def merge(self, rows):
        for row in rows:
            old = self.articles.get(row.key)
            if not old or not old.full or row.full:
                self.articles[row.key] = row

    def select(self, source="", query="", date="", mode="feed", since=None):
        check_date(date)
        rows = [
            a
            for a in self.articles.values()
            if (not source or a.source == source)
            and (since is None or a.published.date() >= since)
            and (not date or a.day == date)
            and query.lower() in (a.title + " " + a.text).lower()
            and (mode != "saved" or a.key in self.notes)
        ]
        if mode == "history":
            by_key = {a.key: a for a in rows}
            return [by_key[k] for k in self.history if k in by_key]
        return sorted(rows, key=lambda a: a.published.timestamp(), reverse=True)

    def seen(self, key):
        self.history = [key] + [k for k in self.history if k != key][:199]

    def stats(self, tags=False):
        rows = self.select(mode="saved")
        days = Counter(a.published.date() for a in rows)
        groups = Counter(
            t for a in rows for t in (self.notes[a.key].tags if tags else [a.category])
        )
        return {k.strftime("%d.%m.%Y"): days[k] for k in sorted(days)}, dict(
            groups.most_common()
        )

    def export(self, path):
        rows = self.select(mode="saved")
        if path.suffix.lower() == ".md":
            data = "# Панорама · Закладки\n\n" + "\n\n".join(
                f"## [{a.title}]({a.url})\n\n{a.source} · {a.day} · {', '.join(self.notes[a.key].tags)}\n\n{self.notes[a.key].note}\n\n{a.text}"
                for a in rows
            )
        else:
            data = json.dumps(
                [
                    dict(
                        article=a.model_dump(mode="json"),
                        **self.notes[a.key].model_dump(),
                    )
                    for a in rows
                ],
                ensure_ascii=False,
                indent=2,
            )
        path.write_text(data, encoding="utf8")

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(self.model_dump_json(), encoding="utf8")
        tmp.replace(path)

    @classmethod
    def load(cls, path):
        return cls.model_validate_json(path.read_bytes()) if path.exists() else cls()
