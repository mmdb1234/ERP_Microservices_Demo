# inventory-service/app/rabbitmq_consumer.py
import pika
import json
import httpx
from app.main import app

class InventoryConsumer:
    def __init__(self):
        self.connection = pika.BlockingConnection(
            pika.ConnectionParameters(
                host='rabbitmq',
                port=5672,
                credentials=pika.PlainCredentials('admin', 'admin123')
            )
        )
        self.channel = self.connection.channel()
        self.channel.queue_declare(queue='inventory_requests')
        self.channel.basic_consume(
            queue='inventory_requests',
            on_message_callback=self.handle_request,
            auto_ack=False
        )
    
    def handle_request(self, ch, method, properties, body):
        data = json.loads(body)
        action = data.get('action')
        
        if action == 'reserve':
            # منطق رزرو موجودی
            success = self.reserve_inventory(data['product_id'], data['quantity'])
            # ارسال پاسخ به Orchestrator
            self.send_response(data['correlation_id'], success)
        elif action == 'release':
            # منطق برگشت موجودی
            self.release_inventory(data['product_id'], data['quantity'])
        
        ch.basic_ack(delivery_tag=method.delivery_tag)
    
    def start(self):
        self.channel.start_consuming()