import json
import random

from src.config import ROOT
from src.question_types import question_type

SEED = 42
QUOTA = {"1-hop": 3, "2-hop": 3, "3-hop+": 1,
         "perbandingan": 1, "agregasi": 1, "kendala": 1}
OUTPUT = ROOT / "data/questions.jsonl"

if OUTPUT.exists():
    raise SystemExit(f"{OUTPUT} sudah ada. Soal sudah dikunci.")

with open(ROOT / "data/raw/kqapro/val.json", encoding="utf-8") as f:
    val = json.load(f)

pool = {kind: [] for kind in QUOTA}
for index, item in enumerate(val):
    kind = question_type(item["program"])
    if kind in pool:
        pool[kind].append(index)

rng = random.Random(SEED)
rows = []
for kind, total in QUOTA.items():
    for index in rng.sample(pool[kind], total):
        rows.append({"question_id": f"val-{index}", "type": kind,
                     "question": val[index]["question"],
                     "gold_answers": [val[index]["answer"]]})

# ditulis sekaligus; mode "x" menolak menimpa berkas yang sudah ada
with open(OUTPUT, "x", encoding="utf-8", newline="\n") as f:
    f.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)

for row in rows:
    print(row)
print("Jumlah soal:", len(rows))
