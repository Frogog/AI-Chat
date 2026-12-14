import asyncio

class Bus:
    def __init__(self):
        self.incoming = asyncio.Queue()  # adapters → dispatcher
        self.outgoing = asyncio.Queue()  # web → adapters