import csv
import json
from collections import defaultdict
from statistics import mean

from src.config import ROOT
from src.metrics import exact_match, f1_score, hit_at_1

RUNS = ["norag", "graphrag_1hop", "graphrag_2hop", "graphrag_3hop"]
GENERATIONS = ROOT / "results/generations"
VERDICTS = ROOT / "results/judge/verdicts.jsonl"
MANUAL = ROOT / "results/judge/manual_check_b.csv"
LABELS = ("correct", "incorrect")


def load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def score_rows(questions, verdicts):
    rows = []
    for run in RUNS:
        path = GENERATIONS / f"{run}.jsonl"
        if not path.exists():   # ablasi yang belum dijalankan dilewati
            continue
        answers = {r["question_id"]: r for r in load_jsonl(path)}
        missing = [q["question_id"] for q in questions
                   if q["question_id"] not in answers]
        if missing:
            raise SystemExit(f"{run}: belum ada jawaban untuk {missing}")
        for question in questions:
            qid, golds = question["question_id"], question["gold_answers"]
            generated, verdict = answers[qid], verdicts.get((run, qid))
            rows.append({
                "question_id": qid, "type": question["type"], "config": run,
                "question": question["question"],
                "gold_answers": "; ".join(golds),
                "answer": generated["answer"],
                "em": exact_match(generated["answer"], golds),
                "f1": round(f1_score(generated["answer"], golds), 4),
                "hit_at_1": hit_at_1(generated["answer"], golds),
                "judge_verdict": verdict["verdict"] if verdict else "",
                "accuracy": int(verdict["verdict"] == "correct")
                if verdict else "",
                "prompt_tokens": generated["prompt_tokens"],
                "completion_tokens": generated["completion_tokens"],
                "facts_in_prompt": generated.get("facts_in_prompt", ""),
                "total_facts": generated.get("total_facts", ""),
                "judge_prompt_tokens": verdict["prompt_tokens"]
                if verdict else "",
                "judge_output_tokens": verdict["output_tokens"]
                if verdict else "",
            })
    return rows


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["config"]].append(row)
    summary = {}
    for run, items in groups.items():
        judged = [r["accuracy"] for r in items if r["accuracy"] != ""]
        summary[run] = {
            "questions": len(items),
            "em": mean(r["em"] for r in items),
            "f1": mean(r["f1"] for r in items),
            "hit_at_1": mean(r["hit_at_1"] for r in items),
            # Accuracy hanya bila semua soal konfigurasi ini sudah dinilai
            "accuracy": mean(judged) if len(judged) == len(items) else None,
            "mean_prompt_tokens": mean(r["prompt_tokens"] for r in items),
            "mean_completion_tokens": mean(r["completion_tokens"]
                                           for r in items),
            "total_tokens": sum(r["prompt_tokens"] + r["completion_tokens"]
                                for r in items),
            "judge_tokens": sum(r["judge_prompt_tokens"]
                                + r["judge_output_tokens"]
                                for r in items if r["judge_verdict"]),
        }
    return summary


def judge_agreement(verdicts):
    """Bandingkan vonis judge dengan pemeriksaan manual partner per item."""
    if not MANUAL.exists():
        return None
    with open(MANUAL, encoding="utf-8-sig", newline="") as f:
        manual = {r["item"]: r["manual_verdict"].strip().lower()
                  for r in csv.DictReader(f)}
    judge = {v["item"]: v["verdict"] for v in verdicts.values()}
    bad = [i for i, v in manual.items() if v not in LABELS]
    if bad or set(manual) != set(judge):
        raise SystemExit(f"Lembar manual belum lengkap atau tidak cocok: {bad}")
    items = sorted(judge)
    agree = [i for i in items if judge[i] == manual[i]]
    observed = len(agree) / len(items)
    # kesepakatan yang diharapkan bila keduanya menilai secara acak
    expected = sum((sum(judge[i] == label for i in items) / len(items))
                   * (sum(manual[i] == label for i in items) / len(items))
                   for label in LABELS)
    kappa = 1.0 if expected == 1 else (observed - expected) / (1 - expected)
    return {"items": len(items), "agree": len(agree),
            "agreement": observed, "cohen_kappa": kappa,
            "disagreements": [i for i in items if i not in agree]}


def main():
    questions = load_jsonl(ROOT / "data/questions.jsonl")
    verdicts = ({(v["run"], v["question_id"]): v
                 for v in load_jsonl(VERDICTS)} if VERDICTS.exists() else {})
    rows = score_rows(questions, verdicts)

    with open(ROOT / "results/per_question.csv", "w", encoding="utf-8-sig",
              newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    summary = summarize(rows)
    agreement = judge_agreement(verdicts)
    indexing = json.loads((ROOT / "results/indexing_cost.json").read_text())
    (ROOT / "results/summary.json").write_text(
        json.dumps({"configs": summary, "judge_agreement": agreement,
                    "indexing_cost": indexing},
                   indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"{'konfigurasi':<15}{'EM':>6}{'F1':>7}{'Hit@1':>7}{'Acc':>6}"
          f"{'token masuk':>13}{'token keluar':>14}{'total':>8}")
    for run, s in summary.items():
        accuracy = "-" if s["accuracy"] is None else f"{s['accuracy']:.2f}"
        print(f"{run:<15}{s['em']:>6.2f}{s['f1']:>7.2f}{s['hit_at_1']:>7.2f}"
              f"{accuracy:>6}{s['mean_prompt_tokens']:>13.0f}"
              f"{s['mean_completion_tokens']:>14.1f}{s['total_tokens']:>8}")

    print("\nEM per tipe soal:")
    types = list(dict.fromkeys(q["type"] for q in questions))
    print(f"{'konfigurasi':<15}" + "".join(f"{t:>14}" for t in types))
    for run in summary:
        line = f"{run:<15}"
        for kind in types:
            ems = [r["em"] for r in rows
                   if r["config"] == run and r["type"] == kind]
            line += f"{sum(ems):>10}/{len(ems):<3}"
        print(line)

    if agreement:
        print(f"\nJudge vs manual: {agreement['agree']}/{agreement['items']} "
              f"sepakat ({agreement['agreement']:.0%}), "
              f"kappa {agreement['cohen_kappa']:.2f}, "
              f"tidak sepakat: {agreement['disagreements'] or '-'}")
    print(f"\nBiaya indexing: muat {indexing['load_seconds']} detik, "
          f"indeks {indexing['index_seconds']} detik, "
          f"token LLM {indexing['llm_tokens']}")
    print("Ditulis: results/per_question.csv, results/summary.json")


if __name__ == "__main__":
    main()