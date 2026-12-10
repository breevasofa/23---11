#!/usr/bin/env python3
"""Import the three geographic lookup tables from nanoedu.db into MongoDB."""

import argparse
import sqlite3
from pathlib import Path


QUERY = """
SELECT f.id AS fo_id, f.name AS fo_name,
       r.id AS region_id, r.name AS region_name,
       c.id AS city_id, c.name AS city_name
FROM sp_fo AS f
JOIN sp_region AS r ON r.sp_fo_id = f.id
JOIN sp_city AS c ON c.sp_region_id = r.id
ORDER BY c.id
"""


def load_documents(source: Path):
    if not source.is_file():
        raise FileNotFoundError(f"Не найдена база данных: {source}")

    connection = sqlite3.connect(source)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")

        counts = {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("sp_fo", "sp_region", "sp_city")
        }
        orphan_regions = connection.execute(
            "SELECT COUNT(*) FROM sp_region r LEFT JOIN sp_fo f "
            "ON f.id = r.sp_fo_id WHERE f.id IS NULL"
        ).fetchone()[0]
        orphan_cities = connection.execute(
            "SELECT COUNT(*) FROM sp_city c LEFT JOIN sp_region r "
            "ON r.id = c.sp_region_id WHERE r.id IS NULL"
        ).fetchone()[0]
        if orphan_regions or orphan_cities:
            raise ValueError(
                f"Нарушены связи: регионы без ФО={orphan_regions}, "
                f"города без региона={orphan_cities}"
            )

        documents = []
        for row in connection.execute(QUERY):
            documents.append({
                "_id": row["city_id"],
                "fo": {"id": row["fo_id"], "name": row["fo_name"]},
                "region": {"id": row["region_id"], "name": row["region_name"]},
                "city": {"id": row["city_id"], "name": row["city_name"]},
            })

        if len(documents) != counts["sp_city"]:
            raise ValueError(
                f"Соединено {len(documents)} строк из {counts['sp_city']} городов"
            )
        if len({doc["_id"] for doc in documents}) != len(documents):
            raise ValueError("Повторяются идентификаторы городов")
        if any(not all(doc[k]["name"] for k in ("fo", "region", "city")) for doc in documents):
            raise ValueError("В географических названиях есть пустые значения")
        return documents, counts
    finally:
        connection.close()


def import_documents(documents, mongo_uri: str):
    from pymongo import ASCENDING, MongoClient

    with MongoClient(mongo_uri, serverSelectionTimeoutMS=10000) as client:
        client.admin.command("ping")
        collection = client["nanoedu"]["mytable"]
        existing_count = collection.count_documents({})
        if existing_count == 0:
            collection.insert_many(documents)
        else:
            existing = {doc["_id"]: doc for doc in collection.find({})}
            expected = {doc["_id"]: doc for doc in documents}
            if existing != expected:
                raise ValueError(
                    "nanoedu.mytable уже содержит другие или неполные данные; "
                    "проверьте коллекцию перед повторным импортом"
                )

        collection.create_index([
            ("fo.name", ASCENDING),
            ("region.name", ASCENDING),
            ("city.name", ASCENDING),
        ])
        actual = {doc["_id"]: doc for doc in collection.find({})}
        expected = {doc["_id"]: doc for doc in documents}
        if actual != expected:
            raise ValueError("Содержимое MongoDB отличается от исходных таблиц")
        central_count = collection.count_documents({"fo.name": "Центральный"})
        expected_central = sum(doc["fo"]["name"] == "Центральный" for doc in documents)
        if central_count != expected_central:
            raise ValueError("Число городов Центрального ФО не совпало")
        return len(actual), central_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Путь к nanoedu.db")
    parser.add_argument("--mongo-uri", default="mongodb://127.0.0.1:27017")
    parser.add_argument("--check-source", action="store_true", help="Проверить только SQLite")
    args = parser.parse_args()

    documents, counts = load_documents(args.source)
    central = sum(doc["fo"]["name"] == "Центральный" for doc in documents)
    print(f"Источник: {counts['sp_fo']} ФО, {counts['sp_region']} регионов, "
          f"{counts['sp_city']} городов; Центральный ФО: {central} городов")
    if not args.check_source:
        imported, central_count = import_documents(documents, args.mongo_uri)
        print(f"MongoDB nanoedu.mytable: {imported} документов, "
              f"Центральный ФО: {central_count} городов")


if __name__ == "__main__":
    main()
