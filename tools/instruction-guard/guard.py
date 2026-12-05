"""Check Git paths against a trusted copy of the instruction policy."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


def git(*args):
    return subprocess.run(
        ("git", *args), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ).stdout


def load_policy(filename):
    policy = json.loads(filename.read_text(encoding="utf-8"))
    rules = {}
    for kind in ("root_paths", "names_anywhere", "paths_anywhere"):
        entries = policy[kind]
        if not isinstance(entries, list) or not entries or not all(
            isinstance(path, str) and path and not path.startswith("/")
            for path in entries
        ):
            raise ValueError(f"неверный список правил {kind}")
        rules[kind] = tuple(path.casefold() for path in entries)
    return rules


def protected(path, rules):
    parts = path.casefold().split("/")
    if any(part in rules["names_anywhere"] for part in parts):
        return True
    lower = "/".join(parts)
    if any(lower == rule or lower.startswith(rule + "/") for rule in rules["root_paths"]):
        return True
    # Delimit path components so a name such as examples/.github-old stays ordinary.
    delimited = "/" + lower + "/"
    return any("/" + rule + "/" in delimited for rule in rules["paths_anywhere"])


def changed_paths(mode, base, head):
    diff = (
        "diff", "--name-only", "-z", "--no-renames", "--no-ext-diff",
        "--no-textconv", "--ignore-submodules=none",
    )
    if mode == "staged":
        paths = git(*diff, "--cached", "--")
    else:
        for sha in (base, head):
            if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", sha or ""):
                raise ValueError("нужны полные SHA базового коммита и коммита PR")
            if git("cat-file", "-t", sha).strip() != b"commit":
                raise ValueError("базовая ревизия и ревизия PR должны быть коммитами")
        ancestors = git("merge-base", "--all", base, head).splitlines()
        if len(ancestors) != 1:
            raise ValueError("не удалось определить единственную общую базу")
        paths = git(*diff, ancestors[0].decode("ascii"), head, "--")

    if paths and not paths.endswith(b"\x00"):
        raise ValueError("Git вернул неполный список путей")
    return (
        path.decode("utf-8", errors="surrogateescape")
        for path in paths.split(b"\x00") if path
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", type=Path, required=True)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("staged")
    between = modes.add_parser("between")
    between.add_argument("base")
    between.add_argument("head")
    args = parser.parse_args()
    try:
        if args.mode == "staged":
            paths = changed_paths(args.mode, None, None)
        else:
            paths = changed_paths(args.mode, args.base, args.head)
        rules = load_policy(args.policy)
        blocked = [path for path in paths if protected(path, rules)]
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        # Keep raw Git and file data out of runner commands and annotations.
        print(
            "INSTRUCTION_PROTECTION_ERROR\n"
            f"Проверка не завершена ({type(error).__name__}).",
            file=sys.stderr,
        )
        return 2

    if blocked:
        print(
            "INSTRUCTION_PROTECTION_ERROR\n"
            "В рамках проекта нельзя изменять образовательные инструкции. "
            "Обратитесь к владельцу репозитория.",
            file=sys.stderr,
        )
        for path in blocked:
            escaped = json.dumps(path, ensure_ascii=True)
            print("- " + escaped.replace(":", r"\u003a").replace("[", r"\u005b"), file=sys.stderr)
        return 1
    print("Проверка защищённых путей пройдена.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
