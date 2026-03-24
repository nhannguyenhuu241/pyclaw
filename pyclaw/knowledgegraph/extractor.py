"""KG entity/relation extractor using LLM. Mirrors Go internal/knowledgegraph/extractor.go."""
from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("pyclaw.knowledgegraph.extractor")

MAX_CHUNK_CHARS = 12000


@dataclass
class Entity:
    external_id: str = ""
    name: str = ""
    entity_type: str = ""
    description: str = ""
    confidence: float = 0.75
    properties: dict = field(default_factory=dict)


@dataclass
class Relation:
    from_id: str = ""
    to_id: str = ""
    relation_type: str = ""
    description: str = ""
    confidence: float = 0.75


@dataclass
class ExtractionResult:
    entities: list[Entity] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)


class KGExtractor:
    """Extracts entities and relations from text using an LLM provider."""

    def __init__(self, provider, model: str = "", min_confidence: float = 0.75) -> None:
        self._provider = provider
        self._model = model
        self._min_confidence = max(min_confidence, 0.1)

    async def extract(self, text: str) -> ExtractionResult:
        """Extract entities and relations from text."""
        if not text.strip():
            return ExtractionResult()

        if len(text) <= MAX_CHUNK_CHARS:
            return await self._extract_chunk(text)

        chunks = _split_chunks(text, MAX_CHUNK_CHARS)
        logger.info("kg extraction: splitting %d chars into %d chunks", len(text), len(chunks))

        merged = ExtractionResult()
        for i, chunk in enumerate(chunks):
            try:
                result = await self._extract_chunk(chunk)
                merged = _merge_results(merged, result)
            except Exception as exc:
                logger.warning("kg extraction chunk %d/%d failed: %s", i + 1, len(chunks), exc)
        return merged

    async def _extract_chunk(self, text: str) -> ExtractionResult:
        from pyclaw.knowledgegraph.extractor_prompt import build_extraction_prompt
        prompt = build_extraction_prompt(text)
        
        try:
            from pyclaw.providers.types import ChatRequest, Message
            req = ChatRequest(
                model=self._model,
                messages=[Message(role="user", content=prompt)],
                max_tokens=4096,
            )
            resp = await self._provider.chat(req)
            return _parse_extraction_response(resp.content)
        except Exception as exc:
            logger.error("kg extraction failed: %s", exc)
            return ExtractionResult()


def _parse_extraction_response(content: str) -> ExtractionResult:
    """Parse JSON extraction response from LLM."""
    try:
        # Find JSON block in response
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(content[start:end])
        else:
            return ExtractionResult()

        entities = [
            Entity(
                external_id=str(e.get("external_id", e.get("id", ""))),
                name=str(e.get("name", "")),
                entity_type=str(e.get("entity_type", e.get("type", ""))),
                description=str(e.get("description", "")),
                confidence=float(e.get("confidence", 0.75)),
            )
            for e in data.get("entities", [])
        ]
        relations = [
            Relation(
                from_id=str(r.get("from_id", r.get("from", ""))),
                to_id=str(r.get("to_id", r.get("to", ""))),
                relation_type=str(r.get("relation_type", r.get("type", ""))),
                description=str(r.get("description", "")),
                confidence=float(r.get("confidence", 0.75)),
            )
            for r in data.get("relations", [])
        ]
        return ExtractionResult(entities=entities, relations=relations)
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.debug("kg parse failed: %s", exc)
        return ExtractionResult()


def _split_chunks(text: str, max_chars: int) -> list[str]:
    chunks = []
    while text:
        if len(text) <= max_chars:
            chunks.append(text)
            break
        split = text.rfind("\n\n", 0, max_chars)
        if split < 0:
            split = text.rfind(" ", 0, max_chars)
        if split < 0:
            split = max_chars
        chunks.append(text[:split])
        text = text[split:].lstrip()
    return chunks


def _merge_results(a: ExtractionResult, b: ExtractionResult) -> ExtractionResult:
    seen_entities = {e.external_id for e in a.entities if e.external_id}
    seen_relations = {(r.from_id, r.to_id, r.relation_type) for r in a.relations}
    
    new_entities = [e for e in b.entities if e.external_id not in seen_entities]
    new_relations = [r for r in b.relations 
                     if (r.from_id, r.to_id, r.relation_type) not in seen_relations]
    
    return ExtractionResult(
        entities=a.entities + new_entities,
        relations=a.relations + new_relations,
    )


__all__ = ["KGExtractor", "ExtractionResult", "Entity", "Relation"]
