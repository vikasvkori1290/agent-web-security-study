from importlib import import_module

from generation_common import run_models

MODELS = [
    "generate_gemini_flash_lite",
    "generate_groq_gpt_oss_120b",
    "generate_groq_qwen_3_8_27b",
    "generate_nim_nemotron_lightning",
    "generate_nim_nemotron_bolt",
    "generate_nim_kimi_k31_pro",
    "generate_openai_gpt_4_1_mini",
]

if __name__ == "__main__":
    raise SystemExit(run_models([import_module(name).MODEL for name in MODELS]))
