"""In-memory sessions for the local, synthetic web demo. Nothing is written to disk.

At most MAX_SESSIONS live at once; a session expires TTL_S seconds after its last use. When
the store is full, expired sessions are dropped first, then the least recently used one.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field

from manzoor_agents import Asked, Escalation, Finished

MAX_SESSIONS = 100
TTL_S = 30 * 60


@dataclass
class Session:
    id: str
    lang: str
    turn: Asked | Finished | Escalation  # where the conversation is
    last_used: float
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


class SessionStore:
    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        max_sessions: int = MAX_SESSIONS,
        ttl_s: float = TTL_S,
    ) -> None:
        self._clock = clock
        self._max = max_sessions
        self._ttl = ttl_s
        self._sessions: OrderedDict[str, Session] = OrderedDict()  # least recently used first
        self._lock = threading.Lock()

    def __len__(self) -> int:
        with self._lock:
            self._drop_expired()
            return len(self._sessions)

    def create(self, lang: str, turn: Asked | Finished) -> Session:
        with self._lock:
            self._drop_expired()
            while len(self._sessions) >= self._max:
                self._sessions.popitem(last=False)
            session = Session(secrets.token_urlsafe(16), lang, turn, self._clock())
            self._sessions[session.id] = session
            return session

    def get(self, session_id: str) -> Session | None:
        """The live session, marked as used now; None if unknown or expired."""
        with self._lock:
            self._drop_expired()
            session = self._sessions.get(session_id)
            if session is not None:
                session.last_used = self._clock()
                self._sessions.move_to_end(session_id)
            return session

    def _drop_expired(self) -> None:
        now = self._clock()
        for session_id in [s.id for s in self._sessions.values() if now - s.last_used > self._ttl]:
            del self._sessions[session_id]
