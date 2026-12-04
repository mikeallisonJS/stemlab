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
    re.compile(r"(eslint|oxlint)-disable(-next-line|-line)?\s+[@\w][\w@/-]*"),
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
CONTROL_KEYWORDS = {"if", "while", "for", "with"}
BLOCK_AFTER_WORD = {"else", "do", "try", "finally"}
BLOCK_AFTER_PUNCT = {")", ";", "{", "}"}
CONTAINER_KEYWORDS = {"class", "interface", "type", "enum"}
EXPORT_MODIFIERS = {"default", "abstract", "declare"}
DECLARATION_MODIFIERS = {"async", "abstract", "declare"}
DECLARATION_KEYWORDS = {"function", "class", "interface", "type", "enum", "const", "let", "var", "namespace"}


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
                kept = named_public and (at_module or (in_public_class and not is_class))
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
    exported = _export_list_names(tokens)
    found = []
    stack: list[bool] = []
    exporting = False
    container = False
    name = None
    angles = 0
    previous = ""
    for index, (kind, text, line) in enumerate(tokens):
        if kind == "comment":
            if index in header or _js_kept(text, tokens, index, stack, exported):
                continue
            found.append((line, text.splitlines()[0]))
            continue
        if not stack:
            if container and text == "<":
                angles += 1
            elif container and text == ">" and angles and previous != "=":
                angles -= 1
            elif kind == "word" and text == "export":
                exporting, container, name, angles = True, False, None, 0
            elif kind == "word" and text in CONTAINER_KEYWORDS and not container:
                container = True
            elif kind == "word" and container and name is None:
                name = text
            elif exporting and kind == "word" and text not in EXPORT_MODIFIERS and not container:
                exporting = False
            elif text == ";":
                exporting, container, name, angles = False, False, None, 0
        if text == "{" and not stack and angles:
            stack.append(False)
        elif text == "{":
            stack.append(not stack and container and (exporting or name in exported))
            if len(stack) == 1:
                exporting, container, name, angles = False, False, None, 0
        elif text == "}" and stack:
            stack.pop()
        previous = text
    return found


def _export_list_names(tokens: list[tuple[str, str, int]]) -> set[str]:
    code = [token for token in tokens if token[0] != "comment"]
    names = set()
    for index, (kind, text, _line) in enumerate(code[:-1]):
        if kind != "word" or text != "export":
            continue
        start = index + 2 if code[index + 1][1] == "type" else index + 1
        following = code[start][1] if start < len(code) else ""
        if following == "{":
            expecting = True
            for item_kind, item, _item_line in code[start + 1 :]:
                if item == "}":
                    break
                if item == ",":
                    expecting = True
                elif expecting and item_kind == "word" and item != "type":
                    names.add(item)
                    expecting = False
        elif following == "default" and index + 2 < len(code) and code[index + 2][0] == "word":
            names.add(code[index + 2][1])
    return names


def _declared_name(tokens: list[tuple[str, str, int]], index: int) -> str | None:
    code = (token for token in tokens[index:] if token[0] != "comment")
    seen_keyword = False
    for kind, text, _line in code:
        if not seen_keyword and kind == "word" and text in DECLARATION_MODIFIERS:
            continue
        if not seen_keyword and kind == "word" and text in DECLARATION_KEYWORDS:
            seen_keyword = True
            continue
        if seen_keyword and text == "*":
            continue
        return text if seen_keyword and kind == "word" else None
    return None


def _js_header(tokens: list[tuple[str, str, int]]) -> set[int]:
    indexes = []
    for index, (kind, _text, _line) in enumerate(tokens):
        if kind != "comment":
            break
        indexes.append(index)
    joined = "\n".join(tokens[index][1] for index in indexes)
    return set(indexes) if LICENSE.search(joined) else set()


def _js_kept(text: str, tokens: list[tuple[str, str, int]], index: int, stack: list[bool], exported: set[str]) -> bool:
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
    if not stack and _declared_name(tokens, index + 1) in exported:
        return True
    return len(stack) == 1 and stack[0] and following[1] != "}"


def _js_tokens(source: str) -> list[tuple[str, str, int]]:
    tokens: list[tuple[str, str, int]] = []
    braces: list[str] = []
    block_closes: set[int] = set()
    parens: list[str | None] = []
    control_closes: set[int] = set()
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
        elif char == "`" or (char == "}" and braces and braces[-1] == "template"):
            if char == "}":
                braces.pop()
            end, opened = _template_end(source, i + 1)
            if opened:
                braces.append("template")
            i = emit("template", i, end)
        elif char == "/" and _regex_allowed(tokens, source, i, parens, control_closes | block_closes):
            end = _regex_end(source, i)
            i = emit("regex", i, end) if end else emit("punct", i, i + 1)
        elif char.isalnum() or char in "_$":
            end = i
            while end < n and (source[end].isalnum() or source[end] in "_$"):
                end += 1
            i = emit("word", i, end)
        else:
            if char == "{":
                braces.append("block" if _opens_block(tokens) else "expression")
            elif char == "}" and braces and braces.pop() == "block":
                block_closes.add(len(tokens))
            elif char == "(":
                previous = _previous_code(tokens)
                keyword = previous[1] if previous and previous[0] == "word" else None
                parens.append(keyword if keyword in CONTROL_KEYWORDS and not _is_member(tokens) else None)
            elif char == ")" and parens and parens.pop():
                control_closes.add(len(tokens))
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


def _previous_code_index(tokens: list[tuple[str, str, int]], skip: int = 0) -> int | None:
    indexes = (index for index in range(len(tokens) - 1, -1, -1) if tokens[index][0] != "comment")
    for _ in range(skip):
        next(indexes, None)
    return next(indexes, None)


def _previous_code(tokens: list[tuple[str, str, int]], skip: int = 0) -> tuple[str, str, int] | None:
    index = _previous_code_index(tokens, skip)
    return None if index is None else tokens[index]


def _opens_block(tokens: list[tuple[str, str, int]]) -> bool:
    previous = _previous_code(tokens)
    if previous is None:
        return True
    kind, text, _line = previous
    if kind == "word":
        return text in BLOCK_AFTER_WORD
    if text == ">":
        before = _previous_code(tokens, 1)
        return before is not None and before[1] == "="
    return text in BLOCK_AFTER_PUNCT


def _is_member(tokens: list[tuple[str, str, int]]) -> bool:
    before = _previous_code(tokens, 1)
    return before is not None and before[1] == "."


def _regex_allowed(
    tokens: list[tuple[str, str, int]], source: str, i: int, parens: list[str | None], statement_ends: set[int]
) -> bool:
    previous = _previous_code(tokens)
    if previous is None:
        return True
    kind, text, _line = previous
    if kind == "punct" and text == "<":
        following = source[i + 1 : i + 2]
        return not (following.isalpha() or following == ">")
    if kind == "punct" and text in ")}":
        return _previous_code_index(tokens) in statement_ends
    if kind == "punct":
        return text in REGEX_AFTER_PUNCT
    if kind != "word" or text not in REGEX_AFTER_WORD or _is_member(tokens):
        return False
    return text != "of" or "for" in parens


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
        ["git", "ls-files", "-z", "--", *SCOPE], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split("\0")
    paths = [ROOT / name for name in listed if name and Path(name).suffix in PY_SUFFIXES | JS_SUFFIXES]
    return [path for path in paths if path.is_file()]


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
