from generation_common import run_models

MODEL = (
    "groq-qwen3.8-27b",
    "groq",
    "qwen/qwen3.8-27b",
    12,
    {"reasoning_effort": "none", "max_completion_tokens": 3500},
)

if __name__ == "__main__":
    raise SystemExit(run_models([MODEL]))
