# -*- coding: utf-8 -*-
"""
MCP (Model Context Protocol) HTTP Controller for Odoo 17.

Implements:
  GET  /mcp          → SSE stream (MCP transport)
  POST /mcp          → JSON-RPC message handler
  GET  /mcp/health   → health check (no auth)

Protocol reference: https://spec.modelcontextprotocol.io
"""

import json
import logging
import traceback
from datetime import datetime, date
from functools import wraps

from odoo import http
from odoo.http import request, Response

_logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _json_serial(obj):
    """JSON serializer for objects not serializable by default json module."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Type {type(obj)} not serializable")


def _dumps(obj):
    return json.dumps(obj, default=_json_serial)


def _require_auth(fn):
    """Decorator: validates the Authorization: Bearer <api_key> header."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        config = request.env['mcp.config'].sudo().get_config()
        if not config.active:
            return Response(
                _dumps({"error": "MCP server is disabled"}),
                status=503, content_type='application/json'
            )
        auth_header = request.httprequest.headers.get('Authorization', '')
        token = auth_header.removeprefix('Bearer ').strip()
        if not token or token != config.api_key:
            return Response(
                _dumps({"error": "Unauthorized"}),
                status=401, content_type='application/json'
            )
        return fn(*args, **kwargs)
    return wrapper


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "name": "search_partners",
        "description": "Search for partners (customers/vendors) in Odoo by name, email or VAT.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Name, email or partial text to search"},
                "is_customer": {"type": "boolean", "description": "Filter only customers"},
                "is_supplier": {"type": "boolean", "description": "Filter only vendors"},
                "limit": {"type": "integer", "description": "Max results (default 20)"},
            },
            "required": [],
        },
    },
    {
        "name": "get_invoices",
        "description": "Retrieve invoices or vendor bills with optional filters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "enum": ["draft", "posted", "cancel"],
                    "description": "Invoice state filter",
                },
                "move_type": {
                    "type": "string",
                    "enum": ["out_invoice", "in_invoice", "out_refund", "in_refund"],
                    "description": "Invoice type",
                },
                "partner_name": {"type": "string", "description": "Filter by partner name"},
                "limit": {"type": "integer", "description": "Max results (default 20)"},
            },
            "required": [],
        },
    },
    {
        "name": "get_products",
        "description": "Search products by name or internal reference.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Product name or reference"},
                "limit": {"type": "integer", "description": "Max results (default 20)"},
            },
            "required": [],
        },
    },
    {
        "name": "get_sale_orders",
        "description": "Retrieve sales orders with optional filters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "enum": ["draft", "sent", "sale", "done", "cancel"],
                    "description": "Sales order state",
                },
                "partner_name": {"type": "string", "description": "Filter by customer name"},
                "limit": {"type": "integer", "description": "Max results (default 20)"},
            },
            "required": [],
        },
    },
    {
        "name": "get_stock",
        "description": "Check current stock quantities for a product.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product_name": {"type": "string", "description": "Product name or reference"},
                "location": {"type": "string", "description": "Optional warehouse/location name"},
            },
            "required": ["product_name"],
        },
    },
    {
        "name": "create_partner",
        "description": "Create a new partner (customer or vendor) in Odoo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Partner name"},
                "email": {"type": "string", "description": "Email address"},
                "phone": {"type": "string", "description": "Phone number"},
                "is_customer": {"type": "boolean", "description": "Mark as customer"},
                "is_supplier": {"type": "boolean", "description": "Mark as vendor"},
                "vat": {"type": "string", "description": "Tax ID / VAT number"},
                "street": {"type": "string"},
                "city": {"type": "string"},
                "country_code": {"type": "string", "description": "ISO country code, e.g. AR"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "run_odoo_search",
        "description": "Low-level Odoo search: specify model, domain, fields and limit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string", "description": "Odoo model name, e.g. res.partner"},
                "domain": {
                    "type": "array",
                    "description": "Odoo domain list, e.g. [['active','=',true]]",
                    "items": {},
                },
                "fields": {
                    "type": "array",
                    "description": "List of field names to return",
                    "items": {"type": "string"},
                },
                "limit": {"type": "integer", "description": "Max records"},
            },
            "required": ["model"],
        },
    },
]


# ---------------------------------------------------------------------------
# Tool execution
# ---------------------------------------------------------------------------

