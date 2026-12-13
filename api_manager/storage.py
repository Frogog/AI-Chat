import json, asyncio
from pathlib import Path
# from models import Message
import os

class JsonStorage:
    def __init__(self, path: str):
        self.path = Path(path)
        self._lock = asyncio.Lock()
        self._messages: list[dict] = []
        if self.path.exists():
            if os.stat(self.path).st_size > 0:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self._messages = [ json.loads(item) if isinstance(item, str) else item for item in raw]

    # async def add(self, msg: Message) -> None:
    async def add(self, msg) -> None:
        async with self._lock:
            # self._messages.append(msg.model_dump(mode="json"))
            self._messages.append(msg)   # Тут оно уже в json
            self._flush()

    async def history(self, chat_id: str, limit: int = 100) -> list[dict]:
        async with self._lock:
            msgs = [m for m in self._messages if m["chat_id"] == int(chat_id)]

        return msgs[-limit:]

    def _flush(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._messages, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )




import asyncio
async def main():
    storage = JsonStorage("data/messages.json")
    print(await storage.history("460450332", 100))

if __name__ == "__main__":
    asyncio.run(main())
