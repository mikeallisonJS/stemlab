import ast
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCOPE = ("stemlab", "tests", "app/src")
PY_SUFFIXES = {".py"}
JS_SUFFIXES = {".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"}

LICENSE = re.compile(r"copyright|licen[cs]e|SPDX-License-Identifier", re.IGNORECASE)
LINK = re.compile(r"https?://")

PY_DIRECTIVES = [
    re.compile(r"#\s*noqa:\s*[A-Z]+[0-9]+(\s*,\s*[A-Z]+[0-9]+)*\s*"),
    re.compile(r"#\s*ruff:\s*noqa:\s*[A-Z]+[0-9]+(\s*,\s*[A-Z]+[0-9]+)*\s*"),
    re.compile(r"#\s*type:\s*ignore\[[\w\-]+(\s*,\s*[\w\-]+)*\]\s*"),
    re.compile(r"#\s*pyright:\s*ignore\[[\w\-]+(\s*,\s*[\w\-]+)*\]\s*"),
    re.compile(r"#\s*mypy:.*"),
    re.compile(r"#\s*pragma:\s*no cover\s*"),
    re.compile(r"#\s*fmt:\s*(off|on|skip)\s*"),
]
PY_CODING = re.compile(r"#.*coding[:=]\s*[-\w.]+.*")

JS_DIRECTIVES = [
    re.compile(r"(eslint|oxlint)-disable(-next-line|-line)?\s+\S"),
    re.compile(r"@ts-expect-error\b.*\w"),
    re.compile(r"prettier-ignore\b"),
    re.compile(r"@jsxImportSource\s+\S"),
    re.compile(r"(v8|c8|istanbul)\s+ignore\b"),
]
JS_MARKERS = [
    re.compile(r"@vite-ignore\b"),
    re.compile(r"[@#]__PURE__"),
]
JS_REFERENCE = re.compile(r"///\s*<reference\s")

REGEX_AFTER_PUNCT = set("(,=:[!&|?{;+-*%<>~^")
REGEX_AFTER_WORD = {
    "return",
    "typeof",
    "case",
    "do",
    "else",
    "in",
    "of",
    "new",
    "delete",
    "void",
    "throw",
    "yield",
    "await",
    "instanceof",
}
CONTAINER_KEYWORDS = {"class", "interface", "type", "enum"}
EXPORT_MODIFIERS = {"default", "abstract", "declare"}


def python_violations(source: str) -> list[tuple[int, str]]:
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    header = _python_header(tokens)
    found = []
    in_script_block = False
    for token in tokens:
        if token.type != tokenize.COMMENT:
            continue
        text = token.string.rstrip()
        line = token.start[0]
        if in_script_block:
            in_script_block = text != "# ///"
            continue
        if text == "# /// script" and token.start[1] == 0:
            in_script_block = True
            continue
        if line in header or _python_directive(text, line) or LINK.search(text):
            continue
        found.append((line, text))
    found.extend(_docstring_violations(ast.parse(source)))
    return sorted(found)


def _python_header(tokens: list[tokenize.TokenInfo]) -> set[int]:
    lines = []
    texts = []
    for token in tokens:
        if token.type == tokenize.COMMENT:
            lines.append(token.start[0])
            texts.append(token.string)
        elif token.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.ENCODING):
            break
    return set(lines) if LICENSE.search("\n".join(texts)) else set()


def _python_directive(text: str, line: int) -> bool:
    if line == 1 and text.startswith("#!"):
        return True
    if line <= 2 and PY_CODING.fullmatch(text):
        return True
    return any(pattern.fullmatch(text) for pattern in PY_DIRECTIVES)


