"""Agent 编排请求 schema。"""
from pydantic import BaseModel, Field


class AgentRunRequest(BaseModel):
    intent: str
    context: dict = Field(default_factory=dict)


class ResumeRequest(BaseModel):
    value: dict


class ApproveRequest(BaseModel):
    approved: bool
    note: str = ""
