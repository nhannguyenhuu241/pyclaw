"""Pydantic models matching Go store types.

Field names match Go JSON tags (snake_case). Optional fields use None to match
Go's *string / *time.Time nullable pointers.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AgentData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    agent_key: str = ""
    display_name: str = ""
    frontmatter: Optional[str] = None
    owner_id: str = ""
    provider: str = ""
    model: str = ""
    context_window: int = 200000
    max_tool_iterations: int = 20
    workspace: str = "."
    restrict_to_workspace: bool = True
    tools_config: Optional[Any] = None
    sandbox_config: Optional[Any] = None
    subagents_config: Optional[Any] = None
    memory_config: Optional[Any] = None
    compaction_config: Optional[Any] = None
    context_pruning: Optional[Any] = None
    other_config: Optional[Any] = None
    agent_type: str = "open"
    is_default: bool = False
    status: str = "active"
    budget_monthly_cents: int = 0
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class SessionData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    session_key: str = ""
    agent_id: Optional[UUID] = None
    user_id: Optional[str] = None
    messages: Optional[Any] = None
    summary: Optional[str] = None
    model: Optional[str] = None
    provider: Optional[str] = None
    channel: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    compaction_count: int = 0
    memory_flush_compaction_count: int = 0
    memory_flush_at: int = 0
    label: Optional[str] = None
    spawned_by: Optional[str] = None
    spawn_depth: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class SkillData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    name: str = ""
    slug: str = ""
    description: Optional[str] = None
    owner_id: str = ""
    visibility: str = "private"
    version: int = 1
    status: str = "active"
    frontmatter: Optional[Any] = None
    file_path: str = ""
    file_size: int = 0
    file_hash: Optional[str] = None
    tags: Optional[list[str]] = None
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class APIKeyData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    name: str = ""
    prefix: str = ""
    key_hash: str = ""
    scopes: list[str] = Field(default_factory=list)
    owner_id: Optional[str] = None
    tenant_id: Optional[UUID] = None
    expires_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None
    revoked: bool = False
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ── New models for Phase 7 ──────────────────────────────────────────────────

class LLMProviderData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    name: str = ""
    display_name: str = ""
    provider_type: str = ""
    api_base: str = ""
    api_key: str = ""       # decrypted value (never stored plain)
    enabled: bool = True
    settings: Optional[Any] = None
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ChannelInstanceData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    name: str = ""
    display_name: str = ""
    channel_type: str = ""
    agent_id: Optional[UUID] = None
    credentials: Optional[Any] = None  # dict, decrypted
    config: Optional[Any] = None
    enabled: bool = True
    created_by: str = ""
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class TenantData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    name: str = ""
    slug: str = ""
    status: str = "active"
    settings: Optional[Any] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class TenantUserData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    tenant_id: Optional[UUID] = None
    user_id: str = ""
    display_name: Optional[str] = None
    role: str = "viewer"
    metadata: Optional[Any] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ContactData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    sender_id: str = ""
    channel_type: str = ""
    username: str = ""
    display_name: str = ""
    metadata: Optional[Any] = None
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PairingRequestData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    code: str = ""
    sender_id: str = ""
    channel: str = ""
    chat_id: str = ""
    account_id: str = ""
    metadata: Optional[dict] = None
    expires_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class PairedDeviceData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    sender_id: str = ""
    channel: str = ""
    chat_id: str = ""
    paired_by: str = ""
    metadata: Optional[dict] = None
    expires_at: Optional[datetime] = None
    paired_at: Optional[datetime] = None


class PendingMessageData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    channel_name: str = ""
    history_key: str = ""
    sender: str = ""
    sender_id: str = ""
    body: str = ""
    platform_msg_id: str = ""
    is_summary: bool = False
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class AgentLinkData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    source_agent_id: Optional[UUID] = None
    target_agent_id: Optional[UUID] = None
    direction: str = "outbound"    # outbound | inbound | bidirectional
    team_id: Optional[UUID] = None
    description: str = ""
    max_concurrent: int = 1
    settings: Optional[Any] = None
    status: str = "active"
    created_by: str = ""
    # Joined fields (not in DB)
    source_agent_key: str = ""
    target_agent_key: str = ""
    target_display_name: str = ""
    target_description: str = ""
    team_name: str = ""
    target_is_team_lead: bool = False
    target_team_name: str = ""
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ActivityLogData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    actor_type: str = ""
    actor_id: str = ""
    action: str = ""
    entity_type: str = ""
    entity_id: str = ""
    details: Optional[Any] = None
    ip_address: str = ""
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None


class HeartbeatData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    agent_id: Optional[UUID] = None
    enabled: bool = True
    interval_sec: int = 3600
    prompt: str = ""
    provider_id: Optional[UUID] = None
    model: str = ""
    isolated_session: bool = False
    light_context: bool = False
    ack_max_chars: int = 0
    max_retries: int = 0
    active_hours_start: int = 0
    active_hours_end: int = 24
    timezone: str = "UTC"
    channel: str = ""
    chat_id: str = ""
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_status: str = ""
    last_error: str = ""
    run_count: int = 0
    suppress_count: int = 0
    metadata: Optional[Any] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class MCPServerData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    name: str = ""
    display_name: str = ""
    transport: str = "stdio"   # stdio | http | sse
    command: Optional[list[str]] = None
    url: str = ""
    env: Optional[dict] = None
    headers: Optional[dict] = None
    enabled: bool = True
    owner_id: str = ""
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ConfigSecretData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    key: str = ""
    value: str = ""     # decrypted
    description: str = ""
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ConfigPermissionData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    subject: str = ""   # user_id or role
    action: str = ""    # read | write | admin
    resource: str = ""  # config key pattern
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None


class UsageSnapshotData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    bucket_hour: Optional[datetime] = None
    agent_id: Optional[UUID] = None
    provider: str = ""
    model: str = ""
    channel: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_create_tokens: int = 0
    thinking_tokens: int = 0
    total_cost: float = 0.0
    request_count: int = 0
    llm_call_count: int = 0
    tool_call_count: int = 0
    error_count: int = 0
    unique_users: int = 0
    avg_duration_ms: float = 0.0
    memory_docs: int = 0
    memory_chunks: int = 0
    kg_entities: int = 0
    kg_relations: int = 0
    tenant_id: Optional[UUID] = None


class TraceData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    session_key: str = ""
    agent_id: Optional[UUID] = None
    run_id: str = ""
    provider: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_create_tokens: int = 0
    thinking_tokens: int = 0
    cost: float = 0.0
    duration_ms: int = 0
    error: str = ""
    metadata: Optional[Any] = None
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None


class BuiltinToolData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    tool_name: str = ""
    display_name: str = ""
    description: str = ""
    enabled: bool = True
    config: Optional[Any] = None
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class SecureCLIData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    agent_id: Optional[UUID] = None
    state: str = ""
    metadata: Optional[Any] = None
    tenant_id: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class TenantConfigData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    tenant_id: Optional[UUID] = None
    config_key: str = ""
    config_value: Optional[Any] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class TeamData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    name: str = ""
    description: str = ""
    lead_agent_id: Optional[UUID] = None
    status: str = "active"
    settings: Optional[Any] = None
    tenant_id: Optional[UUID] = None
    created_by: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class TeamTaskData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[UUID] = None
    team_id: Optional[UUID] = None
    title: str = ""
    description: str = ""
    status: str = "pending"   # pending|active|blocked|completed|failed|cancelled
    priority: int = 0
    assigned_agent_id: Optional[UUID] = None
    parent_task_id: Optional[UUID] = None
    blocker_task_ids: Optional[list[UUID]] = None
    result: Optional[str] = None
    error: Optional[str] = None
    metadata: Optional[Any] = None
    tenant_id: Optional[UUID] = None
    created_by: str = ""
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
