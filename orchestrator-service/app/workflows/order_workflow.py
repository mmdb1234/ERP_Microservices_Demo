import asyncio
import logging
from typing import Dict, Any
import httpx
import json

from app.rabbitmq import RabbitMQClient

logger = logging.getLogger(__name__)

class OrderWorkflow:
    def __init__(self, rabbitmq: RabbitMQClient):
        self.rabbitmq = rabbitmq
        self.steps = [
            self.reserve_inventory,
            self.process_payment,
            self.create_order,
            self.update_commerce
        ]
        self.compensations = [
            self.compensate_reserve_inventory,
            self.compensate_process_payment,
            self.compensate_create_order,
            self.compensate_update_commerce
        ]
        self.step_results = []
        
    async def execute(self, workflow_id: str, order_data: Dict) -> Dict:
        """اجرای مراحل گردش کار"""
        logger.info(f"Starting order workflow {workflow_id}")
        
        try:
            # مرحله 1: رزرو موجودی
            inventory_result = await self.reserve_inventory(order_data)
            self.step_results.append(('reserve_inventory', inventory_result))
            
            # مرحله 2: پردازش پرداخت
            payment_result = await self.process_payment(order_data)
            self.step_results.append(('process_payment', payment_result))
            
            # مرحله 3: ایجاد سفارش
            order_result = await self.create_order(order_data)
            self.step_results.append(('create_order', order_result))
            
            # مرحله 4: به‌روزرسانی کامرس
            commerce_result = await self.update_commerce(order_data)
            self.step_results.append(('update_commerce', commerce_result))
            
            logger.info(f"Order workflow {workflow_id} completed successfully")
            
            return {
                'status': 'completed',
                'order_id': order_result.get('order_id'),
                'inventory_reserved': inventory_result,
                'payment_processed': payment_result,
                'commerce_updated': commerce_result
            }
            
        except Exception as e:
            logger.error(f"Order workflow {workflow_id} failed at step: {str(e)}")
            raise
            
    async def reserve_inventory(self, order_data: Dict) -> Dict:
        """رزرو موجودی از طریق Inventory Service"""
        logger.info("Reserving inventory...")
        
        correlation_id = await self.rabbitmq.publish(
            queue='inventory_requests',
            message={
                'action': 'reserve',
                'workflow_id': order_data.get('workflow_id'),
                'product_id': order_data['items'][0]['product_id'],
                'quantity': sum(item['quantity'] for item in order_data['items']),
                'order_data': order_data
            }
        )
        
        response = await self.rabbitmq.wait_for_response(correlation_id, timeout=30)
        
        if not response.get('success'):
            raise Exception(f"Inventory reservation failed: {response.get('error', 'Unknown error')}")
            
        return response
        
    async def process_payment(self, order_data: Dict) -> Dict:
        """پردازش پرداخت از طریق Payment Service (در صورت وجود)"""
        logger.info("Processing payment...")
        
        # در صورت نداشتن Payment Service، شبیه‌سازی
        # در حالت واقعی، به سرویس پرداخت متصل می‌شود
        await asyncio.sleep(2)  # شبیه‌سازی پردازش
        
        return {
            'success': True,
            'payment_id': f'pay_{order_data.get("workflow_id")}',
            'amount': order_data['total_amount'],
            'status': 'completed'
        }
        
    async def create_order(self, order_data: Dict) -> Dict:
        """ایجاد سفارش از طریق Order Service"""
        logger.info("Creating order...")
        
        correlation_id = await self.rabbitmq.publish(
            queue='order_requests',
            message={
                'action': 'create',
                'workflow_id': order_data.get('workflow_id'),
                'order_data': order_data
            }
        )
        
        response = await self.rabbitmq.wait_for_response(correlation_id, timeout=30)
        
        if not response.get('success'):
            raise Exception(f"Order creation failed: {response.get('error', 'Unknown error')}")
            
        return response
        
    async def update_commerce(self, order_data: Dict) -> Dict:
        """به‌روزرسانی کامرس از طریق Commerce Service"""
        logger.info("Updating commerce...")
        
        correlation_id = await self.rabbitmq.publish(
            queue='commerce_requests',
            message={
                'action': 'update_order',
                'workflow_id': order_data.get('workflow_id'),
                'order_data': order_data
            }
        )
        
        response = await self.rabbitmq.wait_for_response(correlation_id, timeout=30)
        
        if not response.get('success'):
            raise Exception(f"Commerce update failed: {response.get('error', 'Unknown error')}")
            
        return response
        
    # عملیات جبران‌سازی
    async def compensate_reserve_inventory(self, order_data: Dict):
        """جبران‌سازی رزرو موجودی"""
        logger.info("Compensating inventory reservation...")
        
        await self.rabbitmq.publish(
            queue='inventory_requests',
            message={
                'action': 'release',
                'workflow_id': order_data.get('workflow_id'),
                'product_id': order_data['items'][0]['product_id'],
                'quantity': sum(item['quantity'] for item in order_data['items'])
            }
        )
        
    async def compensate_process_payment(self, order_data: Dict):
        """جبران‌سازی پرداخت"""
        logger.info("Compensating payment...")
        # در صورت وجود سرویس پرداخت، عملیات برگشت وجه انجام می‌شود
        await asyncio.sleep(1)
        
    async def compensate_create_order(self, order_data: Dict):
        """جبران‌سازی ایجاد سفارش"""
        logger.info("Compensating order creation...")
        
        await self.rabbitmq.publish(
            queue='order_requests',
            message={
                'action': 'cancel',
                'workflow_id': order_data.get('workflow_id')
            }
        )
        
    async def compensate_update_commerce(self, order_data: Dict):
        """جبران‌سازی به‌روزرسانی کامرس"""
        logger.info("Compensating commerce update...")
        
        await self.rabbitmq.publish(
            queue='commerce_requests',
            message={
                'action': 'revert_order',
                'workflow_id': order_data.get('workflow_id')
            }
        )