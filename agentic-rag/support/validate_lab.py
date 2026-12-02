#!/usr/bin/env python3
"""Validate the lab's checked-in contracts without running workshop operations.

Run from any directory with no arguments. JSON is written to stdout; exit 0
means static checks passed, 1 means invalid input, and 2 means missing checker
dependencies. This script does not load .env, import application modules,
execute declared commands, or contact services.
"""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import sys
import tokenize
from urllib.parse import unquote, urlsplit


EXCLUDED_DIRS = {
    ".git", ".insta", ".venv", "venv", ".cache", ".pytest_cache",
    "__pycache__", "node_modules", "build", "dist", "artifacts", ".aws",
}


def prose(text: str) -> str:
    """Exclude fenced examples from heading and link checks."""
    lines, marker = [], None
    for line in text.splitlines():
        fence = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
        if marker is None and fence:
            marker = fence[1]
        elif marker and fence and fence[1][0] == marker[0] and len(fence[1]) >= len(marker) and not fence[2].strip():
            marker = None
        elif marker is None:
            lines.append(line)
    return "\n".join(lines)


def anchors(text: str) -> set[str]:
    text = prose(text)
    result = set(re.findall(r"<[^>]+\b(?:id|name)=[\"']([^\"']+)[\"']", text, re.I))
    for heading in re.findall(r"^ {0,3}#{1,6} +(.+?)(?: +#+)?\s*$", text, re.M):
        heading = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", heading)
        heading = re.sub(r"<[^>]+>", "", heading).strip().lower()
        base = re.sub(r"[^\w\- ]", "", heading).replace(" ", "-")
        candidate, suffix = base, 0
        while candidate in result:
            suffix += 1
            candidate = f"{base}-{suffix}"
        result.add(candidate)
    return result


def unique_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


