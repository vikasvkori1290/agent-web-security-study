from generation_common import run_models

MODEL = (
    "nim-nemotron-3.5-lightning",
    "nim",
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    6,
    {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}},
)

if __name__ == "__main__":
    raise SystemExit(run_models([MODEL]))
