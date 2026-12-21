import json
import random

from scripts.check_expansion import has_answer
from src.config import ROOT, get_driver
from src.question_types import question_type
from src.retrieval import GraphRetriever, fact_to_text, prune_facts

SEED = 44
PER_TYPE = 30
TYPES = ["1-hop", "2-hop"]
HOPS = [1, 2]
LIMITS = [None, 50, 100, 200]   # None = tanpa pemangkasan
SHOW_LIMIT = 100                # contoh gagal ditampilkan untuk batas ini
SHOWN = 5


def main():
    with open(ROOT / "data/raw/kqapro/train.json", encoding="utf-8") as f:
        train = json.load(f)
    rng = random.Random(SEED)
    samples = []
    for kind in TYPES:
        pool = [i for i, q in enumerate(train)
                if question_type(q["program"]) == kind]
        samples += [(kind, i) for i in rng.sample(pool, PER_TYPE)]

    results, misses = {}, []
    with get_driver() as driver:
        retriever = GraphRetriever(driver)
        for kind, index in samples:
            item = train[index]
            for hops in HOPS:
                # retrieval hanya menerima teks soal; jawaban untuk mengukur
                result = retriever.retrieve(item["question"], hops)
                ranked = result["facts"]
                rank = next((n for n, f in enumerate(ranked, 1)
                             if has_answer(f, item["answer"])), None)
                for limit in LIMITS:
                    kept = prune_facts(ranked, limit)
                    found = rank is not None and (limit is None
                                                  or rank <= limit)
                    tokens = sum(len(fact_to_text(f)) for f in kept) // 4
                    results.setdefault((kind, hops, limit), []).append(
                        (found, len(kept), tokens))
                if int(kind[0]) == hops and rank is not None \
                        and rank > SHOW_LIMIT:
                    misses.append((kind, index, item, result, rank))

    print(f"{'tipe':<7}{'hop':>4}{'batas':>8}{'jawaban ada%':>14}"
          f"{'rata fakta':>12}{'perkiraan token':>17}")
    summary = []
    for (kind, hops, limit), rows in results.items():
        found = 100 * sum(r[0] for r in rows) / len(rows)
        facts = sum(r[1] for r in rows) / len(rows)
        # perkiraan kasar: 1 token sekitar 4 huruf
        tokens = sum(r[2] for r in rows) / len(rows)
        label = "semua" if limit is None else limit
        print(f"{kind:<7}{hops:>4}{label:>8}{found:>14.1f}"
              f"{facts:>12.1f}{tokens:>17.0f}")
        summary.append({"type": kind, "hops": hops, "max_facts": limit,
                        "answer_found_percent": round(found, 1),
                        "mean_facts": round(facts, 1),
                        "mean_tokens_estimate": round(tokens)})

    print(f"\nJawaban di luar {SHOW_LIMIT} teratas "
          f"(hop sesuai tipe): {len(misses)} soal. Contoh:")
    for kind, index, item, result, rank in misses[:SHOWN]:
        ranked = result["facts"]
        answer = next(f for f in ranked if has_answer(f, item["answer"]))
        print(f"\n[{kind}] train-{index}: {item['question']}")
        print("  kata petunjuk :", result["cues"])
        print(f"  fakta jawaban : peringkat {rank} dari {len(ranked)}, "
              f"skor {answer['score']}: {fact_to_text(answer)}")
        for fact in ranked[:3]:
            print(f"  teratas       : skor {fact['score']}: "
                  f"{fact_to_text(fact)}")

    (ROOT / "results/retrieval_train.json").write_text(json.dumps(
        {"seed": SEED, "per_type": PER_TYPE, "summary": summary},
        indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()