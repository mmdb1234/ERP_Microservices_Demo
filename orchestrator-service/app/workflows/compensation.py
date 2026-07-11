import logging
from typing import Dict, Any
from app.rabbitmq import RabbitMQClient

logger = logging.getLogger(__name__)

class CompensationManager:
    def __init__(self, rabbitmq: RabbitMQClient):
        self.rabbitmq = rabbitmq
        self.compensation_actions = []
        
    async def compensate(self, workflow_id: str, order_data: Dict) -> Dict:
        """انجام عملیات جبران‌سازی"""
        logger.info(f"Starting compensation for workflow {workflow_id}")
        
        # عملیات جبران‌سازی به ترتیب معکوس
        compensation_steps = [
            ('commerce', self._compensate_commerce),
            ('order', self._compensate_order),
            ('payment', self._compensate_payment),
            ('inventory', self._compensate_inventory)
        ]
        
        results = {}
        for step_name, step_func in compensation_steps:
            try:
                result = await step_func(workflow_id, order_data)
                results[step_name] = result
                logger.info(f"Compensation step {step_name} completed for workflow {workflow_id}")
            except Exception as e:
                logger.error(f"Compensation step {step_name} failed for workflow {workflow_id}: {str(e)}")
                # ثبت خطا اما ادامه برای جبران‌سازی کامل
                results[step_name] = {'status': 'failed', 'error': str(e)}
                
        return {
            'status': 'compensated',
            'workflow_id': workflow_id,
            'steps': results
        }
        
    async def continue_compensation(self, workflow_id: str) -> Dict:
        """ادامه جبران‌سازی یک گردش کار ناموفق"""
        logger.info(f"Continuing compensation for workflow {workflow_id}")
        # منطق ادامه جبران‌سازی
        return {'status': 'continued', 'workflow_id': workflow_id}
        
    async def _compensate_inventory(self, workflow_id: str, order_data: Dict):
        """جبران‌سازی موجودی"""
        await self.rabbitmq.publish(
            queue='inventory_requests',
            message={
                'action': 'release',
                'workflow_id': workflow_id,
                'product_id': order_data['items'][0]['product_id'],
                'quantity': sum(item['quantity'] for item in order_data['items']),
                'compensation': True
            }
        )
        return {'status': 'compensated'}
        
    async def _compensate_payment(self, workflow_id: str, order_data: Dict):
        """جبران‌سازی پرداخت"""
        await self.rabbitmq.publish(
            queue='payment_requests',  # فرض بر وجود سرویس پرداخت
            message={
                'action': 'refund',
                'workflow_id': workflow_id,
                'amount': order_data['total_amount'],
                'compensation': True
            }
        )
        return {'status': 'compensated'}
        
    async def _compensate_order(self, workflow_id: str, order_data: Dict):
        """جبران‌سازی سفارش"""
        await self.rabbitmq.publish(
            queue='order_requests',
            message={
                'action': 'cancel',
                'workflow_id': workflow_id,
                'compensation': True
            }
        )
        return {'status': 'compensated'}
        
    async def _compensate_commerce(self, workflow_id: str, order_data: Dict):
        """جبران‌سازی کامرس"""
        await self.rabbitmq.publish(
            queue='commerce_requests',
            message={
                'action': 'revert',
                'workflow_id': workflow_id,
                'compensation': True
            }
        )
        return {'status': 'compensated'}