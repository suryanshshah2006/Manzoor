"""In-memory LRU of synthesised speech, keyed by a hash of (language code, text).

Only messages.yaml texts are ever spoken, so the cache holds no user data. It lives as long
as the server process: a replay never calls Sarvam again.
"""

from __future__ import annotations

import hashlib
from collections import OrderedDict

MAX_ENTRIES = 50


class AudioCache:
    def __init__(self, max_entries: int = MAX_ENTRIES) -> None:
        self.max_entries = max_entries
        self._entries: OrderedDict[str, bytes] = OrderedDict()

    @staticmethod
    def key(language_code: str, text: str) -> str:
        return hashlib.sha256(f"{language_code}\n{text}".encode()).hexdigest()

    def get(self, key: str) -> bytes | None:
        audio = self._entries.get(key)
        if audio is not None:
            self._entries.move_to_end(key)
        return audio

    def put(self, key: str, audio: bytes) -> None:
        self._entries[key] = audio
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)

    def __len__(self) -> int:
        return len(self._entries)
