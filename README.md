# odoo_mcp_server — MCP Server for Odoo 17

Módulo Odoo 17 que expone un servidor **MCP (Model Context Protocol)** para conectar Claude AI con tu instancia Odoo.

---

## Instalación

1. Copiar la carpeta `odoo_mcp_server` dentro del directorio de addons de tu Odoo:
   ```
   /path/to/odoo/addons/odoo_mcp_server/
   ```

2. Reiniciar el servidor Odoo:
   ```bash
   ./odoo-bin -c odoo.conf -u odoo_mcp_server
   ```

3. Activar modo desarrollador en Odoo y luego:
   **Aplicaciones → Actualizar lista → Buscar "MCP Server" → Instalar**

---

## Configuración

1. Ir a **Ajustes → MCP Server → Configuration**
2. Copiar el **API Key** generado automáticamente
3. Asegurarse que el servidor está **activo**

---

## Conectar con Claude (claude.ai)

En la configuración de MCP de Claude, agregar:

```json
{
  "mcpServers": {
    "odoo": {
      "url": "https://TU_ODOO_URL/mcp",
      "headers": {
        "Authorization": "Bearer TU_API_KEY"
      }
    }
  }
}
```

---

## Endpoints

| Método | URL | Descripción |
|--------|-----|-------------|
| GET | `/mcp/health` | Health check (sin auth) |
| GET | `/mcp` | SSE transport |
| POST | `/mcp` | JSON-RPC handler |

---

## Herramientas disponibles (Tools)

| Tool | Descripción |
|------|-------------|
| `search_partners` | Busca clientes/proveedores |
| `get_invoices` | Lista facturas con filtros |
| `get_products` | Busca productos |
| `get_sale_orders` | Lista órdenes de venta |
| `get_stock` | Consulta stock por producto |
| `create_partner` | Crea un nuevo partner |
| `run_odoo_search` | Búsqueda genérica en cualquier modelo permitido |

---

## Seguridad

- Autenticación por **Bearer Token** (API Key)
- Lista blanca de modelos accesibles vía `run_odoo_search`
- Límite configurable de registros por consulta
- El módulo corre con `sudo()` internamente — revisar y restringir según necesidad

---

## Nginx / Proxy (recomendado)

Si usás Nginx, agregar en el bloque `location /mcp`:

```nginx
location /mcp {
    proxy_pass http://127.0.0.1:8069;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;

    # Necesario para SSE
    proxy_buffering off;
    proxy_cache off;
    proxy_read_timeout 86400;
}
```

---

## Requisitos

- Odoo 17 Community o Enterprise
- Módulos: `base`, `account`, `sale`, `stock`, `product`
- HTTPS recomendado en producción
