import os

from google import genai
from google.genai import types
from groq import Groq

from src.config import CONFIG

QUESTION = "What is the capital of Japan? Answer with the name only."


def check_generator():
    cfg = CONFIG["generator"]
    # max_retries=0: tepat satu panggilan
    response = Groq(max_retries=0).chat.completions.create(
        messages=[{"role": "user", "content": QUESTION}], **cfg)
    message, usage = response.choices[0].message, response.usage
    details = getattr(usage, "completion_tokens_details", None)
    print("Jawaban        :", message.content)
    print("Model diminta  :", cfg["model"])
    print("Model dari API :", response.model)
    print("Token masuk    :", usage.prompt_tokens)
    print("Token keluar   :", usage.completion_tokens)
    print("Reasoning token:", getattr(details, "reasoning_tokens", None))
    print("Teks penalaran :", getattr(message, "reasoning", None))


def check_judge():
    cfg = CONFIG["judge"]
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model=cfg["model"], contents=QUESTION,
        config=types.GenerateContentConfig(temperature=cfg["temperature"]))
    usage = response.usage_metadata
    print("Jawaban        :", response.text)
    print("Model diminta  :", cfg["model"])
    print("Model dari API :", response.model_version)
    print("Token masuk    :", usage.prompt_token_count)
    print("Token keluar   :", usage.candidates_token_count)
    print("Reasoning token:", usage.thoughts_token_count)


for name, check in [("GENERATOR", check_generator), ("JUDGE", check_judge)]:
    print(f"\n=== {name} ===")
    try:
        check()
    except Exception as error:  # satu gagal, yang lain tetap diuji
        print("DITOLAK:", type(error).__name__, error)