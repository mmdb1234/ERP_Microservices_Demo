// commerce-service/src/CommerceService.Api/Models/OrderSummary.cs
namespace CommerceService.Api.Models;

public class OrderSummary
{
    public int Id { get; set; }
    public string OrderId { get; set; } = string.Empty;
    public string CustomerName { get; set; } = string.Empty;
    public decimal TotalAmount { get; set; }
    public string Status { get; set; } = "completed";
    public string? ErrorMessage { get; set; }
    public DateTime OrderDate { get; set; } = DateTime.UtcNow;
}
