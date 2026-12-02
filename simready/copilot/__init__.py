"""SimReady LLM Copilot — tool-orchestrated FEA pre-processing assistant.

Path C wk-1 scaffolding.
"""

from simready.copilot.agent import CopilotAgent, AgentResponse
from simready.copilot.tools import TOOL_SCHEMAS, dispatch_tool

__all__ = [
    "CopilotAgent",
    "AgentResponse",
    "TOOL_SCHEMAS",
    "dispatch_tool",
]