def _docstring_violations(module: ast.Module) -> list[tuple[int, str]]:
    found = []

    def visit(node: ast.AST, in_public_class: bool, at_module: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                named_public = not child.name.startswith("_")
                is_class = isinstance(child, ast.ClassDef)
                method = not is_class and in_public_class and isinstance(node, ast.ClassDef)
                kept = named_public and (at_module or method)
                docstring = _docstring_node(child)
                if docstring is not None and not kept:
                    found.append((docstring.lineno, _first_line(docstring.value.value)))
                visit(child, is_class and kept and at_module, False)
            else:
                visit(child, in_public_class, at_module)

    visit(module, False, True)
    return found


def _docstring_node(node: ast.AST) -> ast.Expr | None:
    body = getattr(node, "body", [])
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        if isinstance(body[0].value.value, str):
            return body[0]
    return None


def _first_line(text: str) -> str:
    return text.strip().splitlines()[0] if text.strip() else '""'


def js_violations(source: str) -> list[tuple[int, str]]:
    tokens = _js_tokens(source)
    header = _js_header(tokens)
    found = []
    stack: list[bool] = []
    exporting = False
    container = False
    for index, (kind, text, line) in enumerate(tokens):
        if kind == "comment":
            if index in header or _js_kept(text, tokens, index, stack):
                continue
            found.append((line, text.splitlines()[0]))
            continue
        if not stack:
            if kind == "word" and text == "export":
                exporting, container = True, False
            elif exporting and kind == "word" and text in CONTAINER_KEYWORDS:
                container = True
            elif exporting and kind == "word" and text not in EXPORT_MODIFIERS and not container:
                exporting = False
            elif text == ";":
                exporting, container = False, False
        if text == "{":
            stack.append(not stack and exporting and container)
            if len(stack) == 1:
                exporting, container = False, False
        elif text == "}" and stack:
            stack.pop()
    return found


def _js_header(tokens: list[tuple[str, str, int]]) -> set[int]:
    indexes = []
    for index, (kind, _text, _line) in enumerate(tokens):
        if kind != "comment":
            break
        indexes.append(index)
    joined = "\n".join(tokens[index][1] for index in indexes)
    return set(indexes) if LICENSE.search(joined) else set()


def _js_kept(text: str, tokens: list[tuple[str, str, int]], index: int, stack: list[bool]) -> bool:
    if LINK.search(text) or JS_REFERENCE.match(text):
        return True
    body = text[2:-2] if text.startswith("/*") else text[2:]
    body = body.lstrip("*/ \t\n")
    if any(pattern.match(body) for pattern in JS_DIRECTIVES) or any(pattern.search(body) for pattern in JS_MARKERS):
        return True
    if not text.startswith("/**") or text == "/**/":
        return False
    following = next((token for token in tokens[index + 1 :] if token[0] != "comment"), None)
    if following is None:
        return False
    if following[0] == "word" and following[1] == "export":
        return True
    return len(stack) == 1 and stack[0] and following[1] != "}"


def _js_tokens(source: str) -> list[tuple[str, str, int]]:
    tokens: list[tuple[str, str, int]] = []
    braces: list[bool] = []
    i = 0
    n = len(source)
    line = 1
    if source.startswith("#!"):
        i = source.find("\n") if "\n" in source else n

    def emit(kind: str, start: int, end: int) -> int:
        nonlocal line
        tokens.append((kind, source[start:end], line))
        line += source.count("\n", start, end)
        return end

    while i < n:
        char = source[i]
        if char == "\n":
            line += 1
            i += 1
        elif char.isspace():
            i += 1
        elif source.startswith("//", i):
            end = source.find("\n", i)
            i = emit("comment", i, n if end < 0 else end)
        elif source.startswith("/*", i):
            end = source.find("*/", i + 2)
            i = emit("comment", i, n if end < 0 else end + 2)
        elif char in "'\"":
            end = _string_end(source, i)
            i = emit("string", i, end) if end else emit("punct", i, i + 1)
        elif char == "`" or (char == "}" and braces and braces[-1]):
            if char == "}":
                braces.pop()
            end, opened = _template_end(source, i + 1)
            if opened:
                braces.append(True)
            i = emit("template", i, end)
        elif char == "/" and _regex_allowed(tokens, source, i):
            end = _regex_end(source, i)
            i = emit("regex", i, end) if end else emit("punct", i, i + 1)
        elif char.isalnum() or char in "_$":
            end = i
            while end < n and (source[end].isalnum() or source[end] in "_$"):
                end += 1
            i = emit("word", i, end)
        else:
            if char == "{":
                braces.append(False)
            elif char == "}" and braces:
                braces.pop()
            i = emit("punct", i, i + 1)
    return tokens


def _string_end(source: str, start: int) -> int:
    quote = source[start]
    i = start + 1
    while i < len(source) and source[i] not in (quote, "\n"):
        i += 2 if source[i] == "\\" else 1
    return i + 1 if i < len(source) and source[i] == quote else 0


def _template_end(source: str, i: int) -> tuple[int, bool]:
    while i < len(source):
        if source[i] == "\\":
            i += 2
        elif source[i] == "`":
            return i + 1, False
        elif source.startswith("${", i):
            return i + 2, True
        else:
            i += 1
    return len(source), False


def _regex_allowed(tokens: list[tuple[str, str, int]], source: str, i: int) -> bool:
    previous = next((token for token in reversed(tokens) if token[0] != "comment"), None)
    if previous is None:
        return True
    kind, text, _line = previous
    if kind == "punct" and text == "<":
        following = source[i + 1 : i + 2]
        return not (following.isalpha() or following == ">")
    if kind == "punct":
        return text in REGEX_AFTER_PUNCT
    return kind == "word" and text in REGEX_AFTER_WORD


def _regex_end(source: str, start: int) -> int:
    i = start + 1
    in_class = False
    while i < len(source) and source[i] != "\n":
        char = source[i]
        if char == "\\":
            i += 2
            continue
        if char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        elif char == "/" and not in_class:
            i += 1
            while i < len(source) and source[i].isalpha():
                i += 1
            return i
        i += 1
    return 0


def violations(path: Path, source: str) -> list[tuple[int, str]]:
    if path.suffix in PY_SUFFIXES:
        return python_violations(source)
    if path.suffix in JS_SUFFIXES:
        return js_violations(source)
    return []


def tracked_files() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "--", *SCOPE], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split("\n")
    return [ROOT / name for name in listed if name and Path(name).suffix in PY_SUFFIXES | JS_SUFFIXES]


def main(argv: list[str]) -> int:
    paths = [Path(arg).resolve() for arg in argv] or tracked_files()
    failures = 0
    for path in paths:
        for line, text in violations(path, path.read_text(encoding="utf-8")):
            shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
            print(f"{shown}:{line}: {text}")
            failures += 1
    if failures:
        print(
            f"{failures} comment(s) are not a license header, tool directive, public doc comment or link. "
            "Delete them and fix the code they excuse (CLAUDE.md: No comments).",
            file=sys.stderr,
        )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
