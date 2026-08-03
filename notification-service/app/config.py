import os

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "admin")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "admin123")

NOTIFICATION_QUEUE = os.getenv("NOTIFICATION_QUEUE", "notification_events")
NOTIFICATION_DLQ = os.getenv("NOTIFICATION_DLQ", "notification_events.dlq")

GRPC_HOST = os.getenv("GRPC_HOST", "0.0.0.0")
GRPC_PORT = int(os.getenv("GRPC_PORT", "50052"))
REST_HOST = os.getenv("REST_HOST", "0.0.0.0")
REST_PORT = int(os.getenv("REST_PORT", "8006"))

EMAIL_ENABLED = os.getenv("EMAIL_ENABLED", "false").lower() == "true"
SMS_ENABLED = os.getenv("SMS_ENABLED", "false").lower() == "true"
PUSH_ENABLED = os.getenv("PUSH_ENABLED", "false").lower() == "true"
IN_APP_ENABLED = os.getenv("IN_APP_ENABLED", "true").lower() == "true"