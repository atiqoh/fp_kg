import json
import random

from src.config import ROOT, get_driver
from src.linking import EntityLinker, make_key, tokenize
from src.question_types import question_type

SEED = 42
PER_TYPE = 10
TYPES = ["1-hop", "2-hop", "3-hop+", "perbandingan", "agregasi", "kendala"]


def name_key(name):
    return make_key(tokenize(name))


def inputs_of(program, function, position):
    return {name_key(step["inputs"][position]) for step in program
            if step["function"] == function}


def mean(numbers):
    return round(sum(numbers) / len(numbers), 2) if numbers else None


def percent(flags):
    return round(100 * sum(flags) / len(flags), 1) if flags else None


def evaluate(linker, index, item, kind):
    # linker hanya menerima teks soal; program dipakai untuk mengukur saja
    result = linker.link(item["question"])
    entities = {name_key(linker.names[i]) for m in result["entities"]
                for i in m["candidates"]}
    concepts = {name_key(linker.names[i]) for i in result["concepts"]}
    values = {name_key(k.split("|", 1)[1]) for k in result["values"]}

    program = item["program"]
    expected = inputs_of(program, "Find", 0)
    missing = [key for key in expected if key not in entities and not (
        key not in linker.entities and key in concepts)]
    anchors = (inputs_of(program, "FilterConcept", 0) & concepts) | (
        inputs_of(program, "FilterStr", 1) & (values | entities))
    return {
        "id": f"train-{index}", "type": kind, "question": item["question"],
        "has_find": bool(expected), "found": not missing,
        "missing": [" ".join(key) for key in missing],
        "has_anchor": bool(anchors),
        "candidates": sum(len(m["candidates"]) for m in result["entities"]),
        "selected": sum(len(m["selected"]) for m in result["entities"]),
        "mentions": [f'{m["text"]} ({m["source"]}, {len(m["candidates"])})'
                     for m in result["entities"]],
    }


def main():
    with open(ROOT / "data/raw/kqapro/train.json", encoding="utf-8") as f:
        train = json.load(f)
    pool = {kind: [] for kind in TYPES}
    for index, item in enumerate(train):
        kind = question_type(item["program"])
        if kind in pool:
            pool[kind].append(index)

    rng = random.Random(SEED)
    with get_driver() as driver:
        linker = EntityLinker(driver)
        rows = [evaluate(linker, index, train[index], kind)
                for kind in TYPES for index in rng.sample(pool[kind], PER_TYPE)]

    summary = {}
    for kind in [*TYPES, "semua"]:
        group = [r for r in rows if kind in (r["type"], "semua")]
        with_find = [r for r in group if r["has_find"]]
        without = [r for r in group if not r["has_find"]]
        summary[kind] = {
            "soal_dengan_find": len(with_find),
            "semua_entitas_ditemukan_persen":
                percent([r["found"] for r in with_find]),
            "rata_kandidat": mean([r["candidates"] for r in with_find]),
            "rata_terpilih": mean([r["selected"] for r in with_find]),
            "soal_tanpa_find": len(without),
            "tanpa_find_petunjuk_ditemukan_persen":
                percent([r["has_anchor"] for r in without]),
            "tanpa_find_rata_kandidat": mean([r["candidates"] for r in without]),
        }

    print(f"{'':<13}|{'DENGAN Find':^34}|{'TANPA Find':^26}")
    print(f"{'tipe':<13}|{'soal':>5}{'ditemukan%':>11}{'kandidat':>9}"
          f"{'terpilih':>9}|{'soal':>5}{'petunjuk%':>11}{'kandidat':>10}")
    for kind, s in summary.items():
        cells = ["-" if v is None else v for v in s.values()]
        print(f"{kind:<13}|{cells[0]:>5}{cells[1]:>11}{cells[2]:>9}"
              f"{cells[3]:>9}|{cells[4]:>5}{cells[5]:>11}{cells[6]:>10}")

    failed = [r for r in rows if r["has_find"] and not r["found"]]
    print(f"\nGagal: {len(failed)} soal. Contoh:")
    for r in rng.sample(failed, min(5, len(failed))):
        print(f"\n[{r['type']}] {r['id']}: {r['question']}")
        print("  tidak ditemukan:", r["missing"])
        print("  yang ditemukan :", r["mentions"])

    output = {"seed": SEED, "per_type": PER_TYPE,
              "summary": summary, "rows": rows}
    (ROOT / "results/linking_train.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()