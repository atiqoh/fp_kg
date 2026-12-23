# GraphRAG pada KQA Pro

Sistem tanya-jawab yang membandingkan LLM tanpa RAG dengan GraphRAG pada
10 soal validasi dari dataset KQA Pro. Final project mata kuliah Knowledge
Graph, Program Magister.

## Hasil

Generator yang sama untuk semua konfigurasi, 10 soal validasi.

| Konfigurasi | EM | F1 | Hit@1 | Accuracy (judge) | Token masuk rata-rata | Total token |
|---|---|---|---|---|---|---|
| Tanpa RAG | 0,40 | 0,47 | 0,40 | 0,40 | 306 | 3.117 |
| GraphRAG 2 hop | **0,70** | **0,75** | **0,70** | **0,70** | 4.121 | 41.276 |

Ablasi jumlah hop (judge hanya dijalankan pada perbandingan utama, sehingga
ablasi dilaporkan dengan EM, F1, dan Hit@1):

| Hop | EM | F1 | Hit@1 | Token masuk rata-rata |
|---|---|---|---|---|
| 1 | 0,50 | 0,55 | 0,50 | 1.627 |
| 2 | 0,70 | 0,75 | 0,70 | 4.121 |
| 3 | 0,40 | 0,45 | 0,40 | 4.449 |

- Vonis judge dibandingkan dengan pemeriksaan manual pada 20 vonis:
  20/20 sepakat, Cohen's kappa 1,00.
- Biaya indexing: memuat graf 12,07 detik, membuat indeks 0,93 detik,
  0 token LLM.
- Rincian per soal: `results/per_question.csv`. Ringkasan:
  `results/summary.json`.

## Model

| Peran | Penyedia | Model | Parameter |
|---|---|---|---|
| Generator | Groq | `qwen/qwen3.8-27b` | temperature 0, reasoning_effort "none", max_completion_tokens 256 |
| Judge | Google Gemini | `gemini-3.1-flash-lite` | temperature 0, max_output_tokens 200 |

Judge berasal dari keluarga model yang berbeda dengan generator. Cadangan
`openai/gpt-oss-120b` tercatat di konfigurasi tetapi tidak dipakai dan tidak
aktif otomatis. Semua pengaturan ada di `configs/config.yaml`.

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

Isi `.env` dengan `GROQ_API_KEY`, `GEMINI_API_KEY`, dan password Neo4j.
Berkas `.env` tercantum di `.gitignore` dan tidak pernah di-commit.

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

Aturan pemakaian data:

- Field `program`, `sparql`, `choices`, dan jawaban emas tidak pernah masuk
  ke retrieval atau prompt. Field tersebut hanya dipakai untuk memilih soal
  dan menganalisis kesalahan.
- Retrieval hanya dikembangkan dengan soal dari `train.json`. Evaluasi
  retrieval pada soal train tidak memanggil LLM.

## Menjalankan ulang

Semua perintah dijalankan dari folder `fp_kg` dengan `.venv` aktif dan
Neo4j menyala.

### 1. Membangun graf

Skrip ini **mengosongkan database Neo4j** sebelum memuat data.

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

### 2. Soal validasi

`data/questions.jsonl` berisi 10 soal yang dipilih acak secara
terstratifikasi dengan seed 42: 3 soal 1-hop, 3 soal 2-hop, 1 soal 3-hop+,
1 perbandingan, 1 agregasi, dan 1 kendala. Berkas ini sudah dikunci;
`scripts/select_questions.py` menolak menimpanya.

### 3. Evaluasi retrieval pada soal train (tanpa LLM)

```bash
python -m scripts.evaluate_retrieval
```

Mengukur seberapa sering jawaban muncul di fakta hasil retrieval pada 60 soal
train (seed 44). Batas `max_facts: 200` dipilih dari hasil ini.

### 4. Generasi jawaban

```bash
python -m scripts.generate --mode norag
python -m scripts.generate --mode graphrag --hops 2
python -m scripts.generate --mode graphrag --hops 1   # ablasi
python -m scripts.generate --mode graphrag --hops 3   # ablasi
```

Setiap jawaban langsung disimpan ke `results/generations/*.jsonl` beserta
prompt lengkap, parameter, model yang menjawab, waktu panggilan, serta token
masuk dan keluar. Proses yang terputus bisa dilanjutkan karena soal yang sudah
dijawab dilewati. Skrip memberi jeda sesuai batas Groq (30 permintaan/menit,
8.000 token/menit, 7.000 token masuk/menit) dan menunggu sesuai `retry-after`
bila mendapat error 429. Proses berhenti bila model yang menjawab berbeda
dari konfigurasi.

### 5. LLM-as-judge

```bash
python -m scripts.judge
```

Judge menilai jawaban tanpa RAG dan GraphRAG 2 hop (20 item) dengan urutan
acak (seed 42) dan tanpa mengetahui konfigurasinya. Keluaran berupa JSON
`{"verdict", "reason"}`.

- `results/judge/manual_sheet.csv`: lembar pemeriksaan manual berisi soal,
  jawaban emas, dan jawaban model, tanpa konfigurasi dan tanpa vonis judge.
- `results/judge/verdicts.jsonl`: vonis judge (berkas terpisah).
- `results/judge/manual_check_b.csv`: hasil pemeriksaan manual partner.

### 6. Menghitung metrik

```bash
python -m scripts.evaluate
```

Menulis `results/per_question.csv` dan `results/summary.json`, lalu mencetak
tabel hasil, EM per tipe soal, kesepakatan judge dengan pemeriksaan manual,
dan biaya indexing.

## Skrip lain

| Perintah | Fungsi |
|---|---|
| `python -m scripts.explore_data` | Melihat struktur dataset |
| `python -m scripts.count_types` | Menghitung soal per tipe dan per hop |
| `python -m scripts.check_llm` | Menguji koneksi ke kedua LLM |
| `python -m scripts.check_metrics` | Menguji fungsi EM, F1, dan Hit@1 |
| `python -m scripts.check_answer_format` | Memeriksa normalisasi format jawaban |
| `python -m scripts.show_prompt` | Menampilkan prompt untuk satu soal |
| `python -m scripts.measure_hops` | Mengukur jumlah fakta, waktu, dan memori per hop |

## Struktur repositori

```
configs/config.yaml        pengaturan model, Neo4j, dan retrieval
src/                       kode inti: konfigurasi, retrieval, prompt, metrik
scripts/                   skrip yang dijalankan dengan python -m scripts.<nama>
data/questions.jsonl       10 soal validasi yang dikunci
results/generations/       log setiap pemanggilan generator
results/judge/             lembar manual, vonis judge, pemeriksaan manual
results/per_question.csv   hasil per soal untuk semua konfigurasi
results/summary.json       ringkasan metrik, kesepakatan judge, biaya indexing
```

## Keterbatasan

- Batas prompt 5.000 token diperkirakan dari jumlah karakter dibagi 4;
  hitungan Groq bisa sekitar 35% lebih tinggi.
- Pada 3 hop, sebagian besar fakta dibuang oleh batas token, sehingga ablasi
  mengukur 3 hop yang sudah dipangkas.
- Dengan 10 soal, satu soal setara dengan 10 poin persentase.