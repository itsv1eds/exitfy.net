"""Read literal plugin attributes without importing the plugin."""

import ast
import io
import re
import tokenize
import zipfile

ICON = re.compile(r"([a-zA-Z][a-zA-Z0-9_]*)/([0-9]{1,9})")
MAX_SOURCE = 8 * 1024 * 1024
MAX_BUNDLE = 10 * 1024 * 1024


def metadata(raw):
    if len(raw) > MAX_SOURCE:
        return {}
    fields = {}
    try:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        lines = text.split("\n")
        start = None
        indent = 0
        first = True
        for token in tokens:
            kind = token.type
            if kind == tokenize.INDENT:
                indent += 1
            elif kind == tokenize.DEDENT:
                indent -= 1
            elif kind in (tokenize.NEWLINE, tokenize.ENDMARKER):
                if start is not None:
                    source = "\n".join(lines[start : token.start[0]])
                    start = None
                    if len(source) <= 65536:
                        try:
                            statements = ast.parse(source).body
                        except (SyntaxError, ValueError, RecursionError, MemoryError):
                            statements = []
                        for stmt in statements:
                            if isinstance(stmt, ast.Assign) and isinstance(
                                stmt.value, ast.Constant
                            ):
                                for name in stmt.targets:
                                    if isinstance(name, ast.Name) and name.id in FIELDS:
                                        fields[name.id] = stmt.value.value
                first = True
            elif kind not in (tokenize.NL, tokenize.COMMENT):
                if first and not indent and token.string in FIELDS:
                    start = token.start[0] - 1
                first = False
    except (UnicodeError, tokenize.TokenError, SyntaxError):
        return {}
    return fields


FIELDS = {"__icon__", "__version__", "__id__", "__name__"}


def icon_ref(value):
    match = ICON.fullmatch(value) if isinstance(value, str) else None
    if match:
        return match[1], int(match[2])


def document_metadata(raw, suffix):
    if suffix == ".plugin":
        return metadata(raw)
    if suffix not in (".eaf", ".elyx") or len(raw) > MAX_BUNDLE:
        return {}
    from core.elyx_parser import _mapping, _path, _preflight, _YamlLoader, _read
    from core.plugin_parser import PluginParseError
    import yaml

    try:
        stream = io.BytesIO(raw)
        _preflight(stream)
        with zipfile.ZipFile(stream) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)) or len(names) > 10000:
                return {}

            def locate(base):
                return next(
                    (
                        base + ext
                        for ext in (".yaml", ".yml", ".json")
                        if base + ext in names
                    ),
                    None,
                )

            refmap = locate("refmap")
            refs = _mapping(archive, refmap) if refmap else {}
            path = refs.get("metainfo") or locate("metainfo")
            if path:
                path = _path(path)
                if path.endswith((".yaml", ".yml")):
                    obj = yaml.load(
                        _read(archive, path).decode("utf-8"), Loader=_YamlLoader
                    )
                    if not isinstance(obj, dict):
                        return {}
                else:
                    obj = _mapping(archive, path)
                return {
                    "__" + k.strip("_") + "__": v
                    for k, v in obj.items()
                    if k.strip("_") in ("id", "name", "version", "icon")
                    and isinstance(v, (str, int, float))
                }
    except (
        zipfile.BadZipFile,
        RuntimeError,
        OSError,
        ValueError,
        PluginParseError,
        SyntaxError,
        yaml.YAMLError,
        TypeError,
        RecursionError,
    ):
        pass
    return {}
