"""Media file store — mirror Go internal/media/store.go."""
from __future__ import annotations
import os
import uuid
import logging

logger = logging.getLogger("pyclaw.media.store")


class MediaStore:
    """Local filesystem media storage."""

    def __init__(self, base_dir: str) -> None:
        self._base_dir = base_dir
        os.makedirs(base_dir, exist_ok=True)

    def save(self, data: bytes, filename: str = "", ext: str = ".bin") -> str:
        """Save media data, return media ID."""
        media_id = str(uuid.uuid4())
        if filename:
            _, file_ext = os.path.splitext(filename)
            if file_ext:
                ext = file_ext
        path = os.path.join(self._base_dir, media_id + ext)
        with open(path, "wb") as f:
            f.write(data)
        return media_id

    def load_path(self, media_id: str) -> str:
        """Return file path for media ID. Raises FileNotFoundError if not found."""
        for entry in os.scandir(self._base_dir):
            if entry.name.startswith(media_id):
                return entry.path
        raise FileNotFoundError(f"media not found: {media_id}")

    def delete(self, media_id: str) -> bool:
        try:
            path = self.load_path(media_id)
            os.unlink(path)
            return True
        except FileNotFoundError:
            return False

    def exists(self, media_id: str) -> bool:
        try:
            self.load_path(media_id)
            return True
        except FileNotFoundError:
            return False
