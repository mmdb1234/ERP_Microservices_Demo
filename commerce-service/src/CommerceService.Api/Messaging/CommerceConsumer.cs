// commerce-service/src/CommerceService.Api/Messaging/CommerceConsumer.cs
using System.Text;
using System.Text.Json;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using RabbitMQ.Client;
using RabbitMQ.Client.Events;
using CommerceService.Api.Data;
using CommerceService.Api.Models;

namespace CommerceService.Api.Messaging;

public class CommerceConsumer : BackgroundService
{
    private readonly ILogger<CommerceConsumer> _logger;
    private readonly AppDbContext _db;
    private readonly ConnectionFactory _factory;
    private IConnection _connection = null!;
    private IModel _channel = null!;

    public CommerceConsumer(ILogger<CommerceConsumer> logger, AppDbContext db)
    {
        _logger = logger;
        _db = db;
        var host = Environment.GetEnvironmentVariable("RABBITMQ_HOST") ?? "rabbitmq";
        var user = Environment.GetEnvironmentVariable("RABBITMQ_USER") ?? "admin";
        var pass = Environment.GetEnvironmentVariable("RABBITMQ_PASS") ?? "admin123";
        _factory = new ConnectionFactory
        {
            HostName = host,
            UserName = user,
            Password = pass,
        };
    }

    protected override Task ExecuteAsync(CancellationToken stoppingToken)
    {
        _connection = _factory.CreateConnection();
        _channel = _connection.CreateModel();
        var dlqArgs = new Dictionary<string, object>
        {
            { "x-dead-letter-exchange", "" },
            { "x-dead-letter-routing-key", "orchestrator_responses.dlq" },
        };
        _channel.QueueDeclare("commerce_requests", durable: true, exclusive: false, autoDelete: false,
            arguments: new Dictionary<string, object>
            {
                { "x-dead-letter-exchange", "" },
                { "x-dead-letter-routing-key", "commerce_requests.dlq" },
            });
        _channel.QueueDeclare("orchestrator_responses.dlq", durable: true, exclusive: false, autoDelete: false,
            arguments: new Dictionary<string, object> { { "x-message-ttl", 86400000 } });
        _channel.QueueDeclare("orchestrator_responses", durable: true, exclusive: false, autoDelete: false,
            arguments: dlqArgs);

        var consumer = new EventingBasicConsumer(_channel);
        consumer.Received += (_, ea) =>
        {
            var body = ea.Body.ToArray();
            var message = Encoding.UTF8.GetString(body);
            var msg = JsonSerializer.Deserialize<JsonElement>(message);
            var response = Handle(msg);
            if (response != null)
            {
                var respBytes = Encoding.UTF8.GetBytes(JsonSerializer.Serialize(response));
                _channel.BasicPublish(exchange: "", routingKey: "orchestrator_responses",
                    basicProperties: null, body: respBytes);
            }
            _channel.BasicAck(ea.DeliveryTag, false);
        };

        _channel.BasicConsume("commerce_requests", autoAck: false, consumer: consumer);
        return Task.CompletedTask;
    }

    private Dictionary<string, object>? Handle(JsonElement msg)
    {
        var action = msg.GetProperty("action").GetString();
        var workflowId = msg.GetProperty("workflow_id").GetString();
        var correlationId = msg.TryGetProperty("correlation_id", out var c) ? c.GetString() : "unknown";

        _logger.LogInformation("Commerce received: {Action} / {Workflow}", action, workflowId);

        if (action == "update_order")
        {
            var orderData = msg.GetProperty("order_data");
            var orderId = orderData.TryGetProperty("order_id", out var oid) ? oid.GetString() : workflowId;
            var customerName = orderData.TryGetProperty("customer_name", out var cn) ? cn.GetString() : "";
            var total = orderData.TryGetProperty("total_amount", out var t) ? t.GetDecimal() : 0;

            _db.OrderSummaries.Add(new OrderSummary
            {
                OrderId = orderId ?? "",
                CustomerName = customerName ?? "",
                TotalAmount = total,
                Status = "completed",
            });
            _db.SaveChanges();

            return new Dictionary<string, object>
            {
                ["success"] = true,
                ["action"] = action!,
                ["workflow_id"] = workflowId!,
                ["correlation_id"] = correlationId!,
                ["message"] = "Commerce updated"
            };
        }

        if (action == "revert_order")
        {
            return new Dictionary<string, object>
            {
                ["success"] = true,
                ["action"] = action!,
                ["workflow_id"] = workflowId!,
                ["correlation_id"] = correlationId!,
                ["message"] = "Commerce reverted"
            };
        }

        return null;
    }

    public override void Dispose()
    {
        _channel?.Close();
        _connection?.Close();
        base.Dispose();
    }
}
