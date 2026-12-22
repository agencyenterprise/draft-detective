from fastmcp import FastMCP
from mcp.types import Icon

from lib.api.mcp.auth import create_mcp_auth
from lib.api.mcp.usage import ToolCallRecorder
from lib.config.env import config as env_config

mcp_auth = create_mcp_auth()
mcp = FastMCP(
    "Draft Detective",
    auth=mcp_auth,
    website_url=env_config.FRONTEND_URL,
    icons=[Icon(src=env_config.FRONTEND_URL + "/icon.svg")],
    middleware=[ToolCallRecorder()],
)
