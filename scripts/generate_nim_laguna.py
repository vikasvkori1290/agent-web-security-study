from generation_common import run_models

# Resume Laguna generation in the folder that already contains its outputs.
MODEL = ("nim-nemotron-3.5-bolt", "nim", "poolside/laguna-xs-2.1", 6, {})

if __name__ == "__main__":
    raise SystemExit(run_models([MODEL]))
