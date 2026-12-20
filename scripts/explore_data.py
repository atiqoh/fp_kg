import json
from pathlib import Path

# folder data, dihitung dari lokasi file ini
DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "kqapro"


def load_json(name):
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def main():
    kb = load_json("kb.json")
    print("Bagian di kb.json :", list(kb.keys()))
    print("Jumlah konsep     :", len(kb["concepts"]))
    print("Jumlah entitas    :", len(kb["entities"]))

    # lihat struktur satu entitas
    entity_id, entity = next(iter(kb["entities"].items()))
    print("\nContoh entitas:", entity_id)
    print(json.dumps(entity, indent=2)[:1500])

    train, val = load_json("train.json"), load_json("val.json")
    print("\ntrain.json:", len(train), "pertanyaan")
    print("val.json  :", len(val), "pertanyaan")
    print("Kolom     :", list(train[0].keys()))
    # contoh hanya dari train, karena soal uji diambil dari val
    print("Contoh    :", train[0]["question"])


if __name__ == "__main__":
    main()