class McpToolExecutor:

    def __init__(self, env, max_records=50):
        self.env = env
        self.max_records = max_records

    def execute(self, tool_name, arguments):
        handler = getattr(self, f'_tool_{tool_name}', None)
        if not handler:
            return {"error": f"Unknown tool: {tool_name}"}
        try:
            return handler(arguments or {})
        except Exception as e:
            _logger.exception("MCP tool %s error", tool_name)
            return {"error": str(e), "traceback": traceback.format_exc()}

    def _limit(self, args, default=20):
        return min(int(args.get('limit', default)), self.max_records)

    # --- Partners ---
    def _tool_search_partners(self, args):
        domain = []
        if args.get('query'):
            q = args['query']
            domain = ['|', '|',
                      ['name', 'ilike', q],
                      ['email', 'ilike', q],
                      ['vat', 'ilike', q]]
        if args.get('is_customer'):
            domain += [['customer_rank', '>', 0]]
        if args.get('is_supplier'):
            domain += [['supplier_rank', '>', 0]]
        partners = self.env['res.partner'].search(domain, limit=self._limit(args))
        return [
            {
                'id': p.id,
                'name': p.name,
                'email': p.email,
                'phone': p.phone,
                'vat': p.vat,
                'city': p.city,
                'country': p.country_id.name,
                'customer_rank': p.customer_rank,
                'supplier_rank': p.supplier_rank,
            }
            for p in partners
        ]

    # --- Invoices ---
    def _tool_get_invoices(self, args):
        domain = [['move_type', 'in', ['out_invoice', 'in_invoice', 'out_refund', 'in_refund']]]
        if args.get('state'):
            domain.append(['state', '=', args['state']])
        if args.get('move_type'):
            domain = [d for d in domain if not (isinstance(d, list) and d[0] == 'move_type')]
            domain.append(['move_type', '=', args['move_type']])
        if args.get('partner_name'):
            domain.append(['partner_id.name', 'ilike', args['partner_name']])
        moves = self.env['account.move'].search(domain, limit=self._limit(args), order='invoice_date desc')
        return [
            {
                'id': m.id,
                'name': m.name,
                'partner': m.partner_id.name,
                'date': m.invoice_date,
                'due_date': m.invoice_date_due,
                'state': m.state,
                'move_type': m.move_type,
                'amount_total': m.amount_total,
                'amount_residual': m.amount_residual,
                'currency': m.currency_id.name,
            }
            for m in moves
        ]

    # --- Products ---
    def _tool_get_products(self, args):
        domain = []
        if args.get('query'):
            q = args['query']
            domain = ['|', ['name', 'ilike', q], ['default_code', 'ilike', q]]
        products = self.env['product.template'].search(domain, limit=self._limit(args))
        return [
            {
                'id': p.id,
                'name': p.name,
                'default_code': p.default_code,
                'type': p.type,
                'list_price': p.list_price,
                'standard_price': p.standard_price,
                'uom': p.uom_id.name,
                'active': p.active,
            }
            for p in products
        ]

    # --- Sales Orders ---
    def _tool_get_sale_orders(self, args):
        domain = []
        if args.get('state'):
            domain.append(['state', '=', args['state']])
        if args.get('partner_name'):
            domain.append(['partner_id.name', 'ilike', args['partner_name']])
        orders = self.env['sale.order'].search(domain, limit=self._limit(args), order='date_order desc')
        return [
            {
                'id': o.id,
                'name': o.name,
                'partner': o.partner_id.name,
                'date_order': o.date_order,
                'state': o.state,
                'amount_total': o.amount_total,
                'currency': o.currency_id.name,
                'lines_count': len(o.order_line),
            }
            for o in orders
        ]

    # --- Stock ---
    def _tool_get_stock(self, args):
        domain = [
            ['product_id.name', 'ilike', args['product_name']],
            ['location_id.usage', '=', 'internal'],
        ]
        if args.get('location'):
            domain.append(['location_id.name', 'ilike', args['location']])
        quants = self.env['stock.quant'].search(domain, limit=self.max_records)
        return [
            {
                'product': q.product_id.name,
                'location': q.location_id.complete_name,
                'quantity': q.quantity,
                'reserved': q.reserved_quantity,
                'available': q.quantity - q.reserved_quantity,
                'uom': q.product_uom_id.name,
            }
            for q in quants
        ]

    # --- Create Partner ---
    def _tool_create_partner(self, args):
        vals = {
            'name': args['name'],
            'email': args.get('email'),
            'phone': args.get('phone'),
            'vat': args.get('vat'),
            'street': args.get('street'),
            'city': args.get('city'),
            'customer_rank': 1 if args.get('is_customer') else 0,
            'supplier_rank': 1 if args.get('is_supplier') else 0,
        }
        if args.get('country_code'):
            country = self.env['res.country'].search([['code', '=', args['country_code'].upper()]], limit=1)
            if country:
                vals['country_id'] = country.id
        partner = self.env['res.partner'].create(vals)
        return {'id': partner.id, 'name': partner.name, 'message': 'Partner created successfully'}

    # --- Low-level search ---
    def _tool_run_odoo_search(self, args):
        model_name = args['model']
        config = self.env['mcp.config'].get_config()
        allowed = [m.strip() for m in (config.allowed_models or '').split(',')]
        if model_name not in allowed:
            return {"error": f"Model '{model_name}' is not in the allowed list: {allowed}"}
        domain = args.get('domain', [])
        fields = args.get('fields', [])
        limit = self._limit(args, default=20)
        records = self.env[model_name].search_read(domain, fields or None, limit=limit)
        return records


