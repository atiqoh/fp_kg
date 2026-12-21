from src.linking import EntityLinker

MAX_PASS_THROUGH = 500   # relasi terbanyak bagi konsep/nilai yang ditembus
BATCH_SIZE = 1000


def is_value(node):
    """Nilai literal ditandai kunci "tipe|teks"; simpul lain memakai ID."""
    return "|" in node


def fact_to_text(fact):
    text = f'{fact["subject"]} | {fact["predicate"]} | {fact["object"]}'
    return f'{text} [{fact["qualifiers"]}]' if fact["qualifiers"] else text


class GraphRetriever:
    def __init__(self, driver):
        self.driver = driver
        self.linker = EntityLinker(driver)

    def retrieve(self, question, hops):
        """Ambil semua fakta di sekitar entitas soal, sejauh sejumlah hop."""
        links = self.linker.link(question)
        mentioned = set(links["concepts"]) | set(links["values"])
        start = sorted({i for mention in links["entities"]
                        for i in mention["selected"]})
        skipped = []
        if not start:
            start, skipped = self._limit(sorted(mentioned))
        facts, skipped_later = self._expand(start, hops, mentioned)
        return {"links": links, "start": start, "facts": facts,
                "skipped": skipped + skipped_later}

    def _expand(self, start, hops, mentioned):
        facts, skipped = {}, []
        visited, frontier = set(start), list(start)
        for hop in range(1, hops + 1):
            entities, ends = [], []
            for row in self._edges(frontier):
                # satu relasi bisa dicapai dari dua sisi; simpan sekali saja
                facts.setdefault(row["rel_id"], {
                    "hop": hop, "subject": row["subject"],
                    "predicate": row["predicate"] or "instance of",
                    "object": row["object"],
                    "qualifiers": row["qualifiers"] or "",
                })
                neighbor = row["neighbor"]
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                if row["is_entity"]:
                    entities.append(neighbor)
                elif neighbor in mentioned:
                    ends.append(neighbor)
            if hop < hops:
                passed, too_big = self._limit(ends)
                skipped += too_big
                frontier = entities + passed
        return list(facts.values()), skipped

    def _edges(self, nodes):
        groups = [("Node", "id", [n for n in nodes if not is_value(n)]),
                  ("Value", "key", [n for n in nodes if is_value(n)])]
        for label, prop, ids in groups:
            for i in range(0, len(ids), BATCH_SIZE):
                yield from self.driver.execute_query(
                    f"""UNWIND $ids AS id
                        MATCH (n:{label} {{{prop}: id}})-[r]-(m)
                        WITH r, m, startNode(r) AS h, endNode(r) AS t
                        RETURN elementId(r) AS rel_id,
                               h.name AS subject,
                               r.predicate AS predicate,
                               coalesce(t.name, t.text) AS object,
                               r.qualifiers AS qualifiers,
                               coalesce(m.id, m.key) AS neighbor,
                               'Entity' IN labels(m) AS is_entity
                        ORDER BY subject, predicate, object, rel_id""",
                    ids=ids[i:i + BATCH_SIZE]).records

    def _limit(self, nodes):
        """Pisahkan konsep/nilai yang boleh ditembus dari yang terlalu besar."""
        passed, too_big = [], []
        for node in nodes:
            label, prop = ("Value", "key") if is_value(node) else ("Node", "id")
            degree = self.driver.execute_query(
                f"MATCH (n:{label} {{{prop}: $node}})-[r]-() "
                "RETURN count(r) AS degree", node=node).records[0]["degree"]
            if degree <= MAX_PASS_THROUGH:
                passed.append(node)
            else:
                name = node if is_value(node) else self.linker.names[node]
                too_big.append(f"{name} ({degree} relasi)")
        return passed, too_big