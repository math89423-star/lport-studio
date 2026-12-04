# backend/app/models/agent_contracts.py
from pydantic import BaseModel, Field, field_validator
from typing import Dict, List, Optional, Any
import re

class NodeModification(BaseModel):
    """节点参数修改契约"""
    node_id: str
    inputs: Dict[str, Any]

class WorkflowMutations(BaseModel):
    """架构师 Agent 的拓扑变异契约"""
    add_nodes: List[Dict[str, Any]] = Field(default_factory=list)
    remove_nodes: List[str] = Field(default_factory=list)
    modify_inputs: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    add_edges: List[Dict[str, Any]] = Field(default_factory=list)
    remove_edges: List[str] = Field(default_factory=list)
    set_breakpoints: List[str] = Field(default_factory=list)
    clear_breakpoints: List[str] = Field(default_factory=list)
    set_gpu: Optional[str] = None

    @field_validator('remove_nodes')
    def prevent_mass_deletion(cls, v):
        if len(v) > 10:
            raise ValueError("物理熔断: 拒绝一次性删除超过 10 个节点，怀疑 Agent 发生幻觉。")
        return v

class HealerAction(BaseModel):
    """修复专家 Agent 的动作契约"""
    diagnosis: str = Field(description="故障原因诊断")
    action_type: str = Field(pattern="^(modify_workflow|switch_gpu|abort)$", description="必须是允许的动作类型")
    mutations: Optional[WorkflowMutations] = None
    retry_suggestion: bool = True

class AgentResponseGateway(BaseModel):
    """Agent 通信总线网关契约"""
    reply: str
    suggested_prompts: Optional[Dict[str, str]] = None
    suggested_params: Optional[Dict[str, Any]] = None
    workflow_mutations: Optional[WorkflowMutations] = None
    healing_action: Optional[HealerAction] = None
    confidence: float = Field(ge=0.0, le=1.0)
    auto_execute: bool = False