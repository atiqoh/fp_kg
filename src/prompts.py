from src.retrieval import fact_to_text

# satu instruksi sistem untuk kedua konfigurasi (tanpa RAG dan GraphRAG)
SYSTEM_PROMPT = """You answer questions about entities such as people, places, \
creative works and organizations.

Reply with the answer only: no explanation, no full sentence, no quotation \
marks, no trailing period. Always give your best answer; never reply that \
you do not know.

Answer format:
- Yes/no question: yes or no, in lowercase.
- Full date: YYYY-MM-DD with two-digit month and day, for example 1957-03-27.
- Year: four digits, for example 1974. Give a full date only when the day \
and month are known.
- Number: digits only, without thousands separators and without a trailing \
.0, for example 141643 or 66.73933.
- Number with a unit: the number, a space, then the full English unit name \
in singular form, for example 154 minute or 66.73933 square kilometre.
- How many: a whole number, for example 3.
- Name of an entity: its full English name.
- Question about how two things are related: the name of the relation, for \
example occupation.
- More than one answer: separate them with "; "."""

FACTS_HEADER = """Facts from a knowledge graph, one per line, written as \
subject | relation | object [qualifiers]. Dates in the facts are written \
year/month/day."""


def build_messages(question, facts=None):
    """facts=None berarti tanpa RAG; daftar fakta berarti GraphRAG."""
    if facts is None:
        user = f"Question: {question}"
    else:
        context = "\n".join(fact_to_text(f) for f in facts) or "(no facts)"
        user = f"{FACTS_HEADER}\n{context}\n\nQuestion: {question}"
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user}]