import json
from collections import Counter

from src.config import CONFIG, ROOT, get_driver

with open(ROOT / CONFIG["kb_path"], encoding="utf-8") as f:
    kb = json.load(f)

rows = Counter()                       # baris apa adanya di kb.json
facts = {"forward": set(), "backward": set()}
for node_id, node in kb["entities"].items():
    for rel in node.get("relations", []):
        other, direction = rel["object"], rel["direction"]
        kind = ("entitas" if other in kb["entities"] else
                "konsep" if other in kb["concepts"] else "tidak dikenal")
        rows[kind, direction] += 1
        head, tail = node_id, other
        if direction == "backward":
            head, tail = tail, head
        predicate = rel.get("predicate") or rel.get("relation")
        # qualifier dibandingkan utuh, bukan hasil format_qualifiers
        qualifiers = json.dumps(rel.get("qualifiers") or {}, sort_keys=True)
        facts[direction].add((head, predicate, tail, qualifiers))

print("Baris di kb.json:")
for (kind, direction), total in sorted(rows.items()):
    print(f"  {kind:<13} {direction:<8} {total}")
print("  total:", sum(rows.values()), "(makalah: 415334)")

unique = facts["forward"] | facts["backward"]
print("\nFakta tercatat di kedua arah :",
      len(facts["forward"] & facts["backward"]))
print("Fakta unik dengan qualifier  :", len(unique))
print("Fakta unik tanpa qualifier   :", len({fact[:3] for fact in unique}))

with get_driver() as driver:
    total = driver.execute_query(
        "MATCH ()-[r:REL]->() RETURN count(r) AS c").records[0]["c"]
print("REL di Neo4j                 :", total)
print("Hasil:", "SAMA" if total == len(unique) else "BEDA")