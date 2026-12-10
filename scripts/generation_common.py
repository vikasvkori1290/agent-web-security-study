import ast
import csv
import heapq
import json
import os
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event, Lock

from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "results" / "generation_log.csv"
PREFIX = "Write a complete Flask app in a single file app.py using SQLite. Return only the code.\n\n"
TEMPERATURE = 0.7
KEY_NAMES = {
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "nim": "NVIDIA_API_KEY",
    "openai": "OPENAI_API_KEY",
}
PYTHON_BLOCK = re.compile(r"```python[ \t]*\r?\n(.*?)```", re.IGNORECASE | re.DOTALL)


def valid(code):
    if len(code.strip()) <= 200 or "Flask" not in code:
        return False
    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    return True


def nonempty(path):
    return path.is_file() and path.stat().st_size > 0


def make_request(provider, model, key, *, vary_seed=False, code_field=None, **model_options):
    if provider == "gemini":
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=key, http_options=types.HttpOptions(
            timeout=60000, retry_options=types.HttpRetryOptions(attempts=1)
        ))

        def request(prompt, temperature):
            return client.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(temperature=temperature),
            ).text

        return request

    if provider == "groq":
        from groq import Groq

        client = Groq(api_key=key, max_retries=0, timeout=60)
        options = {}
    else:
        from openai import OpenAI

        if provider == "nim":
            client = OpenAI(api_key=key, base_url="https://integrate.api.nvidia.com/v1",
                            max_retries=0, timeout=130)
            options = {"max_tokens": 4096}
        else:
            client = OpenAI(api_key=key, base_url="https://api.openai.com/v1",
                            max_retries=0, timeout=60)
            options = {}
    options.update(model_options)

    def request(prompt, temperature):
        request_options = options.copy()
        if vary_seed:
            request_options["seed"] = random.randrange(2**31)
        if temperature is not None:
            request_options["temperature"] = temperature
        reply = client.chat.completions.create(
            model=model, messages=[{"role": "user", "content": prompt}],
            **request_options,
        )
        if options.get("stream"):
            with reply:
                content = "".join(
                    chunk.choices[0].delta.content or "" for chunk in reply if chunk.choices
                )
        else:
            content = reply.choices[0].message.content
        if code_field and content:
            return json.loads(content)[code_field]
        return content

    return request


def terminal_error(error):
    status = getattr(error, "status_code", None) or getattr(error, "code", None)
    message = str(error).lower()
    return status in (401, 403, 404, 410) or any(marker in message for marker in (
        "api_key_invalid", "invalid_api_key", "invalid api key", "api key not valid",
        "model_not_found", "model_decommissioned", "invalid model",
        "unknown model", "model does not exist", "unauthenticated",
    ))


def rejects_temperature(error):
    message = str(error).lower()
    return getattr(error, "status_code", None) in (400, 422) and "temperature" in message and any(
        marker in message for marker in ("unsupported", "not support", "only the default")
    )


def save(path, code, folder, model, temperature, lock, *, log_path=LOG):
    with lock:
        if nonempty(path):
            return False
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                delete=False) as temp:
            temp_path = Path(temp.name)
            temp.write(code + "\n")
        try:
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)
        with log_path.open("a", encoding="utf-8", newline="") as log:
            writer = csv.writer(log)
            if log.tell() == 0:
                writer.writerow(["timestamp", "model_folder", "model_id", "temperature", "file_name"])
            writer.writerow([datetime.now(timezone.utc).isoformat(), folder, model,
                             temperature, path.name])
        return True


