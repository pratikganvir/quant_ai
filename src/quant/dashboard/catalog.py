"""Group strategy write-ups with the reports that belong to them."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

_DOC_SUFFIXES = (
    "_trade_rules",
    "_execution",
    "_checklist",
    "_playbook",
)
_SKIP_SUFFIXES = {".ipynb", ".pine", ".py"}
# Longest prefix wins. A report stem matches when it equals the prefix or
# continues with an underscore, so average_only_walkforward does not claim
# average_only_strength_weight_walkforward.
_ALIASES = (
    ("nifty_ce_2026", "nifty_itm_call_sell"),
    ("nifty_index_trend", "nifty_10m_trend"),
    ("average_only_walkforward", "average_only_top5"),
    ("intraday_1m", "intraday_1m"),
)
_FAMILY_PREFIXES = (
    ("average_only", "Average only"),
    ("regime", "Regime"),
    ("nifty", "Nifty"),
    ("reliance", "Reliance"),
    ("gold", "Gold"),
)
FAMILY_ORDER = ("Average only", "Regime", "Nifty", "Reliance", "Gold", "Other")


@dataclass(frozen=True)
class Document:
    path: Path
    kind: str
    name: str
    rel: str


@dataclass(frozen=True)
class Strategy:
    id: str
    title: str
    family: str
    summary: str
    documents: tuple[Document, ...]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_catalog(root: Path | None = None) -> list[Strategy]:
    root = (root or repo_root()).resolve()
    strategies_dir = root / "strategies"
    reports_dir = root / "research" / "reports"
    buckets: dict[str, list[Document]] = {}

    strategy_ids: set[str] = set()
    if strategies_dir.is_dir():
        for path in sorted(strategies_dir.iterdir()):
            if not path.is_file() or path.suffix.lower() in _SKIP_SUFFIXES:
                continue
            if path.suffix.lower() != ".md":
                continue
            strategy_id = _strategy_id(path.stem)
            strategy_ids.add(strategy_id)
            buckets.setdefault(strategy_id, []).append(_document(path, root, "strategies"))

    if reports_dir.is_dir():
        for path in sorted(reports_dir.iterdir()):
            if not path.is_file() or path.name.startswith("."):
                continue
            if path.suffix.lower() not in {".json", ".md", ".xlsx"}:
                continue
            strategy_id = _assign_report(path.stem, strategy_ids)
            buckets.setdefault(strategy_id, []).append(_document(path, root, "reports"))

    strategies = [_finalize(strategy_id, docs) for strategy_id, docs in buckets.items()]
    strategies.sort(key=lambda item: (FAMILY_ORDER.index(item.family), item.title.lower()))
    return strategies


def get_strategy(strategy_id: str, root: Path | None = None) -> Strategy | None:
    for strategy in load_catalog(root):
        if strategy.id == strategy_id:
            return strategy
    return None


def _strategy_id(stem: str) -> str:
    for suffix in _DOC_SUFFIXES:
        if stem.endswith(suffix) and len(stem) > len(suffix):
            return stem[: -len(suffix)]
    return stem


def _is_prefix(stem: str, prefix: str) -> bool:
    return stem == prefix or stem.startswith(prefix + "_")


def _alias_for(stem: str) -> str | None:
    hits = [(prefix, target) for prefix, target in _ALIASES if _is_prefix(stem, prefix)]
    if not hits:
        return None
    return max(hits, key=lambda item: len(item[0]))[1]


def _assign_report(stem: str, strategy_ids: set[str]) -> str:
    alias = _alias_for(stem)
    if alias:
        return alias
    matches = [strategy_id for strategy_id in strategy_ids if _is_prefix(stem, strategy_id)]
    if matches:
        return max(matches, key=len)
    return stem


def _document(path: Path, root: Path, folder: str) -> Document:
    suffix = path.suffix.lower()
    stem = path.stem
    if suffix == ".xlsx":
        kind = "trades"
    elif suffix == ".json":
        kind = "data"
    elif stem.endswith("_execution"):
        kind = "execution"
    elif folder == "strategies":
        kind = "rules"
    else:
        kind = "narrative"
    try:
        rel = path.resolve().relative_to(root).as_posix()
    except ValueError:
        rel = path.name
    return Document(path=path.resolve(), kind=kind, name=path.name, rel=rel)


def _finalize(strategy_id: str, docs: list[Document]) -> Strategy:
    ordered = tuple(sorted(docs, key=_doc_sort))
    title_doc = _title_source(ordered)
    title = _humanize(strategy_id)
    summary = ""
    if title_doc is not None:
        text = _read_text(title_doc.path)
        title = _first_heading(text) or title
        summary = _summary(text)
    if not summary:
        summary = _summary_from_json(ordered)
    return Strategy(
        id=strategy_id,
        title=title,
        family=_family(strategy_id),
        summary=summary,
        documents=ordered,
    )


def _doc_sort(doc: Document) -> tuple[int, int, str]:
    kind_rank = {"rules": 0, "execution": 1, "narrative": 2, "data": 3, "trades": 4}
    if "trade_rules" in doc.name:
        prefer = 0
    elif "checklist" in doc.name or "playbook" in doc.name:
        prefer = 1
    else:
        prefer = 2
    return (kind_rank.get(doc.kind, 9), prefer, doc.name)


def _title_source(docs: tuple[Document, ...]) -> Document | None:
    markdown_docs = [doc for doc in docs if doc.kind in {"rules", "execution", "narrative"}]
    rules = [doc for doc in markdown_docs if doc.kind == "rules"]
    if rules:
        return rules[0]
    research = [doc for doc in markdown_docs if "research" in doc.name]
    if research:
        return research[0]
    return markdown_docs[0] if markdown_docs else None


def _family(strategy_id: str) -> str:
    for prefix, name in _FAMILY_PREFIXES:
        if _is_prefix(strategy_id, prefix):
            return name
    return "Other"


def _humanize(strategy_id: str) -> str:
    words = []
    for part in strategy_id.split("_"):
        words.append(part.upper() if part.isupper() else part.capitalize())
    return " ".join(words)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _first_heading(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return ""


def _summary(text: str) -> str:
    import re

    meta = re.compile(
        r"^(status|sample|instrument|research series|code|full grid|engine|engine version|"
        r"profile|style|data proxy|symbol|bars|max hold|run|splits|default profile|full rules)\b",
        re.I,
    )
    chunks: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("---") or stripped.startswith("|"):
            if chunks:
                break
            continue
        if stripped.startswith("- ") or stripped.startswith("* "):
            if chunks:
                break
            continue
        plain = re.sub(r"\*\*([^*]+)\*\*", r"\1", stripped)
        plain = re.sub(r"`([^`]+)`", r"\1", plain)
        plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
        if meta.match(plain):
            continue
        chunks.append(plain)
        if plain.endswith(".") and len(" ".join(chunks)) > 40:
            break
    blob = " ".join(chunks)
    if len(blob) > 320:
        blob = blob[:317].rstrip() + "..."
    return blob


def _summary_from_json(docs: tuple[Document, ...]) -> str:
    for doc in docs:
        if doc.kind != "data":
            continue
        try:
            payload = json.loads(doc.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        for key in ("verdict", "rule", "note"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                text = " ".join(value.split())
                if len(text) > 320:
                    text = text[:317].rstrip() + "..."
                return text
    return ""
