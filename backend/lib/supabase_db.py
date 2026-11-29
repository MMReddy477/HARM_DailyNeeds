"""Async JSONB document adapter backed by Supabase PostgREST."""

import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, AsyncIterator

from lib.supabase_client import supabase_request

TABLE_PATH = "/rest/v1/harm_documents"
PAGE_SIZE = 1000


def _jsonable(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _document_id(document: dict[str, Any], collection: str) -> str:
    for key in ("_id", "id", "phone", "token", "run_id"):
        if document.get(key) is not None:
            return str(document[key])
    if document.get("date") is not None and document.get("subscription_id") is not None:
        return f"{document['date']}:{document['subscription_id']}"
    if collection in {"milk_locks", "reports", "stock_emails"} and document.get("date"):
        return str(document["date"])
    return str(uuid.uuid4())


def _field(document: dict[str, Any], key: str) -> tuple[bool, Any]:
    if key == "_id":
        return ("_id" in document, document.get("_id"))
    value: Any = document
    for part in key.split("."):
        if not isinstance(value, dict) or part not in value:
            return False, None
        value = value[part]
    return True, value


def _comparable(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _equal(actual: Any, expected: Any) -> bool:
    if isinstance(actual, list) and not isinstance(expected, list):
        return any(_equal(item, expected) for item in actual)
    return _comparable(actual) == _comparable(expected)


def _matches(document: dict[str, Any], query: dict[str, Any] | None) -> bool:
    if not query:
        return True

    for key, expected in query.items():
        if key == "$or":
            if not any(_matches(document, item) for item in expected):
                return False
            continue
        if key == "$and":
            if not all(_matches(document, item) for item in expected):
                return False
            continue

        exists, actual = _field(document, key)
        if isinstance(expected, dict):
            for operator, operand in expected.items():
                if operator == "$options":
                    continue
                if operator == "$exists":
                    if exists != bool(operand):
                        return False
                elif operator == "$ne":
                    if exists and _equal(actual, operand):
                        return False
                elif operator == "$in":
                    if not any(_equal(actual, item) for item in operand):
                        return False
                elif operator == "$nin":
                    if any(_equal(actual, item) for item in operand):
                        return False
                elif operator == "$regex":
                    if not exists:
                        return False
                    flags = re.IGNORECASE if "i" in expected.get("$options", "") else 0
                    values = actual if isinstance(actual, list) else [actual]
                    if not any(
                        re.search(str(operand), str(value), flags) is not None
                        for value in values
                    ):
                        return False
                elif operator in {"$gt", "$gte", "$lt", "$lte"}:
                    if not exists:
                        return False
                    left, right = _comparable(actual), _comparable(operand)
                    if operator == "$gt" and not left > right:
                        return False
                    if operator == "$gte" and not left >= right:
                        return False
                    if operator == "$lt" and not left < right:
                        return False
                    if operator == "$lte" and not left <= right:
                        return False
                elif operator == "$eq":
                    if not exists or not _equal(actual, operand):
                        return False
                else:
                    raise NotImplementedError(f"Unsupported query operator: {operator}")
        elif not exists or not _equal(actual, expected):
            return False

    return True


def _project(document: dict[str, Any], projection: dict[str, Any] | None) -> dict[str, Any]:
    if not projection:
        return dict(document)
    included = [key for key, enabled in projection.items() if enabled and key != "_id"]
    if included:
        result = {key: document[key] for key in included if key in document}
        if projection.get("_id", 1) and "_id" in document:
            result["_id"] = document["_id"]
        return result
    result = dict(document)
    for key, enabled in projection.items():
        if not enabled:
            result.pop(key, None)
    return result


def _sort_documents(
    documents: list[dict[str, Any]], sort_spec: str | list[tuple[str, int]] | dict[str, int]
) -> list[dict[str, Any]]:
    if isinstance(sort_spec, str):
        fields = [(sort_spec, 1)]
    elif isinstance(sort_spec, dict):
        fields = list(sort_spec.items())
    else:
        fields = list(sort_spec)
    for field, direction in reversed(fields):
        documents.sort(
            key=lambda doc: (not _field(doc, field)[0], _comparable(_field(doc, field)[1])),
            reverse=direction < 0,
        )
    return documents


def _group_key(document: dict[str, Any], expression: Any) -> Any:
    if isinstance(expression, str) and expression.startswith("$"):
        return _field(document, expression[1:])[1]
    return expression


def _aggregate(documents: list[dict[str, Any]], pipeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for stage in pipeline:
        if "$match" in stage:
            documents = [doc for doc in documents if _matches(doc, stage["$match"])]
        elif "$sort" in stage:
            documents = _sort_documents(documents, stage["$sort"])
        elif "$limit" in stage:
            documents = documents[: int(stage["$limit"])]
        elif "$group" in stage:
            spec = stage["$group"]
            grouped: dict[Any, dict[str, Any]] = {}
            for document in documents:
                key = _group_key(document, spec.get("_id"))
                if key not in grouped:
                    grouped[key] = {"_id": key}
                    for field, expression in spec.items():
                        if field != "_id" and "$sum" in expression:
                            grouped[key][field] = 0
                for field, expression in spec.items():
                    if field == "_id":
                        continue
                    amount = expression.get("$sum")
                    if amount == 1:
                        grouped[key][field] += 1
                    elif isinstance(amount, str) and amount.startswith("$"):
                        value = _field(document, amount[1:])[1]
                        grouped[key][field] += value if isinstance(value, (int, float)) else 0
                    else:
                        grouped[key][field] += amount
            documents = list(grouped.values())
        else:
            raise NotImplementedError(f"Unsupported aggregation stage: {next(iter(stage), '')}")
    return documents


def _set_path(document: dict[str, Any], key: str, value: Any) -> None:
    parts = key.split(".")
    target = document
    for part in parts[:-1]:
        existing = target.get(part)
        if not isinstance(existing, dict):
            existing = {}
            target[part] = existing
        target = existing
    target[parts[-1]] = _jsonable(value)


def _update_document(
    current: dict[str, Any], update: dict[str, Any], *, inserting: bool = False
) -> dict[str, Any]:
    document = dict(current)
    if not any(key.startswith("$") for key in update):
        preserved_id = document.get("_id")
        document = _jsonable(dict(update))
        if preserved_id is not None:
            document["_id"] = preserved_id
        return document

    for key, value in update.get("$set", {}).items():
        _set_path(document, key, value)
    if inserting:
        for key, value in update.get("$setOnInsert", {}).items():
            if key not in document:
                _set_path(document, key, value)
    for key, amount in update.get("$inc", {}).items():
        exists, current_value = _field(document, key)
        _set_path(document, key, (current_value if exists else 0) + amount)
    for key, value in update.get("$addToSet", {}).items():
        exists, current_value = _field(document, key)
        items = list(current_value) if exists and isinstance(current_value, list) else []
        additions = value.get("$each", []) if isinstance(value, dict) and "$each" in value else [value]
        for item in additions:
            if not any(_equal(existing, item) for existing in items):
                items.append(_jsonable(item))
        _set_path(document, key, items)
    for key, value in update.get("$pull", {}).items():
        exists, current_value = _field(document, key)
        if exists and isinstance(current_value, list):
            _set_path(document, key, [item for item in current_value if not _equal(item, value)])
    return document


@dataclass
class WriteResult:
    matched_count: int = 0
    modified_count: int = 0
    deleted_count: int = 0
    inserted_id: str | None = None
    upserted_id: str | None = None


class DocumentCursor:
    def __init__(
        self,
        collection: "SupabaseCollection",
        query: dict[str, Any] | None = None,
        projection: dict[str, Any] | None = None,
        pipeline: list[dict[str, Any]] | None = None,
    ):
        self.collection = collection
        self.query = query or {}
        self.projection = projection
        self.pipeline = pipeline
        self.sort_spec: str | list[tuple[str, int]] | dict[str, int] | None = None
        self.max_items: int | None = None

    def sort(self, key: str | list[tuple[str, int]] | dict[str, int], direction: int = 1):
        self.sort_spec = key if not isinstance(key, str) else [(key, direction)]
        return self

    def limit(self, value: int):
        self.max_items = value
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        documents = await self.collection._all_documents()
        if self.pipeline is not None:
            documents = _aggregate(documents, self.pipeline)
        else:
            documents = [doc for doc in documents if _matches(doc, self.query)]
            if self.sort_spec is not None:
                documents = _sort_documents(documents, self.sort_spec)
            documents = [_project(doc, self.projection) for doc in documents]
        max_items = self.max_items
        if length is not None:
            max_items = length if max_items is None else min(max_items, length)
        return documents if max_items is None else documents[:max_items]

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[dict[str, Any]]:
        for document in await self.to_list():
            yield document


class SupabaseCollection:
    def __init__(self, name: str):
        self.name = name

    async def _all_documents(self) -> list[dict[str, Any]]:
        documents: list[dict[str, Any]] = []
        offset = 0
        while True:
            rows = await supabase_request(
                "GET",
                TABLE_PATH,
                service_role=True,
                params={
                    "select": "document_id,data",
                    "collection_name": f"eq.{self.name}",
                    "order": "document_id.asc",
                    "limit": str(PAGE_SIZE),
                    "offset": str(offset),
                },
            )
            for row in rows:
                document = dict(row["data"])
                document["_id"] = row["document_id"]
                documents.append(document)
            if len(rows) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
        return documents

    async def _save(self, document: dict[str, Any], document_id: str, *, upsert: bool) -> None:
        data = _jsonable({key: value for key, value in document.items() if key != "_id"})
        payload = {
            "collection_name": self.name,
            "document_id": document_id,
            "data": data,
        }
        await supabase_request(
            "POST",
            TABLE_PATH,
            service_role=True,
            params={"on_conflict": "collection_name,document_id"} if upsert else None,
            headers={
                "Prefer": "resolution=merge-duplicates,return=minimal"
                if upsert
                else "return=minimal",
                "Content-Type": "application/json",
            },
            json=payload,
        )

    async def _patch(self, document: dict[str, Any]) -> None:
        document_id = str(document["_id"])
        data = _jsonable({key: value for key, value in document.items() if key != "_id"})
        await supabase_request(
            "PATCH",
            TABLE_PATH,
            service_role=True,
            params={
                "collection_name": f"eq.{self.name}",
                "document_id": f"eq.{document_id}",
            },
            headers={"Prefer": "return=minimal", "Content-Type": "application/json"},
            json={"data": data},
        )

    async def _apply_operators(
        self, document_id: str, update: dict[str, Any]
    ) -> dict[str, Any] | None:
        result = await supabase_request(
            "POST",
            "/rest/v1/rpc/harm_update_document",
            service_role=True,
            json={
                "p_collection_name": self.name,
                "p_document_id": document_id,
                "p_update": _jsonable(update),
            },
        )
        if not isinstance(result, dict):
            return None
        result["_id"] = document_id
        return result

    async def insert_one(self, document: dict[str, Any]) -> WriteResult:
        saved = dict(document)
        document_id = _document_id(saved, self.name)
        saved["_id"] = document_id
        await self._save(saved, document_id, upsert=False)
        return WriteResult(inserted_id=document_id)

    async def insert_many(
        self, documents: list[dict[str, Any]], *, upsert: bool = False
    ) -> WriteResult:
        if not documents:
            return WriteResult()
        payload = []
        inserted: list[str] = []
        for document in documents:
            saved = dict(document)
            document_id = _document_id(saved, self.name)
            saved.pop("_id", None)
            payload.append(
                {
                    "collection_name": self.name,
                    "document_id": document_id,
                    "data": _jsonable(saved),
                }
            )
            inserted.append(document_id)
        await supabase_request(
            "POST",
            TABLE_PATH,
            service_role=True,
            params={"on_conflict": "collection_name,document_id"} if upsert else None,
            headers={
                "Prefer": (
                    "resolution=ignore-duplicates,return=minimal"
                    if upsert
                    else "return=minimal"
                ),
                "Content-Type": "application/json",
            },
            json=payload,
        )
        return WriteResult(inserted_id=",".join(inserted))

    def find(
        self, query: dict[str, Any] | None = None, projection: dict[str, Any] | None = None
    ) -> DocumentCursor:
        return DocumentCursor(self, query, projection)

    async def find_one(
        self, query: dict[str, Any] | None = None, projection: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        documents = await self.find(query, projection).limit(1).to_list(1)
        return documents[0] if documents else None

    def aggregate(self, pipeline: list[dict[str, Any]]) -> DocumentCursor:
        return DocumentCursor(self, pipeline=pipeline)

    async def count_documents(self, query: dict[str, Any], limit: int | None = None) -> int:
        matches = [doc for doc in await self._all_documents() if _matches(doc, query)]
        return min(len(matches), limit) if limit is not None else len(matches)

    async def create_index(self, *args: Any, **kwargs: Any) -> None:
        return None

    async def create_indexes(self, *args: Any, **kwargs: Any) -> None:
        return None

    async def update_one(
        self, query: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> WriteResult:
        documents = await self._all_documents()
        current = next((doc for doc in documents if _matches(doc, query)), None)
        if current is None:
            if not upsert:
                return WriteResult()
            seed = {
                key: value
                for key, value in query.items()
                if not key.startswith("$") and not isinstance(value, dict)
            }
            updated = _update_document(seed, update, inserting=True)
            document_id = _document_id(updated, self.name)
            updated["_id"] = document_id
            await self._save(updated, document_id, upsert=True)
            return WriteResult(upserted_id=document_id)
        if any(key.startswith("$") for key in update):
            updated = await self._apply_operators(str(current["_id"]), update)
            if updated is None:
                return WriteResult()
        else:
            updated = _update_document(current, update)
            await self._patch(updated)
        return WriteResult(matched_count=1, modified_count=int(updated != current))

    async def update_many(
        self, query: dict[str, Any], update: dict[str, Any]
    ) -> WriteResult:
        documents = [
            doc for doc in await self._all_documents() if _matches(doc, query)
        ]
        modified = 0
        for current in documents:
            if any(key.startswith("$") for key in update):
                updated = await self._apply_operators(str(current["_id"]), update)
                if updated is not None:
                    modified += int(updated != current)
            else:
                updated = _update_document(current, update)
                await self._patch(updated)
                modified += int(updated != current)
        return WriteResult(matched_count=len(documents), modified_count=modified)

    async def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        return_document: Any = False,
    ) -> dict[str, Any] | None:
        current = await self.find_one(query)
        if current is None:
            return None
        if any(key.startswith("$") for key in update):
            updated = await self._apply_operators(str(current["_id"]), update)
            if updated is None:
                return None
        else:
            updated = _update_document(current, update)
            await self._patch(updated)
        return updated if return_document is True else current

    async def replace_one(
        self, query: dict[str, Any], replacement: dict[str, Any], upsert: bool = False
    ) -> WriteResult:
        current = await self.find_one(query)
        if current is None:
            if not upsert:
                return WriteResult()
            return await self.insert_one(replacement)
        document_id = str(current["_id"])
        updated = dict(replacement)
        updated["_id"] = document_id
        await self._patch(updated)
        return WriteResult(matched_count=1, modified_count=int(updated != current))

    async def delete_one(self, query: dict[str, Any]) -> WriteResult:
        current = await self.find_one(query)
        if current is None:
            return WriteResult()
        await self._delete_document(str(current["_id"]))
        return WriteResult(deleted_count=1)

    async def _delete_document(self, document_id: str) -> None:
        await supabase_request(
            "DELETE",
            TABLE_PATH,
            service_role=True,
            params={
                "collection_name": f"eq.{self.name}",
                "document_id": f"eq.{document_id}",
            },
            headers={"Prefer": "return=minimal"},
        )

    async def delete_many(self, query: dict[str, Any]) -> WriteResult:
        documents = [
            doc for doc in await self._all_documents() if _matches(doc, query)
        ]
        for document in documents:
            await self._delete_document(str(document["_id"]))
        return WriteResult(deleted_count=len(documents))


class SupabaseDatabase:
    def __getitem__(self, collection_name: str) -> SupabaseCollection:
        return SupabaseCollection(collection_name)

    def __getattr__(self, collection_name: str) -> SupabaseCollection:
        if collection_name.startswith("_"):
            raise AttributeError(collection_name)
        return self[collection_name]


db = SupabaseDatabase()
