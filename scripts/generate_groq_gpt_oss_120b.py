from generation_common import run_models

MODEL = ("groq-gpt-oss-120b", "groq", "openai/gpt-oss-120b", 0, {})

if __name__ == "__main__":
    raise SystemExit(run_models([MODEL]))
