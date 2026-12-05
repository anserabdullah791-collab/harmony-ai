"""
The languages Harmony writes.

Each entry tells Forge how to recognise a file, how to run it, and how to
check it for syntax errors before the boss ever sees it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Language:
    name: str
    extensions: tuple
    comment: str
    runner: Optional[str] = None      # how to execute a file
    checker: Optional[str] = None     # how to syntax-check without running
    package_manager: Optional[str] = None
    ecosystem: str = "general"


LANGUAGES: Dict[str, Language] = {
    # -- web ---------------------------------------------------------------
    "html": Language("html", (".html", ".htm"), "<!-- -->", ecosystem="web"),
    "css": Language("css", (".css",), "/* */", ecosystem="web"),
    "scss": Language("scss", (".scss",), "//", ecosystem="web"),
    "javascript": Language(
        "javascript", (".js", ".mjs", ".cjs"), "//",
        runner="node {file}",
        checker="node --check {file}",
        package_manager="npm", ecosystem="web",
    ),
    "typescript": Language(
        "typescript", (".ts", ".tsx"), "//",
        runner="npx tsx {file}",
        package_manager="npm", ecosystem="web",
    ),
    "jsx": Language("jsx", (".jsx",), "//", package_manager="npm", ecosystem="web"),
    "vue": Language("vue", (".vue",), "//", package_manager="npm", ecosystem="web"),
    "svelte": Language("svelte", (".svelte",), "//", package_manager="npm", ecosystem="web"),

    # -- backend -----------------------------------------------------------
    "python": Language(
        "python", (".py",), "#",
        runner="python3 {file}",
        checker="python3 -m py_compile {file}",
        package_manager="pip", ecosystem="backend",
    ),
    "go": Language("go", (".go",), "//", runner="go run {file}", package_manager="go", ecosystem="backend"),
    "rust": Language("rust", (".rs",), "//", package_manager="cargo", ecosystem="backend"),
    "java": Language("java", (".java",), "//", package_manager="maven", ecosystem="backend"),
    "kotlin": Language("kotlin", (".kt",), "//", package_manager="gradle", ecosystem="backend"),
    "csharp": Language("csharp", (".cs",), "//", package_manager="dotnet", ecosystem="backend"),
    "c": Language("c", (".c",), "//", ecosystem="backend"),
    "cpp": Language("cpp", (".cpp", ".cc", ".hpp"), "//", ecosystem="backend"),
    "php": Language("php", (".php",), "//", runner="php {file}", ecosystem="backend"),
    "ruby": Language("ruby", (".rb",), "#", runner="ruby {file}", ecosystem="backend"),
    "elixir": Language("elixir", (".ex", ".exs"), "#", runner="elixir {file}", ecosystem="backend"),

    # -- data and config ---------------------------------------------------
    "json": Language("json", (".json",), "", ecosystem="data"),
    "yaml": Language("yaml", (".yml", ".yaml"), "#", ecosystem="data"),
    "toml": Language("toml", (".toml",), "#", ecosystem="data"),
    "xml": Language("xml", (".xml",), "<!-- -->", ecosystem="data"),
    "sql": Language("sql", (".sql",), "--", ecosystem="data"),
    "graphql": Language("graphql", (".graphql", ".gql"), "#", ecosystem="data"),
    "markdown": Language("markdown", (".md", ".mdx"), "", ecosystem="data"),

    # -- shell and infra ---------------------------------------------------
    "bash": Language("bash", (".sh", ".bash", ".zsh"), "#", runner="bash {file}", ecosystem="system"),
    "powershell": Language("powershell", (".ps1",), "#", ecosystem="system"),
    "dockerfile": Language("dockerfile", ("Dockerfile", ".dockerfile"), "#", ecosystem="infra"),
    "terraform": Language("terraform", (".tf",), "#", ecosystem="infra"),
    "nginx": Language("nginx", (".conf",), "#", ecosystem="infra"),

    # -- mobile and other --------------------------------------------------
    "swift": Language("swift", (".swift",), "//", package_manager="spm", ecosystem="mobile"),
    "dart": Language("dart", (".dart",), "//", runner="dart {file}", package_manager="pub", ecosystem="mobile"),
    "r": Language("r", (".r",), "#", runner="Rscript {file}", ecosystem="science"),
    "lua": Language("lua", (".lua",), "--", runner="lua {file}", ecosystem="general"),
}

_EXT_INDEX: Dict[str, Language] = {}
for _lang in LANGUAGES.values():
    for _ext in _lang.extensions:
        _EXT_INDEX[_ext.lower()] = _lang


def detect(filename: str) -> Optional[Language]:
    """Work out a file's language from its name."""
    lower = filename.lower()
    for ext, lang in _EXT_INDEX.items():
        if lower.endswith(ext.lower()):
            return lang
    if "dockerfile" in lower:
        return LANGUAGES["dockerfile"]
    return None


def by_name(name: str) -> Optional[Language]:
    return LANGUAGES.get(name.lower())


def supported() -> List[str]:
    return sorted(LANGUAGES.keys())


def summary() -> Dict[str, int]:
    """How many languages Harmony covers, grouped by ecosystem."""
    out: Dict[str, int] = {}
    for lang in LANGUAGES.values():
        out[lang.ecosystem] = out.get(lang.ecosystem, 0) + 1
    out["total"] = len(LANGUAGES)
    return out
