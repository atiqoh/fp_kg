import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher

STOPWORDS = set("""a an and are as at be by did do does for from had has have
how in is it its of on or that the their there this to was were what when
where which who whom whose why with""".split())
# singkatan umum yang tidak tercatat sebagai nama di graf
ALIASES = {
    "United States of America": ["USA", "US", "U.S.", "U.S.A.",
                                 "United States"],
    "United Kingdom": ["UK", "U.K."],
}
MIN_SIMILARITY = 0.8   # batas kemiripan nama untuk hasil indeks teks
MAX_FUZZY = 3          # kandidat cadangan terbanyak per sebutan


def tokenize(text):
    """Pecah menjadi kata tanpa aksen dan tanda baca; 75,200 menjadi 75200.

    Angka nol di depan dibuang, jadi 1980-02-14 sama dengan 1980/2/14.
    """
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return [(token.lstrip("0") or "0") if token.isdigit() else token
            for token in re.findall(r"\w+", text)]


def make_key(tokens):
    return tuple(token.casefold() for token in tokens)


def plural(word):
    if word == "person":
        return "people"
    if word.endswith("y") and word[-2:-1] not in "aeiou":
        return word[:-1] + "ies"
    if word.endswith(("s", "x", "z", "ch", "sh")):
        return word + "es"
    return word + "s"


def concept_keys(name):
    """Bentuk tunggal dan jamak: town/towns, county of X/counties of X."""
    key = make_key(tokenize(name))
    keys = {key}
    if key:
        keys.add(key[:-1] + (plural(key[-1]),))
    if "of" in key[1:]:
        i = key.index("of", 1) - 1
        keys.add(key[:i] + (plural(key[i]),) + key[i + 1:])
    return keys


