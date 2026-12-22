import argparse
import json
import time
from datetime import datetime

from groq import Groq, RateLimitError

from src.config import CONFIG, ROOT, get_driver
from src.prompts import build_messages
from src.retrieval import GraphRetriever

TOKENS_PER_MINUTE = 8000         # batas Groq gratis
INPUT_TOKENS_PER_MINUTE = 7000   # batas token masuk (dari pesan error 413)
REQUESTS_PER_MINUTE = 30
MAX_WAITS = 10                   # paling banyak 10 kali menunggu 429 per soal


def load_questions(train_index):
    """Hanya ID dan teks soal yang dibaca; jawaban emas tidak disentuh."""
    if train_index is not None:   # uji coba skrip dengan satu soal train
        with open(ROOT / "data/raw/kqapro/train.json", encoding="utf-8") as f:
            item = json.load(f)[train_index]
        return [{"question_id": f"train-{train_index}",
                 "question": item["question"]}]
    with open(ROOT / "data/questions.jsonl", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return [{"question_id": r["question_id"], "question": r["question"]}
            for r in rows]


def output_path(mode, hops, train_index):
    name = "norag" if mode == "norag" else f"graphrag_{hops}hop"
    if train_index is not None:
        name = f"uji_train_{name}"
    return ROOT / "results/generations" / f"{name}.jsonl"


def estimate_tokens(messages):
    """Perkiraan kasar: sekitar 4 karakter per token."""
    return sum(len(m["content"]) for m in messages) // 4


def fit_to_budget(question, facts, max_tokens):
    """Buang fakta berperingkat terendah sampai prompt muat."""
    kept = list(facts)
    while kept and estimate_tokens(build_messages(question, kept)) > max_tokens:
        kept.pop()
    return kept


def call_generator(client, messages):
    """Satu panggilan; bila 429, tunggu sesuai retry-after lalu ulangi."""
    for attempt in range(MAX_WAITS + 1):
        try:
            return client.chat.completions.create(
                messages=messages, **CONFIG["generator"])
        except RateLimitError as error:
            if attempt == MAX_WAITS:
                raise
            wait = float(error.response.headers.get("retry-after", 60))
            print(f"  429 dari Groq, tunggu {wait:.0f} detik (retry-after)")
            time.sleep(wait + 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["norag", "graphrag"], required=True)
    parser.add_argument("--hops", type=int, default=CONFIG["retrieval"]["hops"])
    parser.add_argument("--train-index", type=int)
    args = parser.parse_args()
    hops = args.hops if args.mode == "graphrag" else None
    max_facts = CONFIG["retrieval"]["max_facts"] if hops else None
    max_tokens = CONFIG["retrieval"]["max_prompt_tokens"]

    path = output_path(args.mode, hops, args.train_index)
    path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if path.exists():
        with open(path, encoding="utf-8") as f:
            done = {json.loads(line)["question_id"] for line in f
                    if line.strip()}
    todo = [q for q in load_questions(args.train_index)
            if q["question_id"] not in done]
    print(f"{len(done)} soal sudah selesai, {len(todo)} soal akan dijawab "
          f"-> {path.relative_to(ROOT)}")
    if not todo:
        return

    client = Groq(max_retries=0)   # 429 ditangani sendiri di atas
    driver = get_driver() if hops else None
    retriever = GraphRetriever(driver) if driver else None
    try:
        with open(path, "a", encoding="utf-8") as out:
            for number, item in enumerate(todo, 1):
                record = {"question_id": item["question_id"],
                          "mode": args.mode, "hops": hops,
                          "max_facts": max_facts}
                facts = None
                if retriever:
                    start = time.perf_counter()
                    result = retriever.retrieve(item["question"], hops,
                                                max_facts)
                    facts = fit_to_budget(item["question"], result["facts"],
                                          max_tokens)
                    record.update(
                        retrieval_seconds=round(time.perf_counter() - start, 2),
                        total_facts=result["total_facts"],
                        max_prompt_tokens=max_tokens,
                        facts_dropped_for_tokens=len(result["facts"])
                        - len(facts),
                        facts_in_prompt=len(facts),
                        skipped=result["skipped"])
                messages = build_messages(item["question"], facts)

                response = call_generator(client, messages)
                if response.model != CONFIG["generator"]["model"]:
                    raise SystemExit(f"Model yang menjawab berbeda: "
                                     f"{response.model}. Proses dihentikan.")
                choice, usage = response.choices[0], response.usage
                record.update(
                    called_at=datetime.now().astimezone().isoformat(
                        timespec="seconds"),
                    model=response.model,
                    parameters=CONFIG["generator"],
                    messages=messages,
                    answer=(choice.message.content or "").strip(),
                    finish_reason=choice.finish_reason,
                    prompt_tokens=usage.prompt_tokens,
                    completion_tokens=usage.completion_tokens)
                # disimpan segera supaya proses yang terputus bisa dilanjutkan
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                dropped = record.get("facts_dropped_for_tokens")
                print(f"{item['question_id']}: {record['answer']!r} "
                      f"(masuk {usage.prompt_tokens}, keluar "
                      f"{usage.completion_tokens}, {choice.finish_reason}"
                      + (f", fakta dibuang {dropped}" if dropped else "") + ")")

                if number < len(todo):
                    pause = max(60 / REQUESTS_PER_MINUTE,
                                60 * usage.total_tokens / TOKENS_PER_MINUTE,
                                60 * usage.prompt_tokens
                                / INPUT_TOKENS_PER_MINUTE)
                    print(f"  jeda {pause:.0f} detik")
                    time.sleep(pause)
    finally:
        if driver:
            driver.close()


if __name__ == "__main__":
    main()