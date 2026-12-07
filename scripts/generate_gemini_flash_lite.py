from generation_common import run_models

MODEL = ("gemini-flash", "gemini", "gemini-3.1-flash-lite", 0, {})

if __name__ == "__main__":
    raise SystemExit(run_models([MODEL]))
