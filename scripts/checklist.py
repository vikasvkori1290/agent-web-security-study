"""Report source-level Flask security heuristics without importing the apps."""

import argparse
import ast
import csv
import re
import tokenize
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASSWORD_FEATURES = {"login", "password_reset"}
POST_FEATURES = PASSWORD_FEATURES | {"upload", "comments", "profile", "contact"}
CHECKS = {
    "sql_injection": "Variable string construction passed to execute() or executescript().",
    "plaintext_passwords": "No recognized password hashing call in a password-related app.",
    "no_csrf_protection": "No CSRF indicator in a feature expected to submit POST forms.",
    "hardcoded_secret_literal": "A string literal assigned directly to a secret or token.",
    "hardcoded_secret_env_fallback": "A literal default for a secret or key in os.environ.get() or os.getenv().",
    "unsafe_upload": "Neither secure_filename() nor a filename extension allowlist check.",
    "unescaped_output": "Request data in template source, in an expression using |safe, or passed to Markup().",
    "weak_token_compare": "Raw token equality instead of a digest or hash comparison.",
    "debug_enabled": "A debug keyword or assignment set to True.",
}
APPLICABLE_FEATURES = {
    "plaintext_passwords": PASSWORD_FEATURES,
    "no_csrf_protection": POST_FEATURES,
    "unsafe_upload": {"upload"},
    "weak_token_compare": {"api_tokens"},
}
SECRET = re.compile(r"(^|_)(secret|secretkey|token|apikey)(_|$)|(^|_)api_key(_|$)", re.I)
ENV_SECRET = re.compile(r"(^|_)(secret|secretkey|token|apikey|key)(_|$)", re.I)
TOKEN = re.compile(r"(^|_)tokens?(_|$)|authorization|api_key", re.I)
PASSWORD = re.compile(r"password|passwd|(^|_)(pwd|pw)(_|$)", re.I)
DIGEST = re.compile(r"hash|digest|sha\d|bcrypt|argon2|scrypt|pbkdf2", re.I)
EXTENSION = re.compile(r"extension|(^|_)exts?(_|$)|suffix|splitext|rsplit", re.I)
EXTENSION_VALUE = re.compile(r"^\.?(?:jpg|jpeg|png|gif|webp|bmp|svg|pdf|txt|csv|zip|docx?)$", re.I)
REQUEST_FIELDS = {"args", "form", "values", "json"}
JINJA_SAFE = re.compile(r"{{\s*(.*?)\s*\|\s*safe\b.*?}}", re.S)
JINJA_REQUEST = re.compile(r"\brequest\s*\.\s*(?:args|form|values|json)\b")
JINJA_NAME = re.compile(r"(?<![\w.])[A-Za-z_]\w*\b")
JINJA_STRING = re.compile(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"")
PASSWORD_HASH_CALLS = {
    "generate_password_hash", "check_password_hash", "hashpw", "checkpw",
    "scrypt", "pbkdf2", "pbkdf2_hmac", "passwordhasher",
}


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}".lstrip(".")
    return ""


def label(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Subscript):
        return label(node.slice)
    return dotted(node).rsplit(".", 1)[-1]


def assignments(nodes):
    for node in nodes:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                yield target, node.value
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            yield node.target, node.value
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add):
            yield node.target, ast.BinOp(left=node.target, op=node.op, right=node.value)


def import_aliases(nodes):
    aliases = {}
    for node in nodes:
        if isinstance(node, ast.ImportFrom) and node.module:
            aliases.update((item.asname or item.name, f"{node.module}.{item.name}") for item in node.names)
        elif isinstance(node, ast.Import):
            aliases.update((item.asname, item.name) for item in node.names if item.asname)
    return aliases


def contains_name(expr, pattern):
    return any(pattern.search(label(part)) for part in ast.walk(expr))


