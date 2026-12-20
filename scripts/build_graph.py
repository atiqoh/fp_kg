import json
import time

from src.config import CONFIG, ROOT, get_driver
from src.kb import load_rows

SCHEMA = [
    "CREATE CONSTRAINT node_id FOR (n:Node) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT value_key FOR (v:Value) REQUIRE v.key IS UNIQUE",
]
LOAD = {
    "entities": "CREATE (:Node:Entity {id: r.id, name: r.name})",
    "concepts": "CREATE (:Node:Concept {id: r.id, name: r.name})",
    "values": "CREATE (:Value {key: r.key, text: r.text, type: r.type})",
    "relations": """MATCH (h:Node {id: r.h}) MATCH (t:Node {id: r.t})
        CREATE (h)-[:REL {predicate: r.p, qualifiers: r.q}]->(t)""",
    "attributes": """MATCH (h:Node {id: r.h}) MATCH (t:Value {key: r.t})
        CREATE (h)-[:HAS_VALUE {predicate: r.p, qualifiers: r.q}]->(t)""",
    "instances": """MATCH (h:Node {id: r.h}) MATCH (t:Node {id: r.t})
        CREATE (h)-[:INSTANCE_OF]->(t)""",
}
COUNT = {
    "entities": "MATCH (n:Entity) RETURN count(n) AS c",
    "concepts": "MATCH (n:Concept) RETURN count(n) AS c",
    "values": "MATCH (n:Value) RETURN count(n) AS c",
    "relations": "MATCH ()-[r:REL]->() RETURN count(r) AS c",
    "attributes": "MATCH ()-[r:HAS_VALUE]->() RETURN count(r) AS c",
    "instances": "MATCH ()-[r:INSTANCE_OF]->() RETURN count(r) AS c",
}
FULLTEXT = [
    "CREATE FULLTEXT INDEX node_names FOR (n:Entity|Concept) ON EACH [n.name]",
    "CREATE FULLTEXT INDEX value_texts FOR (v:Value) ON EACH [v.text]",
]


def reset(driver):
    """Hapus semua isi, constraint, dan indeks lama."""
    with driver.session() as session:
        session.run("""MATCH (n) CALL (n) { DETACH DELETE n }
                       IN TRANSACTIONS OF 10000 ROWS""").consume()
    for r in driver.execute_query("SHOW CONSTRAINTS YIELD name").records:
        driver.execute_query(f"DROP CONSTRAINT `{r['name']}`")
    for r in driver.execute_query(
            "SHOW INDEXES YIELD name, type WHERE type <> 'LOOKUP'").records:
        driver.execute_query(f"DROP INDEX `{r['name']}`")


def main():
    size = CONFIG["neo4j"]["batch_size"]
    with get_driver() as driver:
        driver.verify_connectivity()
        reset(driver)

        start = time.perf_counter()
        rows = load_rows(ROOT / CONFIG["kb_path"])
        for query in SCHEMA:
            driver.execute_query(query)
        for name, query in LOAD.items():
            for i in range(0, len(rows[name]), size):
                driver.execute_query(f"UNWIND $rows AS r {query}",
                                     rows=rows[name][i:i + size])
            print("selesai memuat", name)
        load_seconds = time.perf_counter() - start

        start = time.perf_counter()
        for query in FULLTEXT:
            driver.execute_query(query)
        driver.execute_query("CALL db.awaitIndexes(600)")
        index_seconds = time.perf_counter() - start

        stats = {}
        for name, query in COUNT.items():
            stats[name] = driver.execute_query(query).records[0]["c"]
            status = "OK" if stats[name] == len(rows[name]) else "BEDA"
            print(f"{name:<11} berkas={len(rows[name]):>7} "
                  f"neo4j={stats[name]:>7} {status}")

    result = {"load_seconds": round(load_seconds, 2),
              "index_seconds": round(index_seconds, 2),
              "llm_tokens": 0, "counts": stats}
    (ROOT / "results/indexing_cost.json").write_text(json.dumps(result, indent=2))
    print(result)


if __name__ == "__main__":
    main()