"""scripts/check_comments.py: the comments the No comments rule keeps and the ones it fails."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "check_comments", Path(__file__).parent.parent / "scripts" / "check_comments.py"
)
check_comments = importlib.util.module_from_spec(_spec)
sys.modules["check_comments"] = check_comments
_spec.loader.exec_module(check_comments)


def py(source: str) -> list[int]:
    return [line for line, _text in check_comments.python_violations(source)]


def js(source: str) -> list[int]:
    return [line for line, _text in check_comments.js_violations(source)]


PY_KEEP = {
    "license header": "# Copyright 2026 Mike Allison\n# Licensed under the MIT license\nx = 1\n",
    "spdx header": "# SPDX-License-Identifier: MIT\nx = 1\n",
    "shebang": "#!/usr/bin/env python3\nx = 1\n",
    "coding line": "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\nx = 1\n",
    "pep 723 block": '# /// script\n# dependencies = ["rich"]\n# ///\nx = 1\n',
    "noqa with codes": "import os  # noqa: F401, E402\n",
    "ruff file noqa": "# ruff: noqa: E501\nx = 1\n",
    "type ignore with code": "x: int = 'a'  # type: ignore[assignment]\n",
    "pyright ignore with rule": "x: int = 'a'  # pyright: ignore[reportAssignmentType]\n",
    "mypy directive": "# mypy: disallow-untyped-defs\nx = 1\n",
    "pragma": "def f():  # pragma: no cover\n    return 1\n",
    "fmt": "x = [1,2]  # fmt: skip\n# fmt: off\ny = 1\n# fmt: on\n",
    "link": "x = 1  # https://github.com/pytorch/pytorch/issues/1\n",
    "module docstring": '"""What this module is for."""\n',
    "public function docstring": 'def run():\n    """Run it."""\n',
    "public class and method docstrings": 'class Job:\n    """A job."""\n\n    def start(self):\n        """Start it."""\n',
    "docstring under a module-level if": 'if True:\n    def run():\n        """Run it."""\n',
    "method docstring under a class-level if": 'class Job:\n    if True:\n        def start(self):\n            """Start."""\n',
    "comment text inside a string": 'x = "# not a comment"\n',
}

PY_KILL = {
    "narration": ("x = 1\n# set y\ny = 2\n", [2]),
    "inline note": ("x = 1  # the count\n", [1]),
    "section banner": ("# Models -----------\nx = 1\n", [1]),
    "todo without link": ("# TODO: make it faster\nx = 1\n", [1]),
    "commented-out code": ("# x = compute()\nx = 1\n", [1]),
    "bare noqa": ("import os  # noqa\n", [1]),
    "noqa with a reason": ("import os  # noqa: F401 - loads the plugins\n", [1]),
    "bare type ignore": ("x: int = 'a'  # type: ignore\n", [1]),
    "header without a license": ("# The CLI entry point\nx = 1\n", [1]),
    "private function docstring": ('def _helper():\n    """Help."""\n    return 1\n', [2]),
    "nested function docstring": ('def run():\n    def inner():\n        """Inner."""\n        return 1\n', [3]),
    "private method docstring": ('class Job:\n    def _step(self):\n        """Step."""\n', [3]),
    "dunder method docstring": ('class Job:\n    def __init__(self):\n        """Make one."""\n', [3]),
    "method of a private class": ('class _Job:\n    def start(self):\n        """Start."""\n', [3]),
    "private class docstring": ('class _Job:\n    """A job."""\n', [2]),
    "nested class docstring": ('class Job:\n    class Options:\n        """Options."""\n', [3]),
    "function inside a method under a class-level if": (
        'class Job:\n    if True:\n        def start(self):\n            def step():\n                """Step."""\n',
        [5],
    ),
    "attribute doc comment": ("class Job:\n    #: the id\n    id: str\n", [2]),
}


@pytest.mark.parametrize("source", PY_KEEP.values(), ids=PY_KEEP.keys())
def test_python_keeps(source):
    assert py(source) == []


@pytest.mark.parametrize(("source", "lines"), PY_KILL.values(), ids=PY_KILL.keys())
def test_python_kills(source, lines):
    assert py(source) == lines


JS_KEEP = {
    "license header": "/*\n * Copyright 2026 Mike Allison\n * SPDX-License-Identifier: MIT\n */\nexport const x = 1;\n",
    "eslint disable naming a rule": "// eslint-disable-next-line no-console\nconsole.log(1);\n",
    "eslint block disable": "/* eslint-disable no-console, no-alert */\nconsole.log(1);\n",
    "oxlint disable": "// oxlint-disable-next-line no-debugger\ndebugger;\n",
    "ts-expect-error with a reason": "// @ts-expect-error the types lag the runtime\nconst x: number = 'a';\n",
    "prettier-ignore": "// prettier-ignore\nconst grid = [1,0,\n  0,1];\n",
    "triple-slash reference": '/// <reference types="vite/client" />\nexport {};\n',
    "vite-ignore": "await import(/* @vite-ignore */ name);\n",
    "pure annotation": "export const x = /* @__PURE__ */ make();\n",
    "coverage ignore": "/* c8 ignore next */\nif (x) y();\n",
    "jsx import source": "/** @jsxImportSource preact */\nexport const x = 1;\n",
    "link": "const x = 1; // https://bugs.chromium.org/p/chromium/issues/detail?id=1\n",
    "doc on an export": "/** Add two numbers. */\nexport function add(a: number, b: number) {\n  return a + b;\n}\n",
    "doc on a default export": "/** The app. */\nexport default function App() {}\n",
    "doc on an exported interface member": ("export interface Props {\n  /** What to show */\n  label: string;\n}\n"),
    "doc on an exported class member": "export class Job {\n  /** Start it. */\n  start() {}\n}\n",
    "doc on an exported type member": "export type Shape = {\n  /** Width in pixels */\n  width: number;\n};\n",
    "slashes in strings": "const a = 'http' + \"//x\" + `/* ${b} */`;\n",
    "slashes in a template substitution": "const a = `${b + '//'}` + `${{ c: 1 }.c}`;\n",
    "regex literal": "const re = /\\/\\*.*\\*\\//g;\nconst s = x.replace(/\\/\\//, '');\n",
    "jsx closing tags": "const el = <p>a</p>;\nconst b = <br />;\n",
    "apostrophe in jsx text": "const el = <p>Don't stop</p>;\n",
    "scoped eslint rule": "// eslint-disable-next-line @typescript-eslint/no-explicit-any -- legacy\nlet x: any;\n",
    "doc on a declaration in an export list": "/** Run. */\nfunction run() {}\nexport { run };\n",
    "doc on a renamed export": "/** Run. */\nasync function run() {}\nexport { run as start, type Shape };\n",
    "doc on a default-exported binding": "/** Run. */\nconst run = () => 1;\nexport default run;\n",
    "doc on a member of a list-exported interface": (
        "interface Props {\n  /** Label */\n  label: string;\n}\nexport type { Props };\n"
    ),
    "regex after a control condition": "if (ready) /[/*]/.test(value);\n",
    "regex after a block": "if (ready) {}\n/[/*]/.test(value);\n",
    "regex after a bare block": "{\n}\n/[/*]/.test(value);\n",
    "doc on a member of a generic exported interface": (
        "export interface Box<T extends { id: string }> {\n  /** Value. */\n  value: T;\n}\n"
    ),
    "doc on a member of a generic with an arrow constraint": (
        "export interface Box<F extends (a: { id: string }) => void> {\n  /** Run. */\n  run: F;\n}\n"
    ),
    "regex after for-of": "for (const x of /a/.exec(s) ?? []) use(x);\n",
}

JS_KILL = {
    "line comment": ("const x = 1;\n// set y\nconst y = 2;\n", [2]),
    "trailing comment": ("const x = 1; // the count\n", [1]),
    "block comment": ("/* helpers */\nconst x = 1;\n", [1]),
    "section banner": ("// Models ---------\nconst x = 1;\n", [1]),
    "todo without link": ("// TODO: faster\nconst x = 1;\n", [1]),
    "eslint disable without a rule": ("// eslint-disable-next-line\nconsole.log(1);\n", [1]),
    "eslint disable with only a description": ("// eslint-disable-next-line -- workaround\nfoo();\n", [1]),
    "ts-ignore": ("// @ts-ignore\nconst x: number = 'a';\n", [1]),
    "bare ts-expect-error": ("// @ts-expect-error\nconst x: number = 'a';\n", [1]),
    "doc on a private function": ("/** Help. */\nfunction helper() {}\n", [1]),
    "doc on a private interface member": ("interface Props {\n  /** What to show */\n  label: string;\n}\n", [2]),
    "doc in an object literal": ("export const shell = {\n  /** The api */\n  api: 1,\n};\n", [2]),
    "doc inside an exported function": ("export function f() {\n  /** Step. */\n  const x = 1;\n}\n", [2]),
    "doc on a nested member": (
        "export interface A {\n  b: {\n    /** C */\n    c: number;\n  };\n}\n",
        [3],
    ),
    "jsx comment": ("const el = (\n  <div>\n    {/* the title */}\n    <h1 />\n  </div>\n);\n", [3]),
    "comment after a closing tag": ("const el = <p>a</p>; // label\n", [1]),
    "comment after a template": ("const a = `x${y}z`; // joined\n", [1]),
    "comment after a regex": ("const re = /a\\/b/; // slash\n", [1]),
    "doc on a helper beside an export list": ("/** Help. */\nfunction help() {}\nexport { run };\n", [1]),
    "comment after division by a call": ("const x = count() / 2; // half\n", [1]),
    "comment after division of an object expression": ("const x = ({ a: 1 }).a + {} / 2; // odd\n", [1]),
    "doc inside a generic constraint": ("export interface Box<T extends {\n  /** Id */\n  id: string;\n}> {}\n", [2]),
    "comment after division by a variable named of": ("const of = 6;\nconst x = of / 2; // note\n", [2]),
    "comment after division by a member named return": ("const x = a.return / 2; // note\n", [1]),
}


@pytest.mark.parametrize("source", JS_KEEP.values(), ids=JS_KEEP.keys())
def test_js_keeps(source):
    assert js(source) == []


@pytest.mark.parametrize(("source", "lines"), JS_KILL.values(), ids=JS_KILL.keys())
def test_js_kills(source, lines):
    assert js(source) == lines


def test_main_reports_and_fails(tmp_path, capsys):
    clean = tmp_path / "clean.py"
    clean.write_text("x = 1\n")
    dirty = tmp_path / "dirty.ts"
    dirty.write_text("const x = 1; // note\n")
    assert check_comments.main([str(clean)]) == 0
    assert check_comments.main([str(clean), str(dirty)]) == 1
    assert "dirty.ts:1: // note" in capsys.readouterr().out


def test_other_files_are_not_checked(tmp_path):
    assert check_comments.violations(tmp_path / "config.yaml", "# a comment\n") == []


def test_tracked_files_skip_unstaged_deletions(tmp_path, monkeypatch):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_kept.py").write_text("x = 1\n")
    (tmp_path / "tests" / "test_é.py").write_text("x = 1\n")
    (tmp_path / "tests" / "test_gone.py").write_text("x = 1\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    (tmp_path / "tests" / "test_gone.py").unlink()
    monkeypatch.setattr(check_comments, "ROOT", tmp_path)
    names = sorted(path.name for path in check_comments.tracked_files())
    assert names == ["test_kept.py", "test_é.py"]


def test_the_repository_has_no_comments(capsys):
    assert check_comments.main([]) == 0, capsys.readouterr().out
