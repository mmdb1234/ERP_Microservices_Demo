// commerce-service/src/CommerceService.Api/Models/PriceList.cs
namespace CommerceService.Api.Models;

public class PriceList
{
    public int Id { get; set; }
    public string ProductSku { get; set; } = string.Empty;
    public string ProductName { get; set; } = string.Empty;
    public decimal UnitPrice { get; set; }
    public string Currency { get; set; } = "IRR";
}
