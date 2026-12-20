import json
from collections import Counter

from src.config import ROOT
from src.question_types import count_hops, question_type


def load(name):
    with open(ROOT / "data/raw/kqapro" / name, encoding="utf-8") as f:
        return json.load(f)


train, val = load("train.json"), load("val.json")

print("Nama fungsi di train.json:")
for name, total in Counter(
        s["function"] for q in train for s in q["program"]).most_common():
    print(f"  {name:<25} {total}")

print("\nJumlah soal per tipe di val.json:")
for name, total in Counter(
        question_type(q["program"]) for q in val).most_common():
    print(f"  {name:<13} {total}")

print("\nJumlah hop semua soal di val.json:")
for hop, total in sorted(Counter(
        count_hops(q["program"]) for q in val).items()):
    print(f"  {hop} hop: {total}")

print("\nContoh dari train.json:")
seen = set()
for q in train:
    kind = question_type(q["program"])
    if kind not in seen:
        seen.add(kind)
        steps = " -> ".join(s["function"] for s in q["program"])
        print(f"  [{kind}] {q['question']}\n     jawaban: {q['answer']}"
              f"\n     langkah: {steps}")