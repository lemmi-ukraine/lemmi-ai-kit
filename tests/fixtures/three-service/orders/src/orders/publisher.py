class OrderPublisher:
    def __init__(self, topic: str) -> None:
        self.topic = topic
        self.sent: list[dict[str, str]] = []

    def publish_order_placed(self, order_id: str) -> None:
        self.sent.append({"event": "OrderPlaced", "version": "v2", "order_id": order_id})
