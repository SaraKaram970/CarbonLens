"""Searchable knowledge base of trusted technical documents.

Documents listed in ``config/knowledge_sources.json`` are read with the
ingestion readers, split into overlapping chunks that keep file + page, and
indexed with TF-IDF (word 1-2 grams). Retrieval is lexical and fully offline;
the index is stored as JSONL chunks and rebuilt in memory on load (no pickle).

Every hit carries a citation so a recommendation can say exactly where its
evidence comes from.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any

from pydantic import BaseModel
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from ingestion.models import TableBlock, TextBlock
from ingestion.readers import read_file


ROOT = Path(__file__).resolve().parents[1]
SOURCES_PATH = ROOT / "config" / "knowledge_sources.json"
INDEX_DIR = ROOT / "data" / "processed" / "knowledge"


class Chunk(BaseModel):
    id: str
    source_id: str
    title: str
    publisher: str
    licence: str
    file: str
    page: int | None
    text: str


class Evidence(BaseModel):
    chunk_id: str
    source_id: str
    title: str
    publisher: str
    citation: str
    text: str
    score: float


def _chunks_from_text(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    text = re.sub(r"\.{4,}\s*\d*", " ", text)  # table-of-contents dot leaders
    # Browser "print to PDF" headers/footers (date, time, title, URL, page x/y).
    text = re.sub(r"(?m)^\d{1,2}/\d{1,2}/\d{2,4},? \d{1,2}:\d{2}\s*[AP]M.*$", "", text)
    text = re.sub(r"(?m)^https?://\S+\s+\d+/\d+\s*$", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text).strip()
    if len(text) <= size:
        return [text] if text else []
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):  # end at a sentence or line boundary when possible
            cut = max(text.rfind(". ", start, end), text.rfind("\n", start, end))
            if cut > start + size // 2:
                end = cut + 1
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return out


def build_chunks(sources_path: Path = SOURCES_PATH, root: Path = ROOT) -> tuple[list[Chunk], list[str]]:
    config = json.loads(sources_path.read_text(encoding="utf-8"))
    chunks: list[Chunk] = []
    problems: list[str] = []
    seen: set[str] = set()  # a page's table text often repeats its body text
    for source in config["sources"]:
        path = root / source["path"]
        if not path.is_file():
            problems.append(f"{source['id']}: file not found at {source['path']}")
            continue
        for block in read_file(path):
            if block.type == "issue":
                problems.append(f"{source['id']}: {block.message}")
                continue
            if isinstance(block, TextBlock):
                text = block.text
            elif isinstance(block, TableBlock):
                text = "\n".join(" | ".join("" if c is None else str(c) for c in row)
                                 for row in [block.header, *block.rows])
            else:
                continue
            for part in _chunks_from_text(text):
                key = re.sub(r"\W+", "", part.lower())
                if len(part) < 80 or key in seen:
                    continue
                seen.add(key)
                digest = hashlib.sha1(f"{source['id']}|{block.source.page}|{part}".encode()).hexdigest()[:12]
                chunks.append(Chunk(
                    id=digest, source_id=source["id"], title=source["title"], publisher=source["publisher"],
                    licence=source["licence"], file=Path(source["path"]).name, page=block.source.page, text=part,
                ))
    return chunks, problems


class KnowledgeBase:
    def __init__(self, chunks: list[Chunk]) -> None:
        if not chunks:
            raise ValueError("Knowledge base is empty; run `python -m knowledge build` first.")
        self.chunks = chunks
        self._vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1,
                                           stop_words="english", token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z0-9\-]+\b")
        self._matrix = self._vectorizer.fit_transform(c.text for c in chunks)

    # persistence -----------------------------------------------------------
    @classmethod
    def build(cls, index_dir: Path = INDEX_DIR, **kwargs: Any) -> tuple["KnowledgeBase", list[str]]:
        chunks, problems = build_chunks(**kwargs)
        index_dir.mkdir(parents=True, exist_ok=True)
        with (index_dir / "chunks.jsonl").open("w", encoding="utf-8") as handle:
            for chunk in chunks:
                handle.write(chunk.model_dump_json() + "\n")
        return cls(chunks), problems

    @classmethod
    def load(cls, index_dir: Path = INDEX_DIR) -> "KnowledgeBase":
        path = index_dir / "chunks.jsonl"
        if not path.is_file():
            raise FileNotFoundError(f"No knowledge index at {path}; run `python -m knowledge build`.")
        with path.open(encoding="utf-8") as handle:
            return cls([Chunk.model_validate_json(line) for line in handle if line.strip()])

    # search ------------------------------------------------------------------
    def search(self, query: str, k: int = 3, source_ids: list[str] | None = None,
               min_score: float = 0.05) -> list[Evidence]:
        scores = linear_kernel(self._vectorizer.transform([query]), self._matrix).ravel()
        order = scores.argsort()[::-1]
        hits: list[Evidence] = []
        for index in order:
            score = float(scores[index])
            if score < min_score or len(hits) >= k:
                break
            chunk = self.chunks[index]
            if source_ids and chunk.source_id not in source_ids:
                continue
            page = f", p. {chunk.page}" if chunk.page else ""
            hits.append(Evidence(
                chunk_id=chunk.id, source_id=chunk.source_id, title=chunk.title, publisher=chunk.publisher,
                citation=f"{chunk.publisher}, \"{chunk.title}\"{page} [{chunk.file}]", text=chunk.text, score=round(score, 4),
            ))
        return hits
