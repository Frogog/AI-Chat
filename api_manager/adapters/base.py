from abc import ABC, abstractmethod

class Adapter(ABC):
    channel: str

    @abstractmethod
    async def start(self) -> None: ...

    @abstractmethod
    async def send(self, chat_id: str, text: str) -> None: ...