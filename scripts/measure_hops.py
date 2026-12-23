import argparse
import json
import resource
import time

from src.config import CONFIG, ROOT, get_driver
from src.retrieval import GraphRetriever


def peak_memory_mb():
    """Memori tertinggi proses ini; di macOS ru_maxrss dalam byte."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-index", type=int, required=True)
    parser.add_argument("--hops", type=int, nargs="+", default=[1, 2, 3])
    args = parser.parse_args()

    with open(ROOT / "data/raw/kqapro/train.json", encoding="utf-8") as f:
        question = json.load(f)[args.train_index]["question"]
    print(f"train-{args.train_index}: {question}")

    with get_driver() as driver:
        retriever = GraphRetriever(driver)
        for hops in args.hops:
            start = time.perf_counter()
            result = retriever.retrieve(question, hops,
                                        CONFIG["retrieval"]["max_facts"])
            seconds = time.perf_counter() - start
            print(f"  {hops} hop: {result['total_facts']:>7} fakta, "
                  f"{seconds:6.1f} detik, memori puncak "
                  f"{peak_memory_mb():6.0f} MB")


if __name__ == "__main__":
    main()