import time
from collections import deque, defaultdict
from typing import Deque

class RateLimiter:
    def __init__(self):
        self.buckets: dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit_per_minute: int) -> bool:
        now = time.time()
        window_start = now - 60
        q = self.buckets[key]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= limit_per_minute:
            return False
        q.append(now)
        return True