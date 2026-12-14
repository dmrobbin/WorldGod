"""The world lock: a page read never sees the world in the middle of a beat.

A beat (and every other request that changes the world) holds this lock while it runs. A page read takes it too, so it waits for the beat in
hand, which takes milliseconds, and then sees the world whole. Two details make that work:

* It is fair (first come, first served). A skip runs beat after beat, and a plain lock would let it take the next beat before a waiting read
  ever got in; here a read that arrived during a beat gets the very next turn.
* It can be parked. A fight or a dungeon room waits for the player inside a beat, for as long as the player takes (seat.py). The wait parks the
  lock, so reads go on being answered during it, and takes it back, after any read in progress, when the player has answered.

The lock is re-entrant, and the thread that holds it may take it again (a beat calls code that reads). It is always taken after session._lock,
never before, so the two cannot deadlock."""
from __future__ import annotations

import threading
import time
from collections import deque


class WorldLock:
    def __init__(self) -> None:
        self._cond = threading.Condition(threading.Lock())
        self._owner: int | None = None
        self._count = 0
        self._line: deque = deque()   # tickets of those waiting, in the order they came

    def acquire(self, timeout: float | None = None) -> bool:
        me = threading.get_ident()
        end = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            if self._owner == me:
                self._count += 1
                return True
            ticket = object()
            self._line.append(ticket)
            while not (self._owner is None and self._line[0] is ticket):
                left = None if end is None else end - time.monotonic()
                if left is not None and left <= 0:
                    self._line.remove(ticket)
                    self._cond.notify_all()
                    return False
                self._cond.wait(left)
            self._line.popleft()
            self._owner, self._count = me, 1
            return True

    def release(self) -> None:
        with self._cond:
            if self._owner != threading.get_ident():
                raise RuntimeError("the world lock is not held by this thread")
            self._count -= 1
            if self._count == 0:
                self._owner = None
                self._cond.notify_all()

    def held(self) -> bool:
        """Whether the calling thread holds it."""
        return self._owner == threading.get_ident()

    def park(self) -> int:
        """Let go of every hold the calling thread has, and say how many it was (0 if it holds none), for `unpark`."""
        with self._cond:
            if self._owner != threading.get_ident():
                return 0
            count, self._count, self._owner = self._count, 0, None
            self._cond.notify_all()
            return count

    def unpark(self, count: int) -> None:
        """Take the holds back (waiting for whoever is in, and for those who came before)."""
        if count <= 0:
            return
        self.acquire()
        with self._cond:
            self._count = count


class _Parked:
    def __init__(self, lock: WorldLock) -> None:
        self.lock, self.count = lock, 0

    def __enter__(self):
        self.count = self.lock.park()
        return self

    def __exit__(self, *exc):
        self.lock.unpark(self.count)
        return False


WORLD = WorldLock()


def parked() -> _Parked:
    """`with parked():` around a wait for a player: reads are answered while it lasts. A no-op for a thread that does not hold the world."""
    return _Parked(WORLD)
