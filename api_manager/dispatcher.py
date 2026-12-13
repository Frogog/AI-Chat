async def run_dispatcher(bus, storage, ws_manager):
    while True:
        msg = await bus.incoming.get()
        await storage.add(msg)
        # await ws_manager.broadcast({"type": "message", "data": msg.model_dump(mode="json")})
        await ws_manager.broadcast({"type": "message", "data": msg})



        # Это говно для подписки на WS для конкретного чата
        # await ws_manager.broadcast(
        #     msg.chat_id,
        #     {"type": "message", "data": msg},
        # )