from src.metrics import exact_match, f1_score, hit_at_1

# jawaban model, jawaban emas, lalu EM, F1, Hit@1 yang diharapkan
CASES = [
    ("The Kettering.", ["Kettering"], 1, 1.0, 1),
    ("Kettering; Corby", ["Kettering"], 0, 0.67, 1),
    ("New York City", ["New York"], 0, 0.8, 0),
    ("London", ["Kettering"], 0, 0.0, 0),
]

for answer, golds, *expected in CASES:
    result = [exact_match(answer, golds),
              round(f1_score(answer, golds), 2),
              hit_at_1(answer, golds)]
    status = "OK" if result == expected else "SALAH"
    print(f"{answer:<18} EM={result[0]} F1={result[1]} "
          f"Hit@1={result[2]} {status}")