# ---------------------------------------------------------------------------
# MCP Protocol helpers
# ---------------------------------------------------------------------------

def _mcp_response(id_, result):
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _mcp_error(id_, code, message):
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _server_info():
    return {
        "name": "odoo-mcp-server",
        "version": "1.0.0",
    }


def _capabilities():
    return {
        "tools": {"listChanged": False},
    }


# ---------------------------------------------------------------------------
# Controller
# ---------------------------------------------------------------------------

class McpController(http.Controller):

    # --- Health check (no auth) ---
    @http.route('/mcp/health', type='http', auth='none', methods=['GET'], csrf=False)
    def health(self, **kwargs):
        return Response(
            _dumps({"status": "ok", "service": "odoo-mcp-server"}),
            content_type='application/json'
        )

    # --- SSE endpoint (GET /mcp) ---
    @http.route('/mcp', type='http', auth='none', methods=['GET'], csrf=False)
    @_require_auth
    def mcp_sse(self, **kwargs):
        """
        Returns an SSE stream with the MCP endpoint URL so clients know
        where to POST messages.
        """
        base_url = request.httprequest.host_url.rstrip('/')
        endpoint_url = f"{base_url}/mcp"

        def generate():
            yield f"event: endpoint\ndata: {endpoint_url}\n\n"

        return Response(
            generate(),
            content_type='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',
                'Connection': 'keep-alive',
            }
        )

    # --- JSON-RPC message handler (POST /mcp) ---
    @http.route('/mcp', type='http', auth='none', methods=['POST'], csrf=False)
    @_require_auth
    def mcp_post(self, **kwargs):
        try:
            body = request.httprequest.get_data(as_text=True)
            msg = json.loads(body)
        except Exception:
            return Response(
                _dumps(_mcp_error(None, -32700, "Parse error")),
                status=400, content_type='application/json'
            )

        method = msg.get('method', '')
        id_ = msg.get('id')
        params = msg.get('params', {})

        try:
            result = self._dispatch(method, params)
            return Response(_dumps(_mcp_response(id_, result)), content_type='application/json')
        except NotImplementedError:
            return Response(
                _dumps(_mcp_error(id_, -32601, f"Method not found: {method}")),
                status=200, content_type='application/json'
            )
        except Exception as e:
            _logger.exception("MCP dispatch error for method %s", method)
            return Response(
                _dumps(_mcp_error(id_, -32603, str(e))),
                status=200, content_type='application/json'
            )

    def _dispatch(self, method, params):
        env = request.env(su=True)
        config = env['mcp.config'].get_config()
        executor = McpToolExecutor(env, max_records=config.max_records)

        # --- MCP lifecycle ---
        if method == 'initialize':
            return {
                "protocolVersion": "2024-11-05",
                "serverInfo": _server_info(),
                "capabilities": _capabilities(),
            }

        if method == 'notifications/initialized':
            return {}  # ack

        if method == 'ping':
            return {}

        # --- Tool discovery ---
        if method == 'tools/list':
            return {"tools": TOOLS}

        # --- Tool execution ---
        if method == 'tools/call':
            tool_name = params.get('name')
            arguments = params.get('arguments', {})
            result = executor.execute(tool_name, arguments)
            is_error = isinstance(result, dict) and 'error' in result
            return {
                "content": [
                    {
                        "type": "text",
                        "text": _dumps(result),
                    }
                ],
                "isError": is_error,
            }

        # --- Resources (stub) ---
        if method == 'resources/list':
            return {"resources": []}

        # --- Prompts (stub) ---
        if method == 'prompts/list':
            return {"prompts": []}

        raise NotImplementedError(method)
