import csv
import json
import os
import random
import time
from datetime import datetime
from typing import Literal

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from src.config import CONFIG, ROOT

SEED = 42
RUNS = ["norag", "graphrag_2hop"]   # 2 konfigurasi x 10 soal = 20 vonis
PAUSE = 5                           # detik antarpanggilan Gemini
MAX_WAITS = 5
SERVER_WAIT = 30                    # detik menunggu bila server Google 5xx
TIMEOUT_MS = 60_000                 # batas tunggu satu balasan (milidetik)
OUT = ROOT / "results/judge"

PROMPT = """You are grading an answer to a question against reference answers.

The answer is correct if it means the same entity, value, date, number or \
yes/no as one of the reference answers. Ignore differences in letter case, \
punctuation, articles, and date or number formatting. A number must have \
the same value, and a number with a unit must have the same value and unit. \
If several answers are given, it is correct only if every one of them is \
correct. An empty answer is incorrect.

Question: {question}
Reference answers: {gold}
Answer to grade: {answer}

Reply in JSON with "verdict" ("correct" or "incorrect") and a one-sentence \
"reason"."""


class Verdict(BaseModel):
    verdict: Literal["correct", "incorrect"]
    reason: str


def load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def build_items():
    """Gabungkan jawaban semua konfigurasi, acak, lalu beri nomor item."""
    questions = {q["question_id"]: q
                 for q in load_jsonl(ROOT / "data/questions.jsonl")}
    items = []
    for run in RUNS:
        for row in load_jsonl(ROOT / "results/generations" / f"{run}.jsonl"):
            question = questions[row["question_id"]]
            items.append({"run": run, "question_id": row["question_id"],
                          "question": question["question"],
                          "gold_answers": question["gold_answers"],
                          "answer": row["answer"]})
    items.sort(key=lambda i: (i["run"], i["question_id"]))
    random.Random(SEED).shuffle(items)
    for number, item in enumerate(items, 1):
        item["item"] = f"J{number:02d}"
    return items


def write_manual_sheet(items):
    """Lembar partner: tanpa nama konfigurasi dan tanpa vonis judge."""
    with open(OUT / "manual_sheet.csv", "w", encoding="utf-8-sig",
              newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["item", "question", "gold_answers", "model_answer",
                         "manual_verdict", "note"])
        for item in items:
            writer.writerow([item["item"], item["question"],
                             "; ".join(item["gold_answers"]),
                             item["answer"] or "(empty)", "", ""])


def ask_judge(client, prompt):
    """Ulangi permintaan yang sama bila 429 atau server Google bermasalah."""
    cfg = CONFIG["judge"]
    for attempt in range(MAX_WAITS + 1):
        try:
            return client.models.generate_content(
                model=cfg["model"], contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=cfg["temperature"],
                    max_output_tokens=cfg["max_output_tokens"],
                    response_mime_type="application/json",
                    response_schema=Verdict))
        except errors.ServerError as error:   # 5xx: masalah di server Google
            if attempt == MAX_WAITS:
                raise
            print(f"  server Gemini {error.code}, tunggu {SERVER_WAIT} detik")
            time.sleep(SERVER_WAIT)
        except errors.ClientError as error:   # 4xx: hanya 429 yang diulang
            if error.code != 429 or attempt == MAX_WAITS:
                raise
            print("  429 dari Gemini, tunggu 60 detik")
            time.sleep(60)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    items = build_items()
    if len(items) != 10 * len(RUNS):
        raise SystemExit(f"Jumlah jawaban {len(items)}, seharusnya "
                         f"{10 * len(RUNS)}. Periksa results/generations.")
    write_manual_sheet(items)

    path = OUT / "verdicts.jsonl"
    done = {r["item"] for r in load_jsonl(path)} if path.exists() else set()
    todo = [i for i in items if i["item"] not in done]
    print(f"{len(done)} vonis sudah ada, {len(todo)} akan dinilai")

    # batas waktu: bila balasan tidak datang, berhenti dengan error, bukan macet
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                          http_options=types.HttpOptions(timeout=TIMEOUT_MS))
    with open(path, "a", encoding="utf-8") as out:
        for number, item in enumerate(todo, 1):
            # judge hanya melihat soal, jawaban emas, dan jawaban model
            prompt = PROMPT.format(question=item["question"],
                                   gold="; ".join(item["gold_answers"]),
                                   answer=item["answer"] or "(empty)")
            response = ask_judge(client, prompt)
            if response.model_version != CONFIG["judge"]["model"]:
                raise SystemExit(f"Model judge berbeda: "
                                 f"{response.model_version}")
            if response.parsed is None:
                reason = response.candidates[0].finish_reason
                raise SystemExit(f"{item['item']}: output judge bukan JSON "
                                 f"yang sah (berhenti karena {reason}):\n"
                                 f"{response.text!r}")
            usage = response.usage_metadata
            record = {**item, "prompt": prompt,
                      "verdict": response.parsed.verdict,
                      "reason": response.parsed.reason,
                      "raw_output": response.text,
                      "model": response.model_version,
                      "parameters": CONFIG["judge"],
                      "called_at": datetime.now().astimezone().isoformat(
                          timespec="seconds"),
                      "prompt_tokens": usage.prompt_token_count,
                      "output_tokens": usage.candidates_token_count}
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            out.flush()
            print(f"{item['item']}: {record['verdict']}")
            if number < len(todo):
                time.sleep(PAUSE)


if __name__ == "__main__":
    main()