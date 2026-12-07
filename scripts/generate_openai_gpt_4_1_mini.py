from generation_common import run_models

MODEL = ("openai-gpt-4.1-mini", "openai", "gpt-4.1-mini", 4, {})

if __name__ == "__main__":
    raise SystemExit(run_models([MODEL]))
