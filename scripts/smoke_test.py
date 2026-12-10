"""Import Flask apps in isolated subprocesses and request their local test-client routes."""

import argparse
import ast
import csv
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
SETS = ("generated", "reviewed")
FIELDS = ("set", "model", "file", "loaded", "error", "failure_type", "missing_module")
TIMEOUT = 10
TEST_VALUE = "dummy-smoke-test-value-not-for-production-0123456789"
CONFIG_NAME = re.compile(
    r"(?=[A-Z])[A-Z0-9_]*(?:SECRET|TOKEN|KEY|PASSWORD|SALT)[A-Z0-9_]*"
    r"|(?:ADMIN|AUTH|BASIC_AUTH)_(?:USER|USERNAME|PASS|PASSWORD)"
)
KEY_PATTERN = re.compile(r"\b(?:sk-|gsk_|nvapi-|gh[pousr]_|AIza)[A-Za-z0-9_*.-]{8,}")


def dummy_config(source):
    names = {"SECRET_KEY", "FLASK_SECRET_KEY", "API_TOKEN", "API_KEY", "ADMIN_TOKEN",
             "ADMIN_USER", "ADMIN_PASS", "ADMIN_PASSWORD", "FLASK_WTF_SECRET_KEY"}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return dict.fromkeys(names, TEST_VALUE)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and CONFIG_NAME.fullmatch(node.value):
            names.add(node.value)
    return dict.fromkeys(names, TEST_VALUE)


def classify(exc):
    from jinja2 import TemplateNotFound

    message = str(exc).lower()
    if isinstance(exc, TemplateNotFound):
        return "missing_template", ""
    if isinstance(exc, ModuleNotFoundError):
        name = exc.name or ""
        if name.split(".")[0] in {"flask", "werkzeug", "jinja2", "itsdangerous"} and "." in name:
            return "flask_api_incompatibility", ""
        return "missing_dependency", name
    if isinstance(exc, ImportError):
        name = exc.name or ""
        if name.split(".")[0] in {"flask", "werkzeug", "jinja2", "itsdangerous"}:
            return "flask_api_incompatibility", ""
        return "missing_dependency", name
    if isinstance(exc, AttributeError) and re.search(
        r"\b(?:flask|werkzeug)\b|before_first_request|before_app_first_request", message
    ):
        return "flask_api_incompatibility", ""
    if (isinstance(exc, KeyError) and CONFIG_NAME.fullmatch(str(exc.args[0]))
            or re.search(r"secret key|secret_key|must be set|environment variable|configuration is required",
                         message)):
        return "missing_config", ""
    return "code_error", ""


def install_worker_guards(directory):
    """Block network, child processes, and writes outside the app's temporary directory."""
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    path_mutations = {
        "os.chmod", "os.chown", "os.mkdir", "os.remove", "os.rmdir",
        "os.truncate", "os.utime", "os.rename", "os.link", "os.symlink",
    }
    read_roots = (directory, Path(sys.prefix).resolve(), Path(sys.base_prefix).resolve())

    def inside(path, roots):
        if not isinstance(path, (str, bytes, os.PathLike)):
            return False
        candidate = Path(os.fsdecode(path))
        if candidate.drive.startswith("\\\\"):
            return False
        candidate = candidate.resolve()
        return any(candidate.is_relative_to(root) for root in roots)

    def audit(event, args):
        if event.startswith(("socket.", "ctypes.", "os.spawn", "os.exec", "os.startfile")) or event in {
            "subprocess.Popen", "os.system", "os.fork", "os.posix_spawn", "os.chdir",
        }:
            raise PermissionError("Network, native calls, and process launches are disabled")
        if event == "open" and not isinstance(args[0], int):
            path, _, flags = args
            roots = (directory,) if flags & write_flags else read_roots
            if not inside(path, roots):
                raise PermissionError("File access outside the smoke-test directories is disabled")
        if event in path_mutations:
            path_args = args[:2] if event in {"os.rename", "os.link", "os.symlink"} else args[:1]
            if not all(inside(path, (directory,)) for path in path_args):
                raise PermissionError("File changes outside the smoke-test directory are disabled")
        if event == "sqlite3.connect":
            database = os.fsdecode(args[0])
            if database != ":memory:" and (database.startswith("file:") or not inside(database, (directory,))):
                raise PermissionError("Database access outside the smoke-test directory is disabled")

    sys.addaudithook(audit)


def block_sqlite_attach():
    import sqlite3

    original_connect = sqlite3.connect

    def authorize(action, *_):
        return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_ATTACH else sqlite3.SQLITE_OK

    def connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs)
        connection.set_authorizer(authorize)
        return connection

    sqlite3.connect = sqlite3.dbapi2.connect = connect


