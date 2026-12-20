import json
import os
from datetime import datetime

from google import genai
from google.genai import types
from groq import Groq

from src.config import CONFIG, ROOT

QUESTION = "What is the capital of Japan? Answer with the name only."


def check_generator():
    cfg = CONFIG["generator"]
    # max_retries=0: tepat satu panggilan
    response = Groq(max_retries=0).chat.completions.create(
        messages=[{"role": "user", "content": QUESTION}], **cfg)
    message, usage = response.choices[0].message, response.usage.model_dump()
    details = usage.get("completion_tokens_details") or {}
    answer = message.content or ""
    return {
        "answer": answer,
        "model_returned": response.model,
        "reasoning_tokens_reported": details.get("reasoning_tokens"),
        "reasoning_text_found": bool(getattr(message, "reasoning", None)
                                     or "<think>" in answer),
        "usage": usage,
    }


def check_judge():
    cfg = CONFIG["judge"]
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model=cfg["model"], contents=QUESTION,
        config=types.GenerateContentConfig(temperature=cfg["temperature"]))
    usage = response.usage_metadata
    return {
        "answer": response.text,
        "model_returned": response.model_version,
        "reasoning_tokens_reported": usage.thoughts_token_count,
        "usage": usage.model_dump(mode="json", exclude_none=True),
    }


def main():
    report = {"checked_at": datetime.now().astimezone().isoformat()}
    for role, check in [("generator", check_generator),
                        ("judge", check_judge)]:
        cfg = CONFIG[role]
        result = {"parameters_sent": cfg}
        try:
            result.update(check())
            result["model_matches"] = result["model_returned"] == cfg["model"]
            # panggilan berhasil berarti semua parameter diterima API
            result["parameters_accepted"] = True
        except Exception as error:  # satu gagal, yang lain tetap diuji
            result["parameters_accepted"] = False
            result["error"] = f"{type(error).__name__}: {error}"
        report[role] = result

    generator = report["generator"]
    checks = {
        "generator: parameter diterima": generator["parameters_accepted"],
        "generator: nama model cocok": generator.get("model_matches", False),
        "generator: tanpa penalaran":
            generator["parameters_accepted"]
            and not generator["reasoning_tokens_reported"]
            and not generator["reasoning_text_found"],
        "judge: parameter diterima": report["judge"]["parameters_accepted"],
        "judge: nama model cocok": report["judge"].get("model_matches", False),
    }
    report["checks"] = checks

    text = json.dumps(report, indent=2, ensure_ascii=False)
    (ROOT / "results/llm_check.json").write_text(text, encoding="utf-8")
    print(text)
    for name, passed in checks.items():
        print("LOLOS" if passed else "GAGAL", "-", name)


if __name__ == "__main__":
    main()