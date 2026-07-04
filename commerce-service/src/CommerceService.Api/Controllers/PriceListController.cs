// commerce-service/src/CommerceService.Api/Controllers/PriceListController.cs
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using CommerceService.Api.Data;
using CommerceService.Api.Models;

namespace CommerceService.Api.Controllers;

[ApiController]
[Route("api/[controller]")]  // تغییر مسیر
public class PriceListController : ControllerBase
{
    private readonly AppDbContext _db;

    public PriceListController(AppDbContext db) => _db = db;

    [HttpGet]
    public async Task<IActionResult> GetAll()
    {
        var items = await _db.PriceLists.ToListAsync();
        return Ok(items);
    }

    [HttpGet("{id}")]
    public async Task<IActionResult> Get(int id)
    {
        var item = await _db.PriceLists.FindAsync(id);
        if (item is null) return NotFound();
        return Ok(item);
    }

    [HttpPost]
    public async Task<IActionResult> Create([FromBody] PriceList price)
    {
        _db.PriceLists.Add(price);
        await _db.SaveChangesAsync();
        return CreatedAtAction(nameof(Get), new { id = price.Id }, price);
    }

    [HttpPut("{id}")]
    public async Task<IActionResult> Update(int id, [FromBody] PriceList updated)
    {
        var item = await _db.PriceLists.FindAsync(id);
        if (item is null) return NotFound();

        item.ProductSku = updated.ProductSku;
        item.ProductName = updated.ProductName;
        item.UnitPrice = updated.UnitPrice;
        item.Currency = updated.Currency;

        await _db.SaveChangesAsync();
        return Ok(item);
    }

    [HttpDelete("{id}")]
    public async Task<IActionResult> Delete(int id)
    {
        var item = await _db.PriceLists.FindAsync(id);
        if (item is null) return NotFound();

        _db.PriceLists.Remove(item);
        await _db.SaveChangesAsync();
        return NoContent();
    }
}