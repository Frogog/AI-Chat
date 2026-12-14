import asyncio


class Bus:
    """Шина для передачи сообщений между адаптерами и приложением."""

    def __init__(self):
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()
