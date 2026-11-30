from orders.publisher import OrderPublisher


class OrderService:
    def __init__(self, publisher: OrderPublisher) -> None:
        self.publisher = publisher
        self.orders: list[str] = []

    def place_order(self, order_id: str) -> None:
        self.orders.append(order_id)
        self.publisher.publish_order_placed(order_id)
