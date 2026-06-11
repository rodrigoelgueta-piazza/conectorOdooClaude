# -*- coding: utf-8 -*-
import secrets
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class McpConfig(models.Model):
    """
    Persistent singleton that stores MCP server configuration.
    Accessible from Settings > MCP Server > Configuration.
    """
    _name = 'mcp.config'
    _description = 'MCP Server Configuration'

    name = fields.Char(default='MCP Configuration', required=True)
    active = fields.Boolean(default=True, string='Enable MCP Server')
    api_key = fields.Char(
        string='API Key',
        help='Secret key that MCP clients must send in the Authorization header.',
        copy=False,
        readonly=False,
    )
    allowed_models = fields.Char(
        string='Allowed Models (comma-separated)',
        default='res.partner,account.move,product.template,sale.order,stock.quant',
        help='Odoo models that MCP tools can access.',
    )
    max_records = fields.Integer(
        string='Max Records per Query',
        default=50,
        help='Safety limit on records returned by any single tool call.',
    )

    @api.model
    def _auto_init(self):
        """Called by Odoo when the module is installed/updated. Seeds the singleton."""
        res = super()._auto_init()
        self._ensure_singleton()
        return res

    @api.model
    def _ensure_singleton(self):
        """Create the singleton record with a fresh API key if it doesn't exist yet."""
        # Use sudo to bypass any permission issues during install
        existing = self.sudo().search([], limit=1)
        if not existing:
            try:
                self.sudo().create({
                    'name': 'MCP Configuration',
                    'api_key': secrets.token_urlsafe(32),
                    'active': True,
                })
                _logger.info("MCP Server: singleton configuration created with new API key.")
            except Exception as e:
                _logger.warning("MCP Server: could not auto-create config: %s", e)

    @api.model
    def get_config(self):
        """Return the singleton config, creating it if absent."""
        config = self.sudo().search([], limit=1)
        if not config:
            self._ensure_singleton()
            config = self.sudo().search([], limit=1)
        return config

    def action_regenerate_key(self):
        self.ensure_one()
        self.api_key = secrets.token_urlsafe(32)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'API Key Regenerated',
                'message': 'New API key generated. Update your MCP client configuration.',
                'type': 'success',
                'sticky': True,
            },
        }
