"""Small, dependency-free BM25 index over guide sections.

Chinese text is tokenized into character bigrams, which works well for game
jargon such as 大招流 / 易伤 / 护盾 without needing a dictionary.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .guides import Guide

TOKEN_RE = re.compile(r"[\u4e00-\u9fff]+|[a-zA-Z0-9]+")


def tokenize(text: str) -> List[str]:
    tokens: List[str] = []
    for run in TOKEN_RE.findall((text or "").lower()):
        if "\u4e00" <= run[0] <= "\u9fff":
            if len(run) == 1:
                tokens.append(run)
            else:
                tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
        else:
            tokens.append(run)
    return tokens


@dataclass
class Chunk:
    guide_hero: str
    title: str
    section: str
    text: str
    source: str


def _split_long(text: str, limit: int = 560) -> List[str]:
    if len(text) <= limit:
        return [text]
    parts: List[str] = []
    current: List[str] = []
    size = 0
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if size + len(para) > limit and current:
            parts.append("\n\n".join(current))
            current = [para]
            size = len(para)
        else:
            current.append(para)
            size += len(para)
    if current:
        parts.append("\n\n".join(current))
    return parts


class GuideIndex:
    def __init__(self, guides: Dict[str, Guide]) -> None:
        self.guides = guides
        self.chunks: List[Chunk] = []
        self.postings: Dict[str, Dict[int, float]] = {}
        self.by_hero: Dict[str, List[int]] = {}
        self.avgdl = 1.0
        self._build()

    def _build(self) -> None:
        lengths = []
        for guide in self.guides.values():
            fields = tokenize(guide.hero) * 2 + tokenize(guide.title)
            for section, text in guide.sections:
                for part in _split_long(text):
                    tokens = tokenize(section + "\n" + part)
                    # the hero name and title are strong field signals
                    tokens += fields
                    if not tokens:
                        continue
                    idx = len(self.chunks)
                    lengths.append(len(tokens))
                    self.by_hero.setdefault(guide.hero, []).append(idx)
                    for term, count in Counter(tokens).items():
                        self.postings.setdefault(term, {})[idx] = count
                    self.chunks.append(
                        Chunk(
                            guide_hero=guide.hero,
                            title=guide.title,
                            section=section,
                            text=part.strip(),
                            source=guide.source,
                        )
                    )
        if not lengths:
            return
        # BM25 contributions stay fixed until the guides are reloaded.
        self.avgdl = sum(lengths) / len(lengths)
        k1, b = 1.5, 0.75
        norms = [k1 * (1 - b + b * size / self.avgdl) for size in lengths]
        for posting in self.postings.values():
            df = len(posting)
            idf = math.log(1.0 + (self.n - df + 0.5) / (df + 0.5))
            for idx, tf in posting.items():
                posting[idx] = idf * (tf * (k1 + 1)) / (tf + norms[idx])

    @property
    def n(self) -> int:
        return len(self.chunks)

    def search(self, query: str, hero: Optional[str] = None, top_k: int = 4) -> List[Dict[str, Any]]:
        terms = tokenize(query)
        if not terms or not self.chunks:
            return []
        subset = self.by_hero.get(hero, []) if hero else None
        scores = [0.0] * self.n
        for term in dict.fromkeys(terms):
            posting = self.postings.get(term)
            if not posting:
                continue
            if subset is None:
                for idx, weight in posting.items():
                    scores[idx] += weight
            else:
                for idx in subset:
                    scores[idx] += posting.get(idx, 0.0)
        # Preserve original guide order on equal scores, independent of query term order.
        candidates = range(self.n) if subset is None else subset
        ranked = sorted((i for i in candidates if scores[i]), key=scores.__getitem__, reverse=True)
        results = []
        for idx in ranked[:top_k]:
            chunk = self.chunks[idx]
            score = scores[idx]
            results.append(
                {
                    "hero": chunk.guide_hero,
                    "title": chunk.title,
                    "section": chunk.section,
                    "text": chunk.text,
                    "source": chunk.source,
                    "score": round(float(score), 3),
                }
            )
        return results

    def search_any(self, query: str, hero: Optional[str] = None, top_k: int = 4) -> List[Dict[str, Any]]:
        results = self.search(query, hero=hero, top_k=top_k)
        if results or not hero:
            return results
        return self.search(query, hero=None, top_k=top_k)