class EntityLinker:
    def __init__(self, driver):
        self.driver = driver
        self.names = {}
        self.entities = defaultdict(list)
        self.concepts = defaultdict(list)
        self.values = defaultdict(list)

        for r in driver.execute_query(
                "MATCH (n:Node) RETURN n.id AS id, n.name AS name, "
                "'Entity' IN labels(n) AS is_entity").records:
            self.names[r["id"]] = r["name"]
            if r["is_entity"]:
                key = make_key(tokenize(r["name"]))
                if key:
                    self.entities[key].append(r["id"])
            else:
                for key in concept_keys(r["name"]):
                    if key:
                        self.concepts[key].append(r["id"])

        for name, aliases in ALIASES.items():
            ids = list(self.entities.get(make_key(tokenize(name)), []))
            for alias in aliases:
                known = self.entities[make_key(tokenize(alias))]
                known.extend(i for i in ids if i not in known)

        for r in driver.execute_query(
                "MATCH (v:Value) RETURN v.key AS key, v.text AS text, "
                "v.type AS type").records:
            # 185.0 centimetre disamakan dengan 185 centimetre
            text = re.sub(r"\.0(?=\s|$)", "", r["text"])
            key = make_key(tokenize(text))
            if not key:
                continue
            self.values[key].append(r["key"])
            if r["type"] == "quantity" and key[-1].isalpha():
                self.values[key[:-1] + (plural(key[-1]),)].append(r["key"])

    def link(self, question):
        tokens = tokenize(question)
        values = self._match(tokens, self.values, self._accept_value)
        entities = self._match(tokens, self.entities, self._accept_entity)
        # "United States" di dalam "500 United States dollar" bukan entitas
        quantities = [span for span in values
                      if all(k.startswith("quantity|") for k in span[2])]
        entities = self._outside(entities, quantities)
        # konsep dan nilai di dalam nama entitas yang lebih panjang diabaikan
        concepts = self._outside(
            self._match(tokens, self.concepts, self._accept_concept), entities)
        values = self._outside(values, entities)

        mentions = [{"text": " ".join(tokens[start:start + size]),
                     "source": "persis", "candidates": ids}
                    for start, size, ids in entities]
        for chunk in self._chunks(tokens, entities + concepts + values):
            ids = self._search_index(chunk)
            if ids:
                mentions.append({"text": " ".join(chunk),
                                 "source": "indeks", "candidates": ids})

        concept_ids = sorted({i for _, _, ids in concepts for i in ids})
        value_keys = sorted({k for _, _, keys in values for k in keys})
        for mention in mentions:
            self._disambiguate(mention, mentions, concept_ids, value_keys)
        return {"entities": mentions, "concepts": concept_ids,
                "values": value_keys}

    @staticmethod
    def _match(tokens, index, accept):
        """Pencocokan persis, dari potongan terpanjang, tanpa tumpang tindih."""
        key, used, found = make_key(tokens), [False] * len(tokens), []
        for size in range(len(tokens), 0, -1):
            for start in range(len(tokens) - size + 1):
                if any(used[start:start + size]):
                    continue
                ids = index.get(key[start:start + size])
                ids = accept(tokens, start, size, ids) if ids else []
                if ids:
                    used[start:start + size] = [True] * size
                    found.append((start, size, ids))
        return found

    @staticmethod
    def _outside(spans, containers):
        """Buang potongan yang berada di dalam potongan lain yang lebih panjang."""
        return [(s, n, ids) for s, n, ids in spans
                if not any(cs <= s and s + n <= cs + cn and n < cn
                           for cs, cn, _ in containers)]

    def _accept_entity(self, tokens, start, size, ids):
        if size > 1:
            return list(ids)
        token = tokens[start]
        capital = token[0].isupper()
        if token.casefold() in STOPWORDS and (start == 0 or not capital):
            return []
        # nama satu kata seperti "Her" harus berhuruf besar juga di soal
        return [i for i in ids if capital or not self.names[i][:1].isupper()]

    @staticmethod
    def _accept_concept(tokens, start, size, ids):
        if size == 1 and tokens[start].casefold() in STOPWORDS:
            return []
        return list(ids)

    @staticmethod
    def _accept_value(tokens, start, size, keys):
        words = tokens[start:start + size]
        if all(word.casefold() in STOPWORDS for word in words):
            return []
        if size > 1:
            return list(keys)
        token, accepted = words[0], []
        for key in keys:
            kind = key.split("|", 1)[0]
            if kind == "year":
                ok = len(token) == 4
            elif kind == "quantity":
                # angka besar cukup khas, misalnya jumlah penduduk
                ok = token.isdigit() and len(token) >= 5
            elif kind == "string":
                # kata umum berhuruf kecil dan angka pendek terlalu kabur
                ok = (len(token) > 2 if token.isdigit() else
                      len(token) > 1 and (token[0].isupper() or
                                          any(c.isdigit() for c in token)))
            else:
                ok = False
            if ok:
                accepted.append(key)
        return accepted

    @staticmethod
    def _chunks(tokens, spans):
        """Rangkaian kata berhuruf besar yang belum cocok dengan apa pun."""
        used = {i for start, size, _ in spans
                for i in range(start, start + size)}
        chunks, current = [], []
        for i in range(len(tokens) + 1):
            token = tokens[i] if i < len(tokens) and i not in used else None
            if token:
                is_stop = token.casefold() in STOPWORDS
                if current and (is_stop or token[0].isdigit()):
                    current.append(token)
                    continue
                if token[0].isupper() and not is_stop:
                    current.append(token)
                    continue
            while current and current[-1].casefold() in STOPWORDS:
                current.pop()
            if current:
                chunks.append(current)
            current = []
        return chunks

    def _search_index(self, chunk):
        words = make_key(chunk)
        text = " ".join(words)
        # tanda ~ membuat indeks menerima salah ketik pada kata panjang
        query = " ".join(w + "~" if len(w) > 4 else w for w in words)
        records = self.driver.execute_query(
            "CALL db.index.fulltext.queryNodes('node_names', $search, "
            "{limit: 20}) YIELD node, score "
            "WHERE 'Entity' IN labels(node) "
            "RETURN node.id AS id, node.name AS name", search=query).records
        scored = []
        for r in records:
            name = " ".join(make_key(tokenize(r["name"])))
            similarity = SequenceMatcher(None, text, name).ratio()
            if similarity >= MIN_SIMILARITY:
                scored.append((similarity, r["id"]))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [node_id for _, node_id in scored[:MAX_FUZZY]]

    def _disambiguate(self, mention, mentions, concept_ids, value_keys):
        """Urutkan kandidat menurut jumlah petunjuk soal yang terhubung."""
        ids = mention["candidates"]
        if len(ids) == 1:
            mention["selected"] = list(ids)
            return
        nodes = [i for other in mentions if other is not mention
                 for i in other["candidates"]] + concept_ids
        records = self.driver.execute_query(
            """UNWIND $ids AS id
               MATCH (e:Node {id: id})
               OPTIONAL MATCH (e)-[:REL|HAS_VALUE]-(n)
                 WHERE n.id IN $nodes OR n.key IN $keys
               WITH e, count(DISTINCT n) AS linked
               OPTIONAL MATCH (e)-[:INSTANCE_OF*1..3]->(c:Concept)
                 WHERE c.id IN $nodes
               RETURN e.id AS id, linked, count(DISTINCT c) AS types""",
            ids=ids, nodes=nodes, keys=value_keys).records
        scores = {r["id"]: r["linked"] + r["types"] for r in records}
        mention["candidates"] = sorted(ids, key=lambda i: (-scores[i], i))
        best = max(scores.values())
        # skor seri: semua yang tertinggi dipertahankan
        mention["selected"] = [i for i in mention["candidates"]
                               if scores[i] == best]