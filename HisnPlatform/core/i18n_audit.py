"""Find user-facing strings that have no Arabic translation (F05-3).

The gettext command-line tools are not needed: templates are read with Django's own
template lexer and Python files with ``ast``. Used by a test and by the
``i18n_missing`` management command.
"""

import ast
import re
from pathlib import Path

from django.conf import settings
from django.template.base import Lexer, TokenType

GETTEXT_NAMES = {"_", "_lazy", "gettext", "gettext_lazy", "pgettext", "pgettext_lazy", "ngettext", "ngettext_lazy"}
SKIP_DIRS = {".venv", "node_modules", "migrations", "staticfiles", "locale", "__pycache__", "tests"}
TRANSLATE_RE = re.compile(r"""^(?:translate|trans)\s+(?P<q>["'])(?P<text>.*?)(?P=q)""", re.S)
VAR_RE = re.compile(r"{{\s*([\w.]+)\s*(?:\|[^}]*)?}}")


def _project_files(pattern):
    root = Path(settings.BASE_DIR)
    for path in root.rglob(pattern):
        if not SKIP_DIRS.intersection(path.relative_to(root).parts) and not path.name.startswith("test"):
            yield path


def _block_text(tokens):
    parts = []
    for token in tokens:
        if token.token_type == TokenType.TEXT:
            parts.append(token.contents.replace("%", "%%"))
        elif token.token_type == TokenType.VAR:
            name = token.contents.split("|")[0].strip()
            parts.append(f"%({name})s")
    return "".join(parts)


def template_msgids(text):
    found = set()
    tokens = Lexer(text).tokenize()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.token_type == TokenType.BLOCK:
            contents = token.contents
            match = TRANSLATE_RE.match(contents)
            if match:
                found.add(match.group("text"))
            elif contents.startswith(("blocktranslate", "blocktrans")):
                trimmed = " trimmed" in contents
                singular, plural, current = [], [], None
                current = singular
                index += 1
                while index < len(tokens):
                    inner = tokens[index]
                    if inner.token_type == TokenType.BLOCK and inner.contents == "plural":
                        current = plural
                    elif inner.token_type == TokenType.BLOCK and inner.contents.startswith(
                            ("endblocktranslate", "endblocktrans")):
                        break
                    else:
                        current.append(inner)
                    index += 1
                msgid = _block_text(singular)
                if trimmed:
                    msgid = " ".join(msgid.split())
                found.add(msgid)
                if plural:
                    found.add(("plural", msgid))
        index += 1
    return {item for item in found if isinstance(item, str) and item.strip()}


def python_msgids(text):
    found = set()
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", None)
        if name not in GETTEXT_NAMES or not node.args:
            continue
        arg = node.args[1] if name.startswith("pgettext") and len(node.args) > 1 else node.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.strip():
            found.add(arg.value)
    return found


def source_msgids():
    msgids = set()
    for path in _project_files("*.html"):
        msgids |= template_msgids(path.read_text(encoding="utf-8"))
    for path in _project_files("*.txt"):
        if "templates" in path.parts:
            msgids |= template_msgids(path.read_text(encoding="utf-8"))
    for path in _project_files("*.py"):
        msgids |= python_msgids(path.read_text(encoding="utf-8"))
    return msgids


def po_path():
    return Path(settings.BASE_DIR) / "locale" / "ar" / "LC_MESSAGES" / "django.po"


def missing_translations():
    import polib

    catalog = polib.pofile(str(po_path()))
    translated = {entry.msgid for entry in catalog if entry.msgstr or entry.msgstr_plural}
    translated -= {entry.msgid for entry in catalog if "fuzzy" in entry.flags or entry.obsolete}
    return sorted(source_msgids() - translated)
