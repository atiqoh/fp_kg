import json

from src.config import CONFIG, ROOT, get_driver
from src.prompts import build_messages
from src.retrieval import GraphRetriever

INDEX = 4873   # soal train yang sudah dipakai di check_expansion


def show(messages):
    for message in messages:
        print(f"--- {message['role']} ---")
        print(message["content"])
    chars = sum(len(m["content"]) for m in messages)
    print(f"--- perkiraan token masuk: {chars // 4} ---\n")


def main():
    with open(ROOT / "data/raw/kqapro/train.json", encoding="utf-8") as f:
        question = json.load(f)[INDEX]["question"]
    settings = CONFIG["retrieval"]

    print("=" * 30, "TANPA RAG", "=" * 30)
    show(build_messages(question))

    with get_driver() as driver:
        result = GraphRetriever(driver).retrieve(
            question, settings["hops"], settings["max_facts"])
    print("=" * 30, "GRAPHRAG", "=" * 30)
    show(build_messages(question, result["facts"]))


if __name__ == "__main__":
    main()