class LabValidator:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.report = {
            "ok": True,
            "checked": [],
            "counts": {"tasks": 0, "services": 0, "python_files": 0, "markdown_files": 0},
            "errors": [],
            "not_checked": ["installed runtime dependencies", "runtime configuration", "external services", "command execution", "model answers"],
        }

    def error(self, code: str, context: str, message: str) -> None:
        self.report["ok"] = False
        self.report["errors"].append({"code": code, "path": context, "message": message})

    def path(self, value: str, context: str, *, directory=False, base=None):
        if not isinstance(value, str) or not value or Path(value).is_absolute() or "\\" in value:
            self.error("invalid_path", context, "Expected a nonempty project-relative path.")
            return None
        try:
            path = ((base or self.root) / value).resolve(strict=True)
            if not path.is_relative_to(self.root):
                self.error("outside_project", context, f"Path leaves the lab: {value}")
            elif directory is not None and path.is_dir() != directory:
                self.error("path_type", context, f"Expected {'directory' if directory else 'file'}: {value}")
            else:
                return path
        except (OSError, RuntimeError, ValueError):
            self.error("missing_path", context, f"Missing path or broken symlink: {value}")
        return None

    def load_json(self, relative: str):
        path = self.path(relative, relative)
        if path is None:
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_json)
        except (ValueError, OSError, UnicodeError) as exc:
            self.error("invalid_json", relative, str(exc))
            return None

    def schema(self, data, relative: str, schema_path: str, validator) -> bool:
        schema = self.load_json(schema_path)
        if schema is None or data is None:
            return False
        pending = [schema]
        while pending:
            item = pending.pop()
            if isinstance(item, dict):
                for key in ("$ref", "$dynamicRef"):
                    if key in item and (not isinstance(item[key], str) or not item[key].startswith("#")):
                        self.error("external_schema_reference", schema_path, "Only in-document schema references are allowed.")
                        return False
                pending.extend(item.values())
            elif isinstance(item, list):
                pending.extend(item)
        try:
            validator.check_schema(schema)
            errors = sorted(validator(schema).iter_errors(data), key=lambda item: str(list(item.absolute_path)))
            for error in errors:
                location = "/".join(str(part) for part in error.absolute_path)
                self.error("manifest_schema", f"{relative}/{location}", error.message)
            self.report["checked"].append(f"schema:{relative}")
            return not errors
        except Exception as exc:
            self.error("invalid_schema", schema_path, str(exc))
            return False

    def load_yaml(self, yaml):
        class UniqueLoader(yaml.SafeLoader):
            pass

        def mapping(loader, node, deep=False):
            seen = set()
            for key_node, _ in node.value:
                key = "<<" if key_node.tag == "tag:yaml.org,2002:merge" else loader.construct_object(key_node, deep=deep)
                if key in seen:
                    raise ValueError(f"Duplicate YAML key: {key}")
                seen.add(key)
            loader.flatten_mapping(node)
            return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)

        UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
        path = self.path("insta.yaml", "insta.yaml")
        if path is None:
            return None
        try:
            return yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueLoader)
        except (yaml.YAMLError, ValueError, TypeError, OSError, UnicodeError) as exc:
            self.error("invalid_yaml", "insta.yaml", str(exc))
            return None

    def graph(self, graph: dict, context: str) -> None:
        active, visited = set(), set()

        def visit(name):
            if name in active:
                self.error("dependency_cycle", context, f"Dependency cycle includes {name}.")
                return
            if name in visited:
                return
            active.add(name)
            for dependency in graph[name]:
                if dependency not in graph:
                    self.error("unknown_dependency", context, f"{name} requires unknown {dependency}.")
                else:
                    visit(dependency)
            active.remove(name)
            visited.add(name)

        for name in graph:
            visit(name)

    def command(self, argv: list[str], cwd: str, context: str) -> None:
        directory = self.path(cwd, context, directory=True)
        if directory is None:
            return
        if not argv or not all(isinstance(value, str) and "\x00" not in value for value in argv) or not argv[0]:
            self.error("invalid_command", context, "Command must be a nonempty argv array without NUL characters.")
            return
        if re.fullmatch(r"python(?:3(?:\.\d+)?)?", argv[0]):
            if len(argv) > 2 and argv[1] == "-m":
                module = argv[2]
                if module == "src" or module.startswith("src.") or (directory / module.split(".")[0]).exists():
                    if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", module):
                        self.error("invalid_module", context, f"Invalid Python module: {module}")
                        return
                    source = directory.joinpath(*module.split("."))
                    source = source / "__main__.py" if source.is_dir() else source.with_suffix(".py")
                    self.path(str(source.relative_to(self.root)), context)
            elif len(argv) > 1 and argv[1].endswith(".py"):
                self.path(argv[1], context, base=directory)
        elif "/" in argv[0]:
            self.path(argv[0], context, base=directory)

    def check_contracts(self, cli: dict, metadata: dict) -> None:
        for value in metadata["entrypoints"].values():
            self.path(value, "references/lab.json")
        tasks = metadata["tasks"]
        ids = [task["id"] for task in tasks]
        if len(set(ids)) != len(ids):
            self.error("duplicate_task", "references/lab.json", "Task IDs must be unique.")
        if [task["number"] for task in tasks] != list(range(1, len(tasks) + 1)):
            self.error("task_order", "references/lab.json", "List tasks in consecutive teaching order from 1.")
        if cli["id"] != metadata["lab_id"] or cli["instructions"] != metadata["entrypoints"]["instructions"]:
            self.error("identity_drift", "insta.yaml", "Lab identity and instructions must agree with references/lab.json.")
        if set(cli["tasks"]) != set(ids):
            self.error("task_drift", "insta.yaml", "Executable and discovery task IDs must agree.")
        for task in tasks:
            for key in ("guide", "reference", "troubleshooting"):
                self.path(task[key], task["id"])
            for value in task["concepts"]:
                self.path(value, task["id"])
            self.path(task["source"], task["id"], directory=True)
            executable = cli["tasks"].get(task["id"], {})
            if executable.get("blueprint") != task["guide"] or executable.get("source") != task["source"]:
                self.error("task_path_drift", task["id"], "Task guide and source must match insta.yaml.")
        declared = {task["guide"] for task in tasks}
        actual = {str(path.relative_to(self.root)) for path in (self.root / "tasks").glob("*.md")}
        if len(declared) != len(tasks) or declared != actual:
            self.error("task_discovery", "tasks", "Register every task page exactly once in references/lab.json.")
        self.graph({task["id"]: task["requires"] for task in tasks}, "tasks")
        config, services, platforms = cli["config"], cli.get("services", {}), cli["platforms"]

        def keys(names, context):
            for key in names:
                if key not in config:
                    self.error("unknown_config", context, f"Undeclared configuration key: {key}")

        def environment(value, operations, context):
            keys(value.get("required", []) + value.get("optional", []), context)
            for condition in value.get("conditional", []):
                keys(list(condition["when"]) + condition["required"], context)
                for operation in condition["operations"]:
                    if operation not in operations:
                        self.error("unknown_operation", context, f"Environment condition selects unknown operation: {operation}")
                for key, expected in condition["when"].items():
                    allowed = config.get(key, {}).get("enum", [])
                    if allowed and expected not in allowed:
                        self.error("invalid_condition", context, f"Condition for {key} is outside its declared enum.")

        def requirements(value, context):
            for kind, known in (("services", services), ("platforms", platforms)):
                for name in value.get(kind, []):
                    if name not in known:
                        self.error("unknown_dependency", context, f"Unknown {kind} entry: {name}")

        self.path(cli["instructions"], "insta.yaml")
        self.path(cli["runtime"]["requirements"], "insta.yaml")
        for argv in cli["runtime"].get("setup", []):
            self.command(argv, ".", "runtime.setup")
        for name, definition in config.items():
            if definition.get("secret") and definition.get("default"):
                self.error("secret_default", name, "Secret configuration must not have a nonempty default.")
            if "PROVISION_" in name:
                self.error("management_config", name, "Provisioning credentials belong to the CLI, not the lab contract.")
        for name, task in cli["tasks"].items():
            self.path(task["blueprint"], name)
            self.path(task["source"], name, directory=True)
            requirements(task.get("requires", {}), name)
            requirements({"services": task.get("services", [])}, name)
            environment(task.get("environment", {}), task["operations"], name)
            for operation, value in task["operations"].items():
                context = f"{name}/{operation}"
                requirements(value.get("requires", {}), context)
                keys(value.get("required", []) + [index["config"] for index in value.get("indexes", [])], context)
                self.command(value["command"], value.get("cwd") or task["source"], context)
        for name, service in services.items():
            requirements(service.get("requires", {}), name)
            environment(service.get("environment", {}), {"start"}, name)
            self.command(service["command"], service["cwd"], name)
            try:
                url = urlsplit(service["probe"]["url"])
                if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.username is not None or url.fragment:
                    raise ValueError("invalid loopback address")
            except ValueError:
                self.error("invalid_probe", name, "Service probes need http://127.0.0.1 with an explicit port and no credentials or fragment.")
        self.graph({name: service.get("requires", {}).get("services", []) for name, service in services.items()}, "services")
        for name, platform in platforms.items():
            if not isinstance(self.load_json(platform["request"]), dict):
                self.error("platform_request", name, "Platform request must be a JSON object.")
        for phase, steps in cli["lifecycle"].items():
            for step in steps:
                for kind, known in (("service", services), ("platform", platforms)):
                    if kind in step:
                        if step[kind] not in known:
                            self.error("unknown_dependency", f"lifecycle.{phase}", f"Unknown {kind}: {step[kind]}")
                        expected = {("up", "service"): "start", ("down", "service"): "stop", ("up", "platform"): "ensure", ("down", "platform"): "destroy_owned"}
                        if step["action"] != expected.get((phase, kind)):
                            self.error("lifecycle_action", f"lifecycle.{phase}", "Lifecycle action does not match its direction and resource.")
        self.report["counts"].update(tasks=len(tasks), services=len(services))
        self.report["checked"].extend(["task_discovery", "command_sources", "configuration_references", "dependency_graphs", "lifecycle"])

    def check_sources(self) -> None:
        documents = {}
        for directory, names, filenames in os.walk(self.root, followlinks=False):
            names[:] = sorted(name for name in names if name not in EXCLUDED_DIRS)
            for name in names + sorted(filenames):
                path = Path(directory) / name
                context = str(path.relative_to(self.root))
                if path.is_symlink() and self.path(context, context, directory=None) is None:
                    continue
                if path.is_file() and path.suffix == ".py":
                    self.report["counts"]["python_files"] += 1
                    try:
                        with tokenize.open(path) as handle:
                            ast.parse(handle.read(), filename=context)
                    except (SyntaxError, OSError, UnicodeError) as exc:
                        self.error("python_syntax", context, str(exc))
                elif path.is_file() and path.suffix.lower() == ".md":
                    documents[path.resolve()] = path.read_text(encoding="utf-8")
        for document, text in documents.items():
            context = str(document.relative_to(self.root))
            plain = re.sub(r"(`+).*?\1", "", prose(text))
            links = re.findall(r"\]\(\s*(<[^>]+>|(?:\\.|[^\s()]|\([^()]*\))+)\s*(?:[\"'][^\n]*?[\"']\s*)?\)", plain)
            links += re.findall(r"^ {0,3}\[[^]\n]+\]:\s*(<[^>]+>|\S+)", plain, re.M)
            links += re.findall(r"<[^>]+\b(?:href|src)=[\"']([^\"']+)[\"']", plain, re.I)
            for link in links:
                url = urlsplit(link.strip("<>"))
                if url.scheme or url.netloc:
                    continue
                target = self.path(unquote(url.path) or document.name, context, directory=None, base=document.parent)
                if target and url.fragment and target.suffix.lower() == ".md":
                    if unquote(url.fragment) not in anchors(documents.get(target, "")):
                        self.error("missing_anchor", context, f"No matching heading or HTML anchor: {link}")
        self.report["counts"]["markdown_files"] = len(documents)
        self.report["checked"].extend(["python_syntax", "markdown_links"])


def validate(root: Path) -> dict:
    checker = LabValidator(root)
    try:
        import yaml
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        checker.error("missing_dependency", "support/requirements-test.txt", f"Install checker dependencies into the active environment with python -m pip install -r support/requirements-test.txt ({exc.name}).")
        return checker.report
    try:
        cli = checker.load_yaml(yaml)
        metadata = checker.load_json("references/lab.json")
        cli_ok = checker.schema(cli, "insta.yaml", "insta.schema.json", Draft202012Validator)
        metadata_ok = checker.schema(metadata, "references/lab.json", "references/lab.schema.json", Draft202012Validator)
        if cli_ok and metadata_ok:
            checker.check_contracts(cli, metadata)
        checker.check_sources()
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, IndexError) as exc:
        checker.error("invalid_input", ".", str(exc))
    return checker.report


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    if len(sys.argv) != 1:
        checker = LabValidator(root)
        checker.error("unsupported_argument", "support/validate_lab.py", "This checker takes no command-line arguments.")
        report = checker.report
    else:
        report = validate(root)
    print(json.dumps(report, ensure_ascii=False))
    if any(error["code"] == "missing_dependency" for error in report["errors"]):
        return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
