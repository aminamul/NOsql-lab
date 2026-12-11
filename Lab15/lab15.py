
from __future__ import annotations

import os
from typing import List, Optional, Tuple

import redis
from redis.exceptions import ConnectionError, RedisError, ResponseError


class RatingService:
    """
    Service for managing player ratings using Redis Sorted Set.

    Key: LEADERBOARD_KEY (default "game:leaderboard")
    Members: player_id (str)
    Score: rating (float)
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 6379,
        db: int = 0,
        password: Optional[str] = None,
        leaderboard_key: str = "game:leaderboard",
        socket_timeout: float = 2.0,
    ):
        self.leaderboard_key = leaderboard_key
        self._client = redis.Redis(
            host=host,
            port=port,
            db=db,
            password=password or None,
            decode_responses=True,
            socket_timeout=socket_timeout,
            socket_connect_timeout=socket_timeout,
        )

    def ping(self) -> bool:
        """Check connectivity. Raises controlled error on failure."""
        try:
            return self._client.ping()
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Redis unavailable: {e}") from e

    def set_score(self, player_id: str, score: float) -> float:
        """
        Create or update player score (ZADD).
        Returns the new score.
        """
        if not player_id:
            raise ValueError("player_id must be non-empty")
        try:
            self._client.zadd(self.leaderboard_key, {player_id: score})
            return score
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Failed to set score: {e}") from e

    def incr_score(self, player_id: str, delta: float = 1.0) -> float:
        """Atomically increment score (ZINCRBY). Returns new score."""
        if not player_id:
            raise ValueError("player_id must be non-empty")
        try:
            return float(self._client.zincrby(self.leaderboard_key, delta, player_id))
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Failed to incr score: {e}") from e

    def get_score(self, player_id: str) -> Optional[float]:
        """Get current score (ZSCORE). None if player not present."""
        try:
            val = self._client.zscore(self.leaderboard_key, player_id)
            return float(val) if val is not None else None
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Failed to get score: {e}") from e

    def get_rank(self, player_id: str, reverse: bool = True) -> Optional[int]:
        """
        Get rank (0-based). reverse=True → highest score = rank 0 (ZREVRANK).
        """
        try:
            if reverse:
                rank = self._client.zrevrank(self.leaderboard_key, player_id)
            else:
                rank = self._client.zrank(self.leaderboard_key, player_id)
            return int(rank) if rank is not None else None
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Failed to get rank: {e}") from e

    def top_n(self, n: int = 10, with_scores: bool = True) -> List[Tuple[str, float]]:
        """
        Get top-N players by score descending (ZREVRANGE).
        Returns list of (player_id, score).
        """
        if n <= 0:
            return []
        try:
            if with_scores:
                raw = self._client.zrevrange(self.leaderboard_key, 0, n - 1, withscores=True)
                return [(pid, float(sc)) for pid, sc in raw]
            else:
                return [(pid, 0.0) for pid in self._client.zrevrange(self.leaderboard_key, 0, n - 1)]
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Failed to get top-n: {e}") from e

    def remove_player(self, player_id: str) -> bool:
        """Remove player from leaderboard (ZREM). Returns True if removed."""
        try:
            return bool(self._client.zrem(self.leaderboard_key, player_id))
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Failed to remove player: {e}") from e

    def count(self) -> int:
        """Number of players (ZCARD)."""
        try:
            return int(self._client.zcard(self.leaderboard_key))
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Failed to count: {e}") from e

    def clear(self) -> None:
        """Delete the entire leaderboard key (for tests only)."""
        try:
            self._client.delete(self.leaderboard_key)
        except (ConnectionError, RedisError) as e:
            raise RuntimeError(f"Failed to clear: {e}") from e

    def close(self) -> None:
        self._client.close()


def create_service_from_env() -> RatingService:
    """Factory that reads connection params from environment."""
    host = os.getenv("REDIS_HOST", "127.0.0.1")
    port = int(os.getenv("REDIS_PORT", "6379"))
    db = int(os.getenv("REDIS_DB", "0"))
    password = os.getenv("REDIS_PASSWORD") or None
    key = os.getenv("LEADERBOARD_KEY", "game:leaderboard")
    return RatingService(host=host, port=port, db=db, password=password, leaderboard_key=key)
