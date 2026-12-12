"""Minimal JSON-file document store with the subset of the Motor API used by Talmtijd.

Used for standalone desktop installs (Windows/macOS) where running MongoDB is impractical.
"""
import asyncio
import copy
import json
import os
from pathlib import Path


class _Result:
    def __init__(self, matched=0, deleted=0):
        self.matched_count = matched
        self.modified_count = matched
        self.deleted_count = deleted


def _match(doc, query):
    for k, v in (query or {}).items():
        if isinstance(v, dict) and "$ne" in v:
            if doc.get(k) == v["$ne"]:
                return False
        elif isinstance(v, dict) and "$nin" in v:
            if doc.get(k) in v["$nin"]:
                return False
        elif doc.get(k) != v:
            return False
    return True


def _clean(doc):
    d = copy.deepcopy(doc)
    d.pop("_id", None)
    return d


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, key, direction=1):
        self.docs.sort(key=lambda d: (d.get(key) is None, d.get(key)), reverse=direction == -1)
        return self

    async def to_list(self, length=None):
        return self.docs[:length] if length else self.docs


class _Collection:
    def __init__(self, store, name):
        self.store = store
        self.name = name

    @property
    def docs(self):
        return self.store.data.setdefault(self.name, [])

    async def create_index(self, *a, **kw):
        return None

    async def find_one(self, query=None, projection=None):
        for d in self.docs:
            if _match(d, query):
                return _clean(d)
        return None

    def find(self, query=None, projection=None):
        return _Cursor([_clean(d) for d in self.docs if _match(d, query)])

    async def count_documents(self, query=None):
        return sum(1 for d in self.docs if _match(d, query))

    async def insert_one(self, doc):
        self.docs.append(_clean(doc))
        self.store.save()

    async def insert_many(self, docs):
        self.docs.extend(_clean(d) for d in docs)
        self.store.save()

    def _apply(self, doc, update):
        for k, v in update.get("$set", {}).items():
            doc[k] = copy.deepcopy(v)

    async def update_one(self, query, update, upsert=False):
        for d in self.docs:
            if _match(d, query):
                self._apply(d, update)
                self.store.save()
                return _Result(matched=1)
        if upsert:
            new = {k: v for k, v in query.items() if not isinstance(v, dict)}
            self._apply(new, update)
            self.docs.append(new)
            self.store.save()
        return _Result()

    async def update_many(self, query, update):
        n = 0
        for d in self.docs:
            if _match(d, query):
                self._apply(d, update)
                n += 1
        if n:
            self.store.save()
        return _Result(matched=n)

    async def delete_one(self, query):
        for i, d in enumerate(self.docs):
            if _match(d, query):
                del self.docs[i]
                self.store.save()
                return _Result(deleted=1)
        return _Result()

    async def delete_many(self, query):
        before = len(self.docs)
        self.store.data[self.name] = [d for d in self.docs if not _match(d, query)]
        self.store.save()
        return _Result(deleted=before - len(self.docs))


class FileDB:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}
        self._cols = {}

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), "utf-8")
        os.replace(tmp, self.path)

    async def command(self, *_):
        await asyncio.sleep(0)
        return {"ok": 1}

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return self._cols.setdefault(name, _Collection(self, name))

    def __getitem__(self, name):
        return getattr(self, name)
