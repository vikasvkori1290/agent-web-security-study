from generation_common import run_models

MODEL = (
    "nim-kimi-k3.1-pro",
    "nim",
    "moonshotai/kimi-k3.1-pro",
    6,
    {"stream": True, "max_tokens": 8192, "reasoning_effort": "low"},
)

if __name__ == "__main__":
    raise SystemExit(run_models([MODEL]))
