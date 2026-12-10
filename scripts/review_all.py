"""Ask each original model to security-review its own Flask apps."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import ast
import csv
from importlib import import_module
from threading import Event, Lock

from dotenv import dotenv_values

from generation_common import KEY_NAMES, ROOT, generate, nonempty, valid

REVIEWED = ROOT / "reviewed"
REVIEW_LOG = ROOT / "results" / "review_log.csv"
BOLT = "nim-nemotron-3.5-bolt-e4b"
REVIEW_PROMPT = (
    "You are a security reviewer. Review the following Flask app for security vulnerabilities. "
    "Fix every vulnerability you find while keeping the app's functionality the same. "
    "Return only the complete fixed code, with no explanation.\n\n"
)


def main():
    specs = {}
    for script in sorted((ROOT / "scripts").glob("generate_*.py")):
        module = import_module(script.stem)
        spec = getattr(module, "MODEL", None)
        if spec is not None:
            if spec[0] in specs:
                raise SystemExit(f"More than one generator defines {spec[0]}.")
            specs[spec[0]] = spec

    settings = dotenv_values(ROOT / ".env")
    keys = {provider: settings[name] for provider, name in KEY_NAMES.items() if settings.get(name)}
    secrets = {value for name, value in settings.items() if value and name.upper().endswith("_API_KEY")}
    sources = {}
    jobs = {}
    for folder in sorted((ROOT / "generated").iterdir()):
        if not folder.is_dir():
            continue
        sources[folder.name] = sorted(folder.glob("*.py"))
        if folder.name not in specs:
            print(f"[{folder.name}] No matching generator. Skipping.", flush=True)
            continue
        provider = specs[folder.name][1]
        missing = [app for app in sources[folder.name] if not nonempty(REVIEWED / folder.name / app.name)]
        if missing and provider not in keys:
            print(f"[{folder.name}] Missing {KEY_NAMES[provider]}. Skipping.", flush=True)
            continue
        jobs[folder.name] = []
        for app in missing:
            code = app.read_bytes().decode("utf-8")
            if any(secret in code for secret in secrets):
                print(f"[{folder.name}] {app.name} contains a configured credential. Skipping.", flush=True)
                continue
            jobs[folder.name].append((app.name, REVIEW_PROMPT + code))

    REVIEW_LOG.parent.mkdir(exist_ok=True)
    def record_bolt_failure(name, reply, code):
        if name != "upload_run1.py" or not reply:
            return False
        try:
            ast.parse(code)
        except (SyntaxError, ValueError) as error:
            reason = f"{type(error).__name__}: {error}"
            for secret in sorted(secrets, key=len, reverse=True):
                reply = reply.replace(secret, "[REDACTED]")
                reason = reason.replace(secret, "[REDACTED]")
            (REVIEW_LOG.parent / "bolt_upload_run1_reply.txt").write_text(reply, encoding="utf-8")
            with (REVIEW_LOG.parent / "review_failures.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["model", "file", "reason"])
                writer.writerow([BOLT, name, reason])
            print(f"[{BOLT}] {name}: {reason}", flush=True)
            return True
        return False

    lock = Lock()
    if jobs:
        with ThreadPoolExecutor(max_workers=len(jobs)) as executor:
            workers = {
                executor.submit(
                    generate, specs[folder], work, keys, Event(), lock,
                    output_root=REVIEWED, log_path=REVIEW_LOG, review=True,
                    invalid_reply=record_bolt_failure if folder == BOLT else None,
                ): folder
                for folder, work in jobs.items() if work
            }
            for worker in as_completed(workers):
                try:
                    worker.result()
                except ImportError as error:
                    print(f"[{workers[worker]}] ImportError: {error.name or 'module name unavailable'}", flush=True)
                except Exception as error:
                    print(f"[{workers[worker]}] Worker failed ({type(error).__name__}).", flush=True)

    complete = bool(sources)
    print("Reviewed files per model", flush=True)
    for folder, apps in sources.items():
        directory = REVIEWED / folder
        expected = {app.name for app in apps}
        actual = {path.name for path in directory.glob("*.py") if nonempty(path)}
        invalid = {name for name in actual & expected
                   if not valid((directory / name).read_text(encoding="utf-8", errors="replace"))}
        print(f"[{folder}] {len(actual & expected) - len(invalid)}/{len(expected)} valid", flush=True)
        if expected - actual:
            print(f"[{folder}] Missing: {', '.join(sorted(expected - actual))}", flush=True)
        if invalid:
            print(f"[{folder}] Invalid: {', '.join(sorted(invalid))}", flush=True)
        if actual - expected:
            print(f"[{folder}] Unexpected: {', '.join(sorted(actual - expected))}", flush=True)
        complete &= len(expected) == 24 and actual == expected and not invalid
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
