import math
from collections import Counter

from src.linking import STOPWORDS, EntityLinker, make_key, tokenize

MAX_PASS_THROUGH = 500   # relasi terbanyak bagi konsep/nilai yang ditembus
BATCH_SIZE = 1000
PREDICATE_WEIGHT = 2     # kata soal di nama relasi dihitung dua kali
SAME_PLURAL = {"series", "species", "news"}


def is_value(node):
    """Nilai literal ditandai kunci "tipe|teks"; simpul lain memakai ID."""
    return "|" in node


def stem(word):
    """Bentuk tunggal sederhana: universities -> university, awards -> award."""
    if word in SAME_PLURAL or len(word) <= 3 or not word.endswith("s"):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("sses", "xes", "ches", "shes")):
        return word[:-2]
    if word.endswith("ss"):
        return word
    return word[:-1]


def content_words(text):
    return {stem(w) for w in make_key(tokenize(text)) if w not in STOPWORDS}


def fact_to_text(fact):
    text = f'{fact["subject"]} | {fact["predicate"]} | {fact["object"]}'
    return f'{text} [{fact["qualifiers"]}]' if fact["qualifiers"] else text


def prune_facts(facts, max_facts):
    """Urutkan menurut skor; pada skor sama, tiap relasi bergiliran."""
    ordered = sorted(facts, key=lambda f: (-f["score"], f["hop"],
                                           fact_to_text(f)))
    turn, keyed = Counter(), []
    for fact in ordered:
        group = (fact["anchor"], fact["predicate"])
        keyed.append((-fact["score"], turn[group], fact["hop"],
                      fact_to_text(fact), fact))
        turn[group] += 1
    ranked = [item[-1] for item in sorted(keyed, key=lambda k: k[:4])]
    return ranked if max_facts is None else ranked[:max_facts]


class GraphRetriever:
    def __init__(self, driver):
        self.driver = driver
        self.linker = EntityLinker(driver)

    def retrieve(self, question, hops, max_facts=None):
        """Ambil fakta sejauh sejumlah hop, beri skor, lalu pangkas."""
        links = self.linker.link(question)
        mentioned = set(links["concepts"]) | set(links["values"])
        start = sorted({i for mention in links["entities"]
                        for i in mention["selected"]})
        skipped = []
        if not start:
            start, skipped = self._limit(sorted(mentioned))
        # kata petunjuk = kata soal selain nama entitas yang sudah dikenali
        named = set()
        for mention in links["entities"]:
            named |= content_words(mention["text"])
        cues = content_words(question) - named

        facts, skipped_later = self._expand(start, hops, mentioned)
        facts = self._score(facts, start, cues, hops)
        return {"links": links, "start": start, "cues": sorted(cues),
                "total_facts": len(facts),
                "facts": prune_facts(facts, max_facts),
                "skipped": skipped + skipped_later}

    def _expand(self, start, hops, mentioned):
        """Kumpulkan fakta dan dari simpul mana setiap fakta dicapai."""
        facts, skipped = {}, []
        visited, frontier = set(start), list(start)
        for hop in range(1, hops + 1):
            entities, ends = [], []
            for row in self._edges(frontier):
                fact = facts.setdefault(row["rel_id"], {
                    "hop": hop, "subject": row["subject"],
                    "predicate": row["predicate"] or "instance of",
                    "object": row["object"],
                    "qualifiers": row["qualifiers"] or "", "links": [],
                })
                fact["links"].append((hop, row["source"], row["neighbor"]))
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

    @staticmethod
    def _score(facts, start, cues, hops):
        """Skor jalur: skor simpul asal + bobot kata petunjuk di fakta ini."""
        words = [content_words(fact_to_text(f)) for f in facts]
        relation_words = [content_words(f'{f["predicate"]} {f["qualifiers"]}')
                          for f in facts]
        # kata yang muncul di banyak fakta kurang membedakan (mirip IDF)
        df = Counter(w for ws in words for w in ws & cues)
        weight = {w: math.log((len(facts) + 1) / (df[w] + 1)) for w in cues}
        own = [sum(weight[w] for w in ws & cues)
               + (PREDICATE_WEIGHT - 1) * sum(weight[w] for w in rs & cues)
               for ws, rs in zip(words, relation_words)]

        node_score = {node: 0.0 for node in start}
        for fact in facts:
            fact["score"], fact["anchor"] = float("-inf"), None
        for hop in range(1, hops + 1):
            # skor simpul dibekukan selama satu hop supaya tidak menumpuk
            found = {}
            for fact, own_score in zip(facts, own):
                for link_hop, source, neighbor in fact["links"]:
                    if link_hop != hop:
                        continue
                    score = round(node_score.get(source, 0.0) + own_score, 6)
                    if score > fact["score"]:
                        fact["score"], fact["anchor"] = score, source
                    # simpul yang sudah punya skor tidak diubah lagi
                    if neighbor not in node_score:
                        found[neighbor] = max(found.get(neighbor, score),
                                              score)
            node_score.update(found)
        for fact in facts:
            del fact["links"]
        return facts

    def _edges(self, nodes):
        groups = [("Node", "id", [n for n in nodes if not is_value(n)]),
                  ("Value", "key", [n for n in nodes if is_value(n)])]
        for label, prop, ids in groups:
            for i in range(0, len(ids), BATCH_SIZE):
                yield from self.driver.execute_query(
                    f"""UNWIND $ids AS id
                        MATCH (n:{label} {{{prop}: id}})-[r]-(m)
                        WITH id, r, m, startNode(r) AS h, endNode(r) AS t
                        RETURN id AS source,
                               elementId(r) AS rel_id,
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