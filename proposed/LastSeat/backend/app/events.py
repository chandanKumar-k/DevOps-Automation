import asyncio
import json
from collections.abc import Callable
from redis.asyncio import Redis
from redis.exceptions import RedisError
from app.config import get_settings


class EventBus:
    def __init__(self) -> None:
        self.redis: Redis | None = None
        self.listeners: list[Callable[[dict], object]] = []
        self._subscriber_task: asyncio.Task | None = None

    async def start(self) -> None:
        try:
            self.redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
            await self.redis.ping()
            self._subscriber_task = asyncio.create_task(self._subscribe())
        except (RedisError, OSError, asyncio.TimeoutError):
            self.redis = None

    async def stop(self) -> None:
        if self._subscriber_task:
            self._subscriber_task.cancel()
        if self.redis:
            await self.redis.aclose()

    async def publish(self, channel: str, payload: dict) -> None:
        encoded = json.dumps(payload, default=str)
        if self.redis:
            await self.redis.publish(channel, encoded)
        else:
            for listener in self.listeners:
                result = listener(payload)
                if asyncio.iscoroutine(result):
                    await result

    async def _subscribe(self) -> None:
        assert self.redis
        pubsub = self.redis.pubsub()
        await pubsub.subscribe("lastseat.events")
        async for message in pubsub.listen():
            if message["type"] == "message":
                payload = json.loads(message["data"])
                for listener in self.listeners:
                    result = listener(payload)
                    if asyncio.iscoroutine(result):
                        await result


event_bus = EventBus()