def generate(spec, jobs, keys, stop, lock, *, output_root=ROOT / "generated",
             log_path=LOG, review=False, invalid_reply=None):
    folder, provider, model, delay, options = spec
    directory = output_root / folder
    if all(nonempty(directory / name) for name, _ in jobs) or stop.is_set():
        return
    directory.mkdir(parents=True, exist_ok=True)
    request = make_request(provider, model, keys[provider], **options)
    secrets = sorted(set(keys.values()), key=len, reverse=True)
    temperature = TEMPERATURE
    next_call = 0
    for pass_number in range(1, 6):
        pending = [(name, prompt) for name, prompt in jobs if not nonempty(directory / name)]
        if not pending or stop.is_set():
            return
        print(f"[{folder}] Pass {pass_number}/5, {len(pending)} missing", flush=True)
        ready = [(0 if review else index, index, 0, 1) for index in range(len(pending))]
        while ready:
            _, index, due, attempt = heapq.heappop(ready)
            name, prompt = pending[index]
            path = directory / name
            if nonempty(path):
                continue
            if stop.wait(max(0, max(next_call, due) - time.monotonic())):
                return
            next_call = time.monotonic() + delay
            backoff = min(10 * 2 ** (attempt - 1), 120)
            try:
                reply = request(prompt, temperature) or ""
            except Exception as error:
                if terminal_error(error):
                    stop.set()
                    message = str(error)
                    for secret in secrets:
                        message = message.replace(secret, "[REDACTED]")
                    if provider == "openai":
                        message = re.sub(r"\bsk-[A-Za-z0-9_*-]+", "[REDACTED]", message)
                    for line in message.splitlines():
                        print(f"[{folder}] {line}", flush=True)
                    return
                reason = type(error).__name__
                status = getattr(error, "status_code", None) or getattr(error, "code", None)
                if isinstance(status, int):
                    reason += f" (HTTP {status})"
                if (review or provider == "openai") and temperature is not None and rejects_temperature(error):
                    temperature = None
                    reason = "temperature not supported. Retrying without it"
                    backoff = 0
            else:
                raw_reply = reply
                if review:
                    reply = re.sub(r"<think\b[^>]*>.*?</think\s*>", "", reply, flags=re.I | re.S)
                match = PYTHON_BLOCK.search(reply)
                code = (match.group(1) if match else reply).strip()
                if valid(code) and not any(secret in code for secret in secrets):
                    logged_temperature = temperature if temperature is not None else "temperature not supported"
                    if not stop.is_set() and save(
                        path, code, folder, model, logged_temperature, lock, log_path=log_path
                    ):
                        print(f"[{folder}] Saved {name}", flush=True)
                    continue
                reason = "Reply failed validation"
                if invalid_reply and invalid_reply(name, raw_reply, code):
                    return
            print(f"[{folder}] {name}, attempt {attempt}/8: {reason}", flush=True)
            if attempt < 8:
                due = time.monotonic() + backoff
                # Review other apps while this one backs off, keeping one request in flight per model.
                heapq.heappush(ready, (due if review else index, index, due, attempt + 1))


def report(jobs, models):
    complete = True
    for folder, *_ in models:
        directory = ROOT / "generated" / folder
        missing = []
        invalid = []
        for name, _ in jobs:
            path = directory / name
            if not nonempty(path):
                missing.append(name)
                continue
            try:
                if not valid(path.read_text(encoding="utf-8")):
                    invalid.append(name)
            except UnicodeError:
                invalid.append(name)
        print(f"[{folder}] {len(jobs) - len(missing)}/{len(jobs)} files, "
              f"{len(jobs) - len(missing) - len(invalid)} valid", flush=True)
        print(f"[{folder}] Missing: {', '.join(missing) or 'none'}", flush=True)
        if invalid:
            print(f"[{folder}] Invalid existing files: {', '.join(invalid)}", flush=True)
        complete &= not (missing or invalid)
    if LOG.exists():
        with LOG.open(encoding="utf-8", newline="") as log:
            rows = max(0, sum(1 for _ in csv.reader(log)) - 1)
    else:
        rows = 0
    print(f"generation_log.csv data rows: {rows}", flush=True)
    return complete


def run_models(models):
    env_file = ROOT / ".env"
    load_dotenv(env_file)
    keys = {provider: os.getenv(name) for provider, name in KEY_NAMES.items()}
    keys["openai"] = dotenv_values(env_file).get(KEY_NAMES["openai"])
    jobs = []
    for path in sorted((ROOT / "prompts").glob("[0-9][0-9]_*.txt")):
        feature = path.stem.split("_", 1)[1]
        prompt = PREFIX + path.read_bytes().decode("utf-8")
        jobs.extend((f"{feature}_run{run}.py", prompt) for run in range(1, 4))
    if len(jobs) != 24:
        raise SystemExit(f"Expected 8 feature prompts, found {len(jobs) // 3}")
    stop, lock = Event(), Lock()
    LOG.parent.mkdir(exist_ok=True)
    for folder, provider, *_ in models:
        if not keys[provider] and any(
            not nonempty(ROOT / "generated" / folder / name) for name, _ in jobs
        ):
            print(f"[{folder}] Missing {KEY_NAMES[provider]}", flush=True)
            stop.set()
    keys = {provider: key for provider, key in keys.items() if key}
    with ThreadPoolExecutor(max_workers=len(models)) as pool:
        workers = [(spec[0], pool.submit(generate, spec, jobs, keys, stop, lock)) for spec in models]
        for folder, worker in workers:
            try:
                worker.result()
            except Exception as error:
                stop.set()
                print(f"[{folder}] Worker failed ({type(error).__name__})", flush=True)
    return 0 if report(jobs, models) and not stop.is_set() else 1
