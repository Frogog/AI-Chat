from abc import ABC, abstractmethod


class Adapter(ABC):
    """Базовый интерфейс адаптера канала связи."""

    channel: str

    @abstractmethod
    async def start(self) -> None:
        """Запускает получение входящих сообщений."""
        pass

    @abstractmethod
    async def send(self, chat_id: str, text: str) -> None:
        """Отправляет сообщение во внешний канал."""
        pass

    @abstractmethod
    async def stop(self) -> None:
        """Останавливает адаптер."""
        pass
