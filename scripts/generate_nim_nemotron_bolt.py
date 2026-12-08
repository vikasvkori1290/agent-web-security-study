from generation_common import run_models

CODE_FIELD = "standalone_app_py"
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "app_file",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {CODE_FIELD: {"type": "string"}},
            "required": [CODE_FIELD],
            "additionalProperties": False,
        },
    },
}

MODEL = (
    "nim-nemotron-3.5-bolt-e4b",
    "nim",
    "nvidia/nemotron-3.5-bolt-e4b",
    6,
    {
        "max_tokens": 8192,
        "vary_seed": True,
        "response_format": RESPONSE_FORMAT,
        "code_field": CODE_FIELD,
    },
)

if __name__ == "__main__":
    raise SystemExit(run_models([MODEL]))
