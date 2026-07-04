import httpx
import logging
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse
from .service_registry import registry

logger = logging.getLogger(__name__)
router = APIRouter()

SWAGGER_HTML = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <title>{title}</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css" />
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    SwaggerUIBundle({
      url: "{spec_url}",
      dom_id: "#swagger-ui",
      deepLinking: true,
      presets: [SwaggerUIBundle.presets.apis],
      layout: "BaseLayout",
    })
  </script>
</body>
</html>
"""

def render_swagger_html(title: str, spec_url: str) -> str:
    """رندر کردن HTML با جایگزینی دستی"""
    return SWAGGER_HTML.replace("{title}", title).replace("{spec_url}", spec_url)

@router.get("/openapi.json", include_in_schema=False)
async def unified_openapi():
    merged = {
        "openapi": "3.0.3",
        "info": {"title": "ERP Microservices — Unified API", "version": "1.0.0"},
        "servers": [{"url": "/", "description": "API Gateway"}],
        "paths": {},
        "components": {"schemas": {}},
    }

    async with httpx.AsyncClient(timeout=10) as client:
        for name, url in registry.list_services().items():
            try:
                # بررسی سلامت سرویس
                health_resp = await client.get(f"{url}/health")
                if health_resp.status_code != 200:
                    logger.warning(f"Service {name} is not healthy, skipping")
                    continue
                    
                # امتحان مسیرهای مختلف OpenAPI
                openapi_paths = [
                    "/openapi.json",           # برای FastAPI
                    "/swagger/v1/swagger.json", # برای .NET Swagger
                    "/api-docs",               # برای برخی سرویس‌ها
                ]
                
                spec = None
                for path in openapi_paths:
                    try:
                        resp = await client.get(f"{url}{path}")
                        if resp.status_code == 200:
                            spec = resp.json()
                            logger.info(f"Found OpenAPI for {name} at {path}")
                            break
                    except:
                        continue
                
                if not spec:
                    logger.warning(f"No OpenAPI found for {name}")
                    continue
                    
            except Exception as e:
                logger.error(f"Error fetching {name}: {e}")
                continue

            tag = name.title()
            
            # پردازش paths
            for path, methods in spec.get("paths", {}).items():
                prefixed = f"/{name}{path}"
                for method, details in methods.items():
                    if isinstance(details, dict):
                        if "tags" not in details or not details["tags"]:
                            details["tags"] = [tag]
                        elif "default" in details["tags"]:
                            details["tags"] = [tag]
                merged["paths"][prefixed] = methods

            # پردازش schemas
            for sname, schema in spec.get("components", {}).get("schemas", {}).items():
                merged["components"]["schemas"][sname] = schema

    return JSONResponse(merged)

@router.get("/docs", include_in_schema=False)
async def swagger_ui():
    return HTMLResponse(render_swagger_html(
        title="ERP API — Unified Docs", 
        spec_url="/openapi.json"
    ))

@router.get("/docs/{service_name}", include_in_schema=False)
async def service_swagger_ui(service_name: str):
    url = registry.get_url(service_name)
    if not url:
        return HTMLResponse(f"<h2>Service '{service_name}' not found</h2>", status_code=404)
    
    # استفاده از مسیر درست برای هر سرویس
    if service_name == "commerce":
        spec_url = f"/{service_name}/swagger/v1/swagger.json"
    else:
        spec_url = f"/{service_name}/openapi.json"
    
    return HTMLResponse(render_swagger_html(
        title=f"{service_name.title()} Service Docs", 
        spec_url=spec_url
    ))