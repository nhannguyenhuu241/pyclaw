"""KG extraction prompt builder. Mirrors Go internal/knowledgegraph/extractor_prompt.go."""
from __future__ import annotations

_EXTRACTION_PROMPT = """Extract entities and relationships from the following text.

Return JSON with this exact structure:
{
  "entities": [
    {
      "external_id": "unique-id-slug",
      "name": "Entity Name",
      "entity_type": "person|organization|concept|location|product|event|other",
      "description": "Brief description",
      "confidence": 0.85
    }
  ],
  "relations": [
    {
      "from_id": "entity-1-id",
      "to_id": "entity-2-id",
      "relation_type": "works_for|uses|created_by|located_in|related_to|etc",
      "description": "Brief relation description",
      "confidence": 0.80
    }
  ]
}

Rules:
- Only include entities with confidence >= 0.75
- external_id must be lowercase, hyphen-separated slug
- entity_type must be one of the specified types
- Return empty arrays if nothing found

Text to analyze:
<text>
{text}
</text>

JSON output:"""


def build_extraction_prompt(text: str) -> str:
    """Build LLM prompt for entity/relation extraction."""
    return _EXTRACTION_PROMPT.replace("{text}", text[:12000])


__all__ = ["build_extraction_prompt"]
