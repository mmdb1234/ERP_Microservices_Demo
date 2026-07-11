# order-service/app/rabbitmq_consumer.py
import pika
import json

class OrderConsumer:
    def __init__(self):
        self.connection = pika.BlockingConnection(
            pika.ConnectionParameters(
                host='rabbitmq',
                port=5672,
                credentials=pika.PlainCredentials('admin', 'admin123')
            )
        )
        self.channel = self.connection.channel()
        self.channel.queue_declare(queue='order_requests')
        self.channel.basic_consume(
            queue='order_requests',
            on_message_callback=self.handle_request,
            auto_ack=False
        )
    
    def handle_request(self, ch, method, properties, body):
        data = json.loads(body)
        action = data.get('action')
        
        if action == 'create':
            # منطق ایجاد سفارش
            order_id = self.create_order(data['order_data'])
            self.send_response(data['correlation_id'], order_id)
        elif action == 'cancel':
            # منطق لغو سفارش
            self.cancel_order(data['order_id'])
        
        ch.basic_ack(delivery_tag=method.delivery_tag)