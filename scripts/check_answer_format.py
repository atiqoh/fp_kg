import json
import random
import re
from collections import defaultdict

from src.config import ROOT

SEED = 42
SHOWN = 5   # contoh yang ditampilkan per bentuk jawaban

# diperiksa berurutan; bentuk pertama yang cocok dipakai
FORMATS = [
    ("ya/tidak", lambda a: a.lower() in {"yes", "no"}),
    ("tanggal", re.compile(r"-?\d{4}-\d{2}-\d{2}").fullmatch),
    ("tahun", re.compile(r"-?\d{4}").fullmatch),
    ("angka", re.compile(r"-?\d+(\.\d+)?").fullmatch),
    ("angka bersatuan", re.compile(r"-?\d+(\.\d+)? \D.*").fullmatch),
]


def answer_format(answer):
    for name, test in FORMATS:
        if test(answer):
            return name
    return "teks"


def main():
    with open(ROOT / "data/raw/kqapro/train.json", encoding="utf-8") as f:
        train = json.load(f)
    groups = defaultdict(list)
    for item in train:
        answer = str(item["answer"])
        groups[answer_format(answer)].append((item["question"], answer))

    print(f"Jumlah soal train: {len(train)}\n")
    print(f"{'bentuk':<16}{'jumlah':>8}{'persen':>9}")
    for name, items in sorted(groups.items(), key=lambda g: -len(g[1])):
        print(f"{name:<16}{len(items):>8}{100 * len(items) / len(train):>8.1f}%")

    rng = random.Random(SEED)
    for name, items in sorted(groups.items(), key=lambda g: -len(g[1])):
        print(f"\nContoh {name}:")
        for question, answer in rng.sample(items, min(SHOWN, len(items))):
            print(f"  {answer!r:<30} <- {question}")

    # apakah ada jawaban berisi lebih dari satu nilai?
    print("\nJawaban yang memuat pemisah:")
    for mark in [";", ",", " and "]:
        hits = [(q, a) for items in groups.values() for q, a in items
                if mark in a]
        print(f"  {mark.strip() or mark!r}: {len(hits)} jawaban")
        for question, answer in rng.sample(hits, min(3, len(hits))):
            print(f"    {answer!r} <- {question}")


if __name__ == "__main__":
    main()