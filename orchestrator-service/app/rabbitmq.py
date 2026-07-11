import pika
import json
import asyncio
import logging
from typing import Dict, Any, Optional
import uuid
from datetime import datetime
import os

logger = logging.getLogger(__name__)

class RabbitMQClient:
    def __init__(self):
        self.host = os.getenv('RABBITMQ_HOST', 'rabbitmq')
        self.port = int(os.getenv('RABBITMQ_PORT', 5672))
        self.user = os.getenv('RABBITMQ_USER', 'admin')
        self.password = os.getenv('RABBITMQ_PASS', 'admin123')
        
        self.connection: Optional[pika.BlockingConnection] = None
        self.channel: Optional[pika.Channel] = None
        self.response_queues: Dict[str, asyncio.Future] = {}
        self.is_connected = False
        
    async def connect(self):
        """اتصال به RabbitMQ"""
        try:
            # اجرای در thread pool برای جلوگیری از blocking
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._connect_sync)
            self.is_connected = True
            logger.info(f"Connected to RabbitMQ at {self.host}:{self.port}")
        except Exception as e:
            logger.error(f"Failed to connect to RabbitMQ: {str(e)}")
            raise
            
    def _connect_sync(self):
        """اتصال همزمان به RabbitMQ"""
        credentials = pika.PlainCredentials(self.user, self.password)
        parameters = pika.ConnectionParameters(
            host=self.host,
            port=self.port,
            credentials=credentials,
            heartbeat=600,
            blocked_connection_timeout=300
        )
        self.connection = pika.BlockingConnection(parameters)
        self.channel = self.connection.channel()
        
        # تنظیم مصرف‌کننده برای پاسخ‌ها
        self.channel.queue_declare(queue='orchestrator_responses', durable=True)
        self.channel.basic_consume(
            queue='orchestrator_responses',
            on_message_callback=self._on_response,
            auto_ack=True
        )
        
    def _on_response(self, ch, method, properties, body):
        """پردازش پاسخ‌های دریافتی"""
        try:
            data = json.loads(body)
            correlation_id = data.get('correlation_id')
            
            if correlation_id and correlation_id in self.response_queues:
                future = self.response_queues.pop(correlation_id)
                if not future.done():
                    future.set_result(data)
                    
            logger.debug(f"Received response for correlation_id: {correlation_id}")
            
        except Exception as e:
            logger.error(f"Error processing response: {str(e)}")
            
    async def publish(self, queue: str, message: Dict, correlation_id: Optional[str] = None):
        """انتشار پیام در صف"""
        if not self.is_connected:
            await self.connect()
            
        try:
            # اضافه کردن correlation_id اگر داده نشده
            if not correlation_id:
                correlation_id = str(uuid.uuid4())
                
            message['correlation_id'] = correlation_id
            message['timestamp'] = datetime.now().isoformat()
            
            # اجرای در thread pool
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                self._publish_sync,
                queue,
                json.dumps(message)
            )
            
            logger.debug(f"Published message to {queue} with correlation_id: {correlation_id}")
            return correlation_id
            
        except Exception as e:
            logger.error(f"Failed to publish message: {str(e)}")
            raise
            
    def _publish_sync(self, queue: str, message: str):
        """انتشار همزمان پیام"""
        self.channel.queue_declare(queue=queue, durable=True)
        self.channel.basic_publish(
            exchange='',
            routing_key=queue,
            body=message.encode(),
            properties=pika.BasicProperties(
                delivery_mode=2,  # پیام پایدار
                content_type='application/json'
            )
        )
        
    async def wait_for_response(self, correlation_id: str, timeout: int = 30) -> Dict:
        """انتظار برای پاسخ با correlation_id مشخص"""
        future = asyncio.get_event_loop().create_future()
        self.response_queues[correlation_id] = future
        
        try:
            response = await asyncio.wait_for(future, timeout=timeout)
            return response
        except asyncio.TimeoutError:
            self.response_queues.pop(correlation_id, None)
            raise TimeoutError(f"No response received for correlation_id: {correlation_id}")
            
    async def close(self):
        """بستن اتصال"""
        if self.connection and not self.connection.is_closed:
            await asyncio.get_event_loop().run_in_executor(
                None,
                self.connection.close
            )
            self.is_connected = False
            logger.info("RabbitMQ connection closed")
            
    async def check_health(self) -> bool:
        """بررسی سلامت اتصال"""
        try:
            if not self.is_connected:
                await self.connect()
            return self.channel is not None and self.connection is not None
        except:
            return False