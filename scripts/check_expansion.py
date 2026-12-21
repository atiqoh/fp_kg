import json
import random
import re
import time
from collections import Counter

from src.config import ROOT, get_driver
from src.linking import make_key, tokenize
from src.question_types import question_type
from src.retrieval import GraphRetriever, fact_to_text

SEED = 42
SHOWN = 15   # contoh fakta yang ditampilkan


def plain(text):
    text = re.sub(r"\.0(?=\s|$)", "", str(text))
    return " ".join(make_key(tokenize(text)))


def has_answer(fact, answer):
    """Jawaban harus sama persis dengan subjek, objek, atau nilai qualifier."""
    values = [fact["subject"], fact["object"]]
    for part in fact["qualifiers"].split("; "):
        value = part.split(": ", 1)[-1]
        values += [value] + value.split(", ")
    return plain(answer) in {plain(v) for v in values if v}


def check(retriever, index, item, kind, hops):
    start = time.perf_counter()
    # retrieval hanya menerima teks soal; jawaban dipakai untuk memeriksa
    result = retriever.retrieve(item["question"], hops)
    seconds = time.perf_counter() - start
    facts, names = result["facts"], retriever.linker.names
    matches = [f for f in facts if has_answer(f, item["answer"])]

    print(f"\n{'=' * 70}\n[{kind}] train-{index}, ekspansi {hops} hop")
    print("Soal         :", item["question"])
    print("Jawaban emas :", item["answer"])
    print("Simpul awal  :", [names.get(n, n) for n in result["start"]])
    print("Dilewati     :", result["skipped"] or "-")
    print("Jumlah fakta :", len(facts),
          dict(sorted(Counter(f["hop"] for f in facts).items())),
          f"dalam {seconds:.2f} detik")
    print("JAWABAN ADA  :", "YA" if matches else "TIDAK")
    print(f"Fakta yang memuat jawaban ({len(matches)}):")
    for fact in matches[:SHOWN]:
        print(f"  hop {fact['hop']}: {fact_to_text(fact)}")
    print(f"Contoh fakta terambil ({min(SHOWN, len(facts))} dari {len(facts)}):")
    for fact in random.Random(SEED).sample(facts, min(SHOWN, len(facts))):
        print(f"  hop {fact['hop']}: {fact_to_text(fact)}")


def main():
    with open(ROOT / "data/raw/kqapro/train.json", encoding="utf-8") as f:
        train = json.load(f)
    rng = random.Random(SEED)
    with get_driver() as driver:
        retriever = GraphRetriever(driver)
        for kind, hop_list in [("1-hop", [1]), ("2-hop", [1, 2])]:
            pool = [i for i, q in enumerate(train)
                    if question_type(q["program"]) == kind]
            index = rng.choice(pool)
            for hops in hop_list:
                check(retriever, index, train[index], kind, hops)


if __name__ == "__main__":
    main()