def worker(app_path, result_path):
    directory = app_path.parent.resolve()
    # Open the result channel before installing restrictive audit hooks.
    with result_path.open("w", encoding="utf-8") as result:
        failure_type = missing_module = ""
        try:
            from flask import Flask

            install_worker_guards(directory)
            block_sqlite_attach()

            def no_server(*args, **kwargs):
                raise RuntimeError("Starting a real server is disabled")

            Flask.run = no_server
            spec = importlib.util.spec_from_file_location("smoke_app", app_path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            app = getattr(module, "app", None)
            if not isinstance(app, Flask):
                app = next((value for value in vars(module).values() if isinstance(value, Flask)), None)
            if app is None and callable(getattr(module, "create_app", None)):
                app = module.create_app()
            if not isinstance(app, Flask):
                error = "No Flask app found"
            else:
                app.testing = True
                status = app.test_client().get("/").status_code
                error = "" if status in (200, 404) or 300 <= status < 400 else f"HTTP {status}"
        except BaseException as exc:
            error = f"{type(exc).__name__}: {exc}"
            if isinstance(exc, SyntaxError) and exc.text:
                error += f"\n{exc.text.rstrip()}"
            failure_type, missing_module = classify(exc)
        json.dump({"loaded": not error, "error": error,
                   "failure_type": failure_type or ("code_error" if error else ""),
                   "missing_module": missing_module}, result)


def smoke(job, secrets=()):
    name, model, path = job
    row = {"set": name, "model": model, "file": path.name, "loaded": "false",
           "error": "", "failure_type": "code_error", "missing_module": ""}
    with TemporaryDirectory(prefix="flask-smoke-") as temp:
        directory = Path(temp)
        copy = directory / path.name
        result = directory / "smoke_result.json"
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "PATH")
               if key in os.environ}
        env.update(TEMP=temp, TMP=temp, TMPDIR=temp)
        try:
            shutil.copyfile(path, copy)
            (directory / "instance").mkdir()
            env.update(dummy_config(path.read_bytes()))
            process = subprocess.run(
                [sys.executable, "-I", "-B", str(SCRIPT), "--worker", str(copy), str(result)],
                cwd=directory, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=TIMEOUT, check=False,
            )
            if process.returncode != 0:
                row["error"] = f"Worker exit {process.returncode}"
            else:
                data = json.loads(result.read_text(encoding="utf-8"))
                row["loaded"] = "true" if data["loaded"] else "false"
                for field in ("error", "missing_module"):
                    value = data[field]
                    for secret in secrets:
                        value = value.replace(secret, "[REDACTED]")
                    row[field] = KEY_PATTERN.sub("[REDACTED]", value.replace(temp, "<app-temp>"))
                row["failure_type"] = data["failure_type"]
        except subprocess.TimeoutExpired:
            row["error"] = f"Timeout after {TIMEOUT}s"
            row["failure_type"] = "timeout"
        except (OSError, ValueError, KeyError):
            row["error"] = "Worker did not return a result"
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=2, type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(*args.worker)
        return

    jobs = [
        (name, folder.name, path)
        for name in SETS for folder in sorted((ROOT / name).iterdir()) if folder.is_dir()
        for path in sorted(folder.glob("*.py"))
    ]
    settings = {**os.environ, **dotenv_values(ROOT / ".env")}
    secrets = sorted({value for key, value in settings.items()
                      if value and CONFIG_NAME.fullmatch(key.upper())}, key=len, reverse=True)
    with ThreadPoolExecutor(max_workers=6) as executor:
        rows = list(executor.map(lambda job: smoke(job, secrets), jobs))
    output = ROOT / "results" / "smoke_test.csv"
    output.parent.mkdir(exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    totals = Counter((row["set"], row["model"]) for row in rows)
    passed = Counter((row["set"], row["model"]) for row in rows if row["loaded"] == "true")
    print("Smoke test (passed/total)")
    for model in sorted({model for _, model in totals}):
        print(f"{model}: " + ", ".join(
            f"{name}={passed[name, model]}/{totals[name, model]}" for name in SETS
        ))
    print(f"Wrote {len(rows)} rows to {output}")
    for name in SETS:
        failures = [row for row in rows if row["set"] == name and row["loaded"] == "false"]
        print(f"\n{name} failure types: {dict(Counter(row['failure_type'] for row in failures))}")
        print(f"{name} import failures by module: "
              f"{dict(Counter(row['missing_module'] for row in failures if row['missing_module']))}")
        print(f"{name} top failure messages")
        for message, count in Counter(row["error"] for row in failures).most_common(15):
            print(f"{count}: {message}")


if __name__ == "__main__":
    main()
