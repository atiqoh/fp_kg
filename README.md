# GraphRAG pada KQA Pro

Sistem tanya-jawab yang membandingkan LLM tanpa RAG dengan GraphRAG pada
10 soal validasi dari dataset KQA Pro. Final project mata kuliah Knowledge
Graph, Program Magister.

## Model

| Peran | Penyedia | Model | Temperature |
|---|---|---|---|
| Generator | Groq | `qwen/qwen3.8-27b` | 0 |
| Judge | Google Gemini | `gemini-3.1-flash-lite` | 0 |

Semua pengaturan ada di `configs/config.yaml`.

## Lingkungan

- Python 3.14.5
- Neo4j Community 2026.11.0 dengan Java 21

Di macOS, Neo4j dipasang dengan Homebrew. Password awal harus diatur sebelum
Neo4j dinyalakan pertama kali:

```bash
brew install neo4j
neo4j-admin dbms set-initial-password 'password_anda'
neo4j start
```

Neo4j Browser tersedia di http://localhost:7474.

## Instalasi

```bash
git clone https://github.com/atiqoh/fp_kg.git
cd fp_kg
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Isi `.env` dengan API key Groq, API key Gemini, dan password Neo4j.

## Data

Dataset tidak disertakan di repositori. Unduh dari
[drt/kqa_pro](https://huggingface.co/datasets/drt/kqa_pro):

```bash
mkdir -p data/raw/kqapro
for f in kb train val; do
  curl -L -o "data/raw/kqapro/$f.json" \
    "https://huggingface.co/datasets/drt/kqa_pro/resolve/main/$f.json"
done
```

## Membangun graf

Nyalakan Neo4j (`neo4j start`), lalu jalankan perintah di bawah. Skrip ini
**mengosongkan database Neo4j** sebelum memuat data.

```bash
python -m scripts.build_graph
python -m scripts.check_relations
```

| Isi graf | Jumlah |
|---|---|
| Entitas | 16.960 |
| Konsep | 794 |
| Nilai literal | 113.894 |
| Relasi `REL` | 217.950 |
| Relasi `HAS_VALUE` | 174.539 |
| Relasi `INSTANCE_OF` | 17.325 |

Biaya indexing tersimpan di `results/indexing_cost.json`.

## Skrip lain

| Perintah | Fungsi |
|---|---|
| `python -m scripts.explore_data` | Melihat struktur dataset |
| `python -m scripts.count_types` | Menghitung soal per tipe dan per hop |
| `python -m scripts.check_llm` | Menguji koneksi ke kedua LLM |