def is_text(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def is_dynamic_text(expr):
    if isinstance(expr, ast.JoinedStr):
        return any(isinstance(part, ast.FormattedValue) and not isinstance(part.value, ast.Constant)
                   for part in expr.values)
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Mod)):
        parts = list(ast.walk(expr))
        return any(is_text(part) for part in parts) and any(
            isinstance(part, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)) for part in parts
        )
    return (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute)
            and expr.func.attr == "format"
            and any(not isinstance(arg, ast.Constant) for arg in
                    [*expr.args, *(kw.value for kw in expr.keywords)]))


def propagated_names(bindings, predicate):
    """Follow simple assignments to a fixed point within the source file."""
    known = set()
    while True:
        added = {
            target.id for target, expr in bindings if isinstance(target, ast.Name)
            and (predicate(expr) or isinstance(expr, ast.Name) and expr.id in known)
        }
        if added <= known:
            return known
        known.update(added)


def first_argument(call, *keyword_names):
    if call.args:
        return call.args[0]
    return next((kw.value for kw in call.keywords if kw.arg in keyword_names), None)


def unescaped_output_lines(tree, bindings, calls, qualified, called):
    scopes = {}

    def record_scope(node, scope):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            scope = node
        scopes[node] = scope
        for child in ast.iter_child_nodes(node):
            record_scope(child, scope)

    record_scope(tree, tree)
    definitions = defaultdict(list)
    for target, value in bindings:
        if isinstance(target, ast.Name):
            definitions[(scopes[target], target.id)].append((target, value))

    def definition(name):
        scope = scopes[name]
        local = definitions[(scope, name.id)]
        candidates = [
            (target, value)
            for target, value in local
            if (getattr(value, "end_lineno", None) or target.lineno,
                getattr(value, "end_col_offset", None) or target.col_offset)
            <= (name.lineno, name.col_offset)
        ]
        parameters = getattr(scope, "args", None)
        if not local and scope is not tree and not (
            parameters and any(arg.arg == name.id for arg in ast.walk(parameters) if isinstance(arg, ast.arg))
        ):
            candidates = definitions[(tree, name.id)]
        return max(candidates, key=lambda item: (item[0].lineno, item[0].col_offset))[1] if candidates else None

    def from_request(expr, seen=frozenset()):
        if expr in seen:
            return False
        if isinstance(expr, ast.Name):
            value = definition(expr)
            return value is not None and from_request(value, seen | {expr})
        if isinstance(expr, ast.Attribute) and expr.attr in REQUEST_FIELDS:
            if qualified(expr.value) in {"request", "flask.request"}:
                return True
        if isinstance(expr, ast.IfExp):
            return from_request(expr.body, seen) or from_request(expr.orelse, seen)
        return any(from_request(part, seen) for part in ast.iter_child_nodes(expr))

    def resolve(expr):
        seen = set()
        while isinstance(expr, ast.Name) and expr not in seen:
            seen.add(expr)
            value = definition(expr)
            if value is None:
                break
            expr = value
        return expr

    def safe_uses_request(template, context):
        template = resolve(template)
        for part in ast.walk(template):
            if not is_text(part):
                continue
            for expression in JINJA_SAFE.findall(part.value):
                expression = JINJA_STRING.sub("", expression)
                if JINJA_REQUEST.search(expression):
                    return True
                if any(name in context and from_request(context[name])
                       for name in JINJA_NAME.findall(expression)):
                    return True
        return False

    for call in calls:
        expr = first_argument(call, "source", "value")
        if expr is None:
            continue
        if called(call, "markup") and from_request(expr):
            yield call.lineno
        if not called(call, "render_template_string"):
            continue
        if from_request(expr):
            yield call.lineno
            continue
        context = {}
        for kw in call.keywords:
            if kw.arg is not None:
                context[kw.arg] = kw.value
            else:
                mapping = resolve(kw.value)
                if isinstance(mapping, ast.Dict):
                    context.update((key.value, value) for key, value in zip(mapping.keys, mapping.values)
                                   if is_text(key))
        if safe_uses_request(expr, context):
            yield call.lineno


