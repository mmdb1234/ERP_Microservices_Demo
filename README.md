# ERP Microservices Demo

A simple ERP system built using a **Microservices Architecture**.

This project demonstrates how multiple independent services can communicate through an **API Gateway** while remaining loosely coupled.

---

# Architecture

```
                    +----------------------+
                    |      API Gateway     |
                    |      FastAPI         |
                    +----------+-----------+
                               |
          -------------------------------------------------
          |                     |                        |
          |                     |                        |
+----------------+    +-------------------+    +----------------+
| Inventory      |    | Commerce Service  |    | Order Service  |
| FastAPI        |    | ASP.NET Core 8    |    | FastAPI         |
+----------------+    +-------------------+    +----------------+
```

---

# Services

## API Gateway

Technology:

- FastAPI
- HTTPX
- Dynamic Service Registry
- Rate Limiter

Responsibilities:

- Single entry point
- Request routing
- Service discovery
- Health checking
- Swagger documentation
- Rate limiting

Default URL

```
http://localhost:8000
```

---

## Inventory Service

Technology

- FastAPI
- SQLAlchemy
- SQLite

Features

- Product Management
- Stock Management
- Inventory CRUD
- SKU Validation

Endpoints

```
GET    /inventory/products
POST   /inventory/products
GET    /inventory/products/{id}
PUT    /inventory/products/{id}
DELETE /inventory/products/{id}

POST   /inventory/products/{id}/stock
```

Port

```
8001
```

---

## Order Service

Technology

- FastAPI
- SQLAlchemy
- SQLite

Features

- Create Orders
- Order Status
- Order Management

Endpoints

```
GET    /orders
POST   /orders
GET    /orders/{id}
PUT    /orders/{id}/status
DELETE /orders/{id}
```

Port

```
8002
```

---

## Commerce Service

Technology

- ASP.NET Core 8
- Entity Framework Core

Features

### Customers

```
GET
POST
PUT
DELETE
```

### Price List

```
GET
POST
PUT
DELETE
```

Port

```
5000
```

---

# Technologies

- Python 3.12
- FastAPI
- SQLAlchemy
- HTTPX
- ASP.NET Core 8
- Entity Framework Core
- Docker
- Docker Compose

---

# Docker

Build

```bash
docker compose build
```

Start

```bash
docker compose up
```

Detached mode

```bash
docker compose up -d
```

Stop

```bash
docker compose down
```

Rebuild

```bash
docker compose up --build
```

---

# Project Structure

```
ERPDemo/

│
├── gateway/
│   ├── app/
│   └── Dockerfile
│
├── inventory-service/
│   ├── app/
│   └── Dockerfile
│
├── order-service/
│   ├── app/
│   └── Dockerfile
│
├── commerce-service/
│   ├── src/
│   └── Dockerfile
│
├── docker-compose.yml
│
└── README.md
```

---

# API Documentation

Gateway Swagger

```
http://localhost:8000/docs
```

Inventory Swagger

```
http://localhost:8000/docs/inventory
```

Order Swagger

```
http://localhost:8000/docs/orders
```

Gateway Health

```
http://localhost:8000/health
```

Inventory Health

```
http://localhost:8000/inventory/health
```

Order Health

```
http://localhost:8000/orders/health
```

Commerce Health

```
http://localhost:8000/commerce/customers/health
```

---

# Service Communication

Every request passes through the API Gateway.

Example

```
Client
   |
   v
API Gateway
   |
   +----------------------+
   |                      |
Inventory             Order
   |
Commerce
```

---

# Features

- Microservices Architecture
- API Gateway
- Dockerized Services
- Independent Deployment
- REST APIs
- CRUD Operations
- Health Checks
- Rate Limiting
- Dynamic Service Registry
- Unified API Entry Point

---

# Future Improvements

- JWT Authentication
- RabbitMQ
- Kafka
- Redis Cache
- PostgreSQL
- Kubernetes
- Service Discovery (Consul)
- Logging (Serilog / ELK)
- Monitoring (Prometheus + Grafana)
- CI/CD Pipeline
- OpenTelemetry

---

# Running

After starting the containers:

```
Gateway

http://localhost:8000
```

```
Inventory

http://localhost:8000/inventory
```

```
Orders

http://localhost:8000/orders
```

```
Commerce

http://localhost:8000/commerce
```

---

# Author

ERP Microservices Demo

Built with FastAPI, ASP.NET Core and Docker.