# -*- coding: utf-8 -*-
from . import models
from . import controllers


def post_init_hook(env):
    """Ensure the MCP config singleton with API key is created right after install."""
    env['mcp.config']._ensure_singleton()


def post_init_hook(env):
    """Ensure the MCP config singleton is created with an API key on install."""
    env['mcp.config']._ensure_singleton()
