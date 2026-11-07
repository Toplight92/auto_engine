"""Reusable knowledge base for Auto Engine."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from app.core.config import KNOWLEDGE_DIR
from app.core.models import KnowledgeItem


class KnowledgeBase:
    """Store and retrieve reusable automation engineering knowledge."""

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.base_dir = Path(base_dir or KNOWLEDGE_DIR)
        self.base_dir.mkdir(parents=True, exist_ok=True)

        self.knowledge_file = self.base_dir / "knowledge.json"

    def _load(self) -> List[Dict]:
        """Load all knowledge items from disk."""

        if not self.knowledge_file.exists():
            return []

        return json.loads(
            self.knowledge_file.read_text(encoding="utf-8")
        )

    def _save(self, items: List[Dict]) -> None:
        """Persist knowledge items to disk."""

        self.base_dir.mkdir(parents=True, exist_ok=True)

        self.knowledge_file.write_text(
            json.dumps(
                items,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def add(
        self,
        title: str,
        category: str,
        content: str,
        source: Optional[str] = None,
        version: Optional[str] = None,
        confidence: float = 1.0,
        tags: Optional[List[str]] = None,
    ) -> KnowledgeItem:
        """Add a reusable knowledge item."""

        item = KnowledgeItem(
            title=title,
            category=category,
            content=content,
            source=source,
            version=version,
            confidence=confidence,
            tags=tags or [],
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        items = self._load()
        items.append(asdict(item))
        self._save(items)

        return item

    def list_items(self) -> List[KnowledgeItem]:
        """Return all stored knowledge items."""

        return [
            KnowledgeItem(**item)
            for item in self._load()
        ]

    def search(
        self,
        query: str,
        category: Optional[str] = None,
    ) -> List[KnowledgeItem]:
        """Search knowledge by text and optional category."""

        query_lower = query.lower().strip()

        results = []

        for item in self.list_items():
            if category and item.category != category:
                continue

            searchable_text = " ".join(
                [
                    item.title,
                    item.category,
                    item.content,
                    item.source or "",
                    " ".join(item.tags),
                ]
            ).lower()

            if query_lower in searchable_text:
                results.append(item)

        return results

    def get_by_category(
        self,
        category: str,
    ) -> List[KnowledgeItem]:
        """Return knowledge items belonging to a category."""

        return [
            item
            for item in self.list_items()
            if item.category == category
        ]

    def count(self) -> int:
        """Return the number of stored knowledge items."""

        return len(self._load())


knowledge_base = KnowledgeBase()
