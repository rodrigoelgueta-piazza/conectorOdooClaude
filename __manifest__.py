# -*- coding: utf-8 -*-
{
    'name': 'MCP Server for Claude AI',
    'version': '17.0.1.0.0',
    'category': 'Technical',
    'summary': 'Exposes an MCP-compatible HTTP server to connect Odoo with Claude AI',
    'description': """
        This module implements a Model Context Protocol (MCP) server inside Odoo 17.
        It allows Claude AI (and other MCP-compatible clients) to interact with
        Odoo data through a standardized tool-calling interface.

        Features:
        - MCP-compliant /mcp endpoint (SSE + JSON-RPC)
        - API Key authentication
        - Built-in tools: partners, invoices, products, sales orders, stock
        - Configurable from Settings
    """,
    'author': 'Custom',
    'depends': ['base', 'account', 'sale', 'stock', 'product'],
    'data': [
        'security/ir.model.access.csv',
        'views/mcp_config_views.xml',
        'data/mcp_config_data.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
    'post_init_hook': 'post_init_hook',
}
