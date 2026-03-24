"""Read document tool — extract text from PDF/DOCX."""
from __future__ import annotations
import os
from typing import Any

class ReadDocumentTool:
    @property
    def name(self) -> str: return "read_document"
    @property
    def description(self) -> str: return "Extract text from PDF, DOCX, or other documents."
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "workspace": {"type": "string"},
                "page_range": {"type": "string", "description": "e.g. '1-5'"},
            },
            "required": ["path"],
        }
    async def execute(self, args: dict[str, Any]) -> str:
        path = str(args.get("path", ""))
        workspace = str(args.get("workspace") or "")
        if workspace and not os.path.isabs(path):
            path = os.path.join(workspace, path)
        if not os.path.exists(path):
            return f"Error: file not found: {path}"
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".pdf":
                try:
                    import pdfplumber
                    with pdfplumber.open(path) as pdf:
                        return "\n".join(p.extract_text() or "" for p in pdf.pages)
                except ImportError:
                    return f"[PDF: install pdfplumber to read {os.path.basename(path)}]"
            elif ext in (".docx", ".doc"):
                try:
                    from docx import Document
                    doc = Document(path)
                    return "\n".join(p.text for p in doc.paragraphs)
                except ImportError:
                    return f"[DOCX: install python-docx to read {os.path.basename(path)}]"
            else:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    return f.read()
        except Exception as exc:
            return f"Error reading document: {exc}"

__all__ = ["ReadDocumentTool"]