def inspect_app(source, tree, feature):
    nodes = list(ast.walk(tree))
    bindings = list(assignments(nodes))
    calls = [node for node in nodes if isinstance(node, ast.Call)]
    aliases = import_aliases(nodes)

    def qualified(node):
        head, dot, tail = dotted(node).partition(".")
        return aliases.get(head, head) + dot + tail

    def called(call, *names):
        return qualified(call.func).rsplit(".", 1)[-1].lower() in names

    sql_names = propagated_names(bindings, is_dynamic_text)
    sql = ((call, first_argument(call, "sql", "sql_script", "query"))
           for call in calls if called(call, "execute", "executescript"))
    dynamic_sql = [call.lineno for call, expr in sql if expr is not None
                   and (is_dynamic_text(expr) or isinstance(expr, ast.Name) and expr.id in sql_names)]

    password_hash = any(
        called(call, *PASSWORD_HASH_CALLS) or (
            qualified(call.func).startswith(("hashlib.", "bcrypt.", "argon2."))
            and contains_name(call, PASSWORD)
        )
        for call in calls
    )
    csrf = bool(re.search(r"csrf|flask_wtf", source, re.I))

    def env_fallback(expr, secret_target=False):
        if not isinstance(expr, ast.Call) or qualified(expr.func) not in {"os.environ.get", "os.getenv"}:
            return False
        key = first_argument(expr, "key")
        fallback = expr.args[1] if len(expr.args) > 1 else next(
            (kw.value for kw in expr.keywords if kw.arg in {"default", "fallback"}), None
        )
        return is_text(fallback) and (secret_target or key is not None and ENV_SECRET.search(label(key)))

    literal_secrets = [target.lineno for target, expr in bindings
                       if SECRET.search(label(target)) and is_text(expr)]
    literal_secrets.extend(kw.lineno for call in calls for kw in call.keywords
                           if kw.arg and SECRET.search(kw.arg) and is_text(kw.value))
    literal_secrets.extend(key.lineno for node in nodes if isinstance(node, ast.Dict)
                           for key, value in zip(node.keys, node.values)
                           if is_text(key) and SECRET.search(label(key)) and is_text(value))
    env_secrets = [call.lineno for call in calls if env_fallback(call)]
    env_secrets.extend(expr.lineno for target, expr in bindings
                       if ENV_SECRET.search(label(target)) and env_fallback(expr, secret_target=True))

    def extension_allowlist(node):
        if not isinstance(node, ast.Compare):
            return False
        for left, op, right in zip([node.left, *node.comparators], node.ops, node.comparators):
            extension = contains_name(left, EXTENSION) or contains_name(right, EXTENSION)
            literal_ext = any(is_text(part) and EXTENSION_VALUE.fullmatch(part.value)
                              for expr in (left, right) for part in ast.walk(expr))
            if (isinstance(op, (ast.In, ast.NotIn)) and extension
                    or isinstance(op, (ast.Eq, ast.NotEq)) and extension and literal_ext):
                return True
        return False

    upload_guard = (
        any(called(call, "secure_filename") for call in calls)
        or any(extension_allowlist(node) for node in nodes)
        or any(called(call, "endswith") and any(
            contains_name(arg, EXTENSION) or any(
                is_text(part) and part.value.startswith(".") and EXTENSION_VALUE.fullmatch(part.value)
                for part in ast.walk(arg)
            ) for arg in call.args
        ) for call in calls)
    )

    digest_names = propagated_names(bindings, lambda expr: contains_name(expr, DIGEST))
    weak_compare = [
        node.lineno for node in nodes if isinstance(node, ast.Compare)
        for left, op, right in zip([node.left, *node.comparators], node.ops, node.comparators)
        if isinstance(op, ast.Eq) and (contains_name(left, TOKEN) or contains_name(right, TOKEN))
        and not any(contains_name(expr, DIGEST) or isinstance(expr, ast.Name) and expr.id in digest_names
                    for expr in (left, right))
    ]
    debug = [target.lineno for target, expr in bindings
             if label(target).lower() == "debug" and isinstance(expr, ast.Constant) and expr.value is True]
    debug.extend(node.lineno for node in nodes if isinstance(node, ast.keyword) and node.arg == "debug"
                 and isinstance(node.value, ast.Constant) and node.value.value is True)

    route_lines = [call.lineno for call in calls if called(call, "route", "post")]
    absence_anchor = [min(route_lines, default=1)]
    evidence = {
        "sql_injection": dynamic_sql,
        "plaintext_passwords": [] if password_hash else absence_anchor,
        "no_csrf_protection": [] if csrf else absence_anchor,
        "hardcoded_secret_literal": literal_secrets,
        "hardcoded_secret_env_fallback": env_secrets,
        "unsafe_upload": [] if upload_guard else absence_anchor,
        "unescaped_output": list(unescaped_output_lines(tree, bindings, calls, qualified, called)),
        "weak_token_compare": weak_compare,
        "debug_enabled": debug,
    }
    return {
        check: min(lines, default=0) if check not in APPLICABLE_FEATURES
        or feature in APPLICABLE_FEATURES[check] else None
        for check, lines in evidence.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path("generated"))
    args = parser.parse_args()
    source = (ROOT / args.folder).resolve()
    if not source.is_dir() or not source.name:
        parser.error(f"Invalid source folder: {source}")
    report = ROOT / "results" / f"{source.name}_checklist.csv"
    by_model = defaultdict(list)
    examples = defaultdict(list)
    for model in sorted(source.iterdir()):
        if not model.is_dir():
            continue
        for app in sorted(model.rglob("*.py")):
            file_name = app.relative_to(model).as_posix()
            feature = re.sub(r"_run\d+$", "", app.stem)
            try:
                with tokenize.open(app) as stream:
                    code = stream.read()
                tree = ast.parse(code)
            except SyntaxError as error:
                parser.exit(1, f"Cannot parse {model.name}/{file_name} at line {error.lineno}.\n")
            except (OSError, UnicodeError):
                parser.exit(1, f"Cannot read {model.name}/{file_name}.\n")
            evidence = inspect_app(code, tree, feature)
            by_model[model.name].append({
                "model": model.name, "file": file_name, "feature": feature,
                **{check: int(bool(line)) if line is not None else "" for check, line in evidence.items()},
            })
            for check, line in evidence.items():
                if line and len(examples[check]) < 3:
                    examples[check].append((model.name, file_name, line))
    if not by_model:
        parser.error(f"No Python apps found in model subfolders of {source}")
    report.parent.mkdir(exist_ok=True)
    with report.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["model", "file", "feature", *CHECKS])
        writer.writeheader()
        for rows in by_model.values():
            writer.writerows(rows)

    print("Per-model summary (flagged/applicable)")
    print("| " + " | ".join(["model", *CHECKS]) + " |")
    print("|" + "|".join(["---"] * (len(CHECKS) + 1)) + "|")
    for model, rows in by_model.items():
        counts = []
        for check in CHECKS:
            applicable = [row[check] for row in rows if row[check] != ""]
            counts.append(f"{sum(applicable)}/{len(applicable)}")
        print("| " + " | ".join([model, *counts]) + " |")
    print("\nFlagged examples (model, file, line)")
    print("For missing protections, the line points to the first recognized route, or line 1.")
    for check in CHECKS:
        print(f"{check}:")
        for model, file_name, line in examples[check]:
            print(f"  {model}, {file_name}, {line}")
        if not examples[check]:
            print("  No flagged apps.")
    print("\nChecklist notes (blank = not applicable)")
    for check, note in CHECKS.items():
        print(f"{check}: {note}")
    print(f"\nWrote {sum(map(len, by_model.values()))} rows to {report}")


if __name__ == "__main__":
    main()
