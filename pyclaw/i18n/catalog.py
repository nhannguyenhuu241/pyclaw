"""i18n catalog — load messages from locale files.

Mirrors Go's internal/i18n/i18n.go + catalog_*.go.
T(locale, key, *args) returns the formatted message string.
Falls back to English if locale not found.
Falls back to key if message not found.
"""
from __future__ import annotations

_catalogs: dict[str, dict[str, str]] = {}


def register(locale: str, messages: dict[str, str]) -> None:
    _catalogs.setdefault(locale, {}).update(messages)


def get_catalog(locale: str) -> dict[str, str]:
    return _catalogs.get(locale, _catalogs.get("en", {}))


def T(locale: str, key: str, *args: object) -> str:
    """Translate key for locale with optional format args."""
    catalog = _catalogs.get(locale) or _catalogs.get("en", {})
    template = catalog.get(key, key)
    if args:
        try:
            return template % args
        except (TypeError, ValueError):
            return f"{template} {' '.join(str(a) for a in args)}"
    return template


# ── Keys ──────────────────────────────────────────────────────────────────────

# Common validation
MSG_REQUIRED = "error.required"
MSG_INVALID_ID = "error.invalid_id"
MSG_NOT_FOUND = "error.not_found"
MSG_ALREADY_EXISTS = "error.already_exists"
MSG_INVALID_REQUEST = "error.invalid_request"
MSG_INVALID_JSON = "error.invalid_json"
MSG_UNAUTHORIZED = "error.unauthorized"
MSG_PERMISSION_DENIED = "error.permission_denied"
MSG_INTERNAL_ERROR = "error.internal"
MSG_INVALID_SLUG = "error.invalid_slug"
MSG_FAILED_TO_LIST = "error.failed_to_list"
MSG_FAILED_TO_CREATE = "error.failed_to_create"
MSG_FAILED_TO_UPDATE = "error.failed_to_update"
MSG_FAILED_TO_DELETE = "error.failed_to_delete"
MSG_FAILED_TO_SAVE = "error.failed_to_save"
MSG_INVALID_UPDATES = "error.invalid_updates"

# Agent
MSG_AGENT_NOT_FOUND = "error.agent_not_found"
MSG_CANNOT_DELETE_DEFAULT = "error.cannot_delete_default"
MSG_USER_CTX_REQUIRED = "error.user_ctx_required"

# Chat
MSG_RATE_LIMIT = "error.rate_limit"
MSG_NO_USER_MESSAGE = "error.no_user_message"
MSG_USER_ID_REQUIRED = "error.user_id_required"
MSG_MSG_REQUIRED = "error.message_required"

# Channel
MSG_INVALID_CHANNEL_TYPE = "error.invalid_channel_type"
MSG_INSTANCE_NOT_FOUND = "error.instance_not_found"

# Cron
MSG_JOB_NOT_FOUND = "error.job_not_found"
MSG_INVALID_CRON_EXPR = "error.invalid_cron_expr"

# Config
MSG_CONFIG_HASH_MISMATCH = "error.config_hash_mismatch"

# Exec approval
MSG_EXEC_APPROVAL_DISABLED = "error.exec_approval_disabled"

# Pairing
MSG_SENDER_CHANNEL_REQUIRED = "error.sender_channel_required"
MSG_CODE_REQUIRED = "error.code_required"
MSG_SENDER_ID_REQUIRED = "error.sender_id_required"

# HTTP API
MSG_INVALID_AUTH = "error.invalid_auth"
MSG_MSGS_REQUIRED = "error.messages_required"
MSG_USER_ID_HEADER = "error.user_id_header"
MSG_FILE_TOO_LARGE = "error.file_too_large"
MSG_MISSING_FILE_FIELD = "error.missing_file_field"
MSG_INVALID_FILENAME = "error.invalid_filename"
MSG_METHOD_NOT_ALLOWED = "error.method_not_allowed"
MSG_OWNER_ONLY = "error.owner_only"
MSG_NO_ACCESS = "error.no_access"
MSG_INVALID_PATH = "error.invalid_path"

# Scheduler
MSG_QUEUE_FULL = "error.queue_full"
MSG_SHUTTING_DOWN = "error.shutting_down"

# Provider
MSG_PROVIDER_REQ_FAILED = "error.provider_request_failed"

# Misc
MSG_UNKNOWN_METHOD = "error.unknown_method"
MSG_NOT_IMPLEMENTED = "error.not_implemented"

# Agent links
MSG_INVALID_DIRECTION = "error.invalid_direction"
MSG_SOURCE_TARGET_SAME = "error.source_target_same"
MSG_NO_UPDATES = "error.no_updates_provided"
MSG_INVALID_LINK_STATUS = "error.invalid_link_status"

# Teams
MSG_AGENT_IS_TEAM_LEAD = "error.agent_is_team_lead"
MSG_CANNOT_REMOVE_TEAM_LEAD = "error.cannot_remove_team_lead"

# Status messages (channel-facing)
MSG_STATUS_WORKING = "status.working"
MSG_STATUS_CANCELLED = "status.cancelled"
MSG_INJECTED_ACK = "status.injected_ack"

# KG
MSG_ENTITY_ID_REQUIRED = "error.entity_id_required"
MSG_ENTITY_FIELDS_REQUIRED = "error.entity_fields_required"
MSG_TEXT_REQUIRED = "error.text_required"

# Tenants
MSG_INVALID_ROLE = "error.invalid_role"

# Contacts
MSG_CONTACT_IDS_REQUIRED = "error.contact_ids_required"
MSG_MERGE_TARGET_REQUIRED = "error.merge_target_required"
MSG_TENANT_SCOPE_REQUIRED = "error.tenant_scope_required"

# File/Storage
MSG_FILE_NOT_FOUND = "error.file_not_found"
MSG_FAILED_TO_READ_FILE = "error.failed_to_read_file"
MSG_INVALID_VERSION = "error.invalid_version"

# OAuth
MSG_NO_PENDING_OAUTH = "error.no_pending_oauth"
MSG_FAILED_TO_SAVE_TOKEN = "error.failed_to_save_token"

# Skills
MSG_SKILLS_UPDATE_NOT_SUPPORTED = "error.skills_update_not_supported"
MSG_CANNOT_RESOLVE_SKILL_ID = "error.cannot_resolve_skill_id"

# HTTP API (additional)
MSG_STREAMING_NOT_SUPPORTED = "error.streaming_not_supported"
MSG_CHANNEL_KEY_REQUIRED = "error.channel_key_required"
MSG_ALREADY_SUMMONING = "error.already_summoning"
MSG_SUMMONING_UNAVAILABLE = "error.summoning_unavailable"
MSG_NO_DESCRIPTION = "error.no_description"

# Agent links (additional)
MSG_LINKS_NOT_CONFIGURED = "error.links_not_configured"
MSG_CANNOT_DELEGATE_OPEN = "error.cannot_delegate_open"

# Teams (additional)
MSG_TEAMS_NOT_CONFIGURED = "error.teams_not_configured"

# Channels
MSG_CANNOT_DELETE_DEFAULT_INST = "error.cannot_delete_default_inst"

# Logs
MSG_INVALID_LOG_ACTION = "error.invalid_log_action"

# Config (additional)
MSG_RAW_CONFIG_REQUIRED = "error.raw_config_required"
MSG_RAW_PATCH_REQUIRED = "error.raw_patch_required"

# Storage (additional)
MSG_CANNOT_DELETE_SKILLS_DIR = "error.cannot_delete_skills_dir"
MSG_VERSION_NOT_FOUND = "error.version_not_found"
MSG_FAILED_TO_DELETE_FILE = "error.failed_to_delete_file"

# Status (additional)
MSG_STATUS_DETAILED = "status.detailed"
MSG_STATUS_PHASE_THINKING = "status.phase_thinking"
MSG_STATUS_PHASE_TOOL_EXEC = "status.phase_tool_exec"
MSG_STATUS_PHASE_TOOLS = "status.phase_tools"
MSG_STATUS_PHASE_COMPACT = "status.phase_compact"
MSG_STATUS_PHASE_DEFAULT = "status.phase_default"

# KG / Provider (additional)
MSG_PROVIDER_MODEL_REQUIRED = "error.provider_model_required"
MSG_INVALID_PROVIDER_OR_MODEL = "error.invalid_provider_or_model"

# Contact merge (additional)
MSG_TENANT_USER_NOT_FOUND = "error.tenant_user_not_found"
MSG_TENANT_MISMATCH = "error.tenant_mismatch"

# Tool description keys (core.tool.* — LLM-facing, English only)
MSG_TOOL_READ_FILE = "core.tool.read_file"
MSG_TOOL_WRITE_FILE = "core.tool.write_file"
MSG_TOOL_LIST_FILES = "core.tool.list_files"
MSG_TOOL_EDIT = "core.tool.edit"
MSG_TOOL_EXEC = "core.tool.exec"
MSG_TOOL_WEB_SEARCH = "core.tool.web_search"
MSG_TOOL_WEB_FETCH = "core.tool.web_fetch"
MSG_TOOL_MEMORY_SEARCH = "core.tool.memory_search"
MSG_TOOL_MEMORY_GET = "core.tool.memory_get"
MSG_TOOL_KG_SEARCH = "core.tool.knowledge_graph_search"
MSG_TOOL_READ_IMAGE = "core.tool.read_image"
MSG_TOOL_READ_DOCUMENT = "core.tool.read_document"
MSG_TOOL_CREATE_IMAGE = "core.tool.create_image"
MSG_TOOL_READ_AUDIO = "core.tool.read_audio"
MSG_TOOL_READ_VIDEO = "core.tool.read_video"
MSG_TOOL_CREATE_VIDEO = "core.tool.create_video"
MSG_TOOL_CREATE_AUDIO = "core.tool.create_audio"
MSG_TOOL_TTS = "core.tool.tts"
MSG_TOOL_BROWSER = "core.tool.browser"
MSG_TOOL_SESSIONS_LIST = "core.tool.sessions_list"
MSG_TOOL_SESSION_STATUS = "core.tool.session_status"
MSG_TOOL_SESSIONS_HISTORY = "core.tool.sessions_history"
MSG_TOOL_SESSIONS_SEND = "core.tool.sessions_send"
MSG_TOOL_MESSAGE = "core.tool.message"
MSG_TOOL_CRON = "core.tool.cron"
MSG_TOOL_SPAWN = "core.tool.spawn"
MSG_TOOL_SKILL_SEARCH = "core.tool.skill_search"
MSG_TOOL_USE_SKILL = "core.tool.use_skill"
MSG_TOOL_SKILL_MANAGE = "core.tool.skill_manage"
MSG_TOOL_PUBLISH_SKILL = "core.tool.publish_skill"
MSG_TOOL_TEAM_TASKS = "core.tool.team_tasks"

# Skill nudges (user-facing)
MSG_SKILL_NUDGE_POSTSCRIPT = "skill.nudge_postscript"
MSG_SKILL_NUDGE_70_PCT = "skill.nudge_70_pct"
MSG_SKILL_NUDGE_90_PCT = "skill.nudge_90_pct"


# ── English catalog ──────────────────────────────────────────────────────────

register("en", {
    MSG_REQUIRED: "%s is required",
    MSG_INVALID_ID: "invalid %s ID",
    MSG_NOT_FOUND: "%s not found: %s",
    MSG_ALREADY_EXISTS: "%s already exists: %s",
    MSG_INVALID_REQUEST: "invalid request: %s",
    MSG_INVALID_JSON: "invalid JSON",
    MSG_UNAUTHORIZED: "unauthorized",
    MSG_PERMISSION_DENIED: "permission denied: insufficient role for %s",
    MSG_INTERNAL_ERROR: "internal error: %s",
    MSG_INVALID_SLUG: "%s must be a valid slug (lowercase letters, numbers, hyphens only)",
    MSG_FAILED_TO_LIST: "failed to list %s",
    MSG_FAILED_TO_CREATE: "failed to create %s: %s",
    MSG_FAILED_TO_UPDATE: "failed to update %s: %s",
    MSG_FAILED_TO_DELETE: "failed to delete %s: %s",
    MSG_FAILED_TO_SAVE: "failed to save %s: %s",
    MSG_INVALID_UPDATES: "invalid updates",
    MSG_AGENT_NOT_FOUND: "agent not found: %s",
    MSG_CANNOT_DELETE_DEFAULT: "cannot delete the default agent",
    MSG_USER_CTX_REQUIRED: "user context required",
    MSG_RATE_LIMIT: "rate limit exceeded — please wait",
    MSG_NO_USER_MESSAGE: "no user message found",
    MSG_USER_ID_REQUIRED: "user_id is required",
    MSG_MSG_REQUIRED: "message is required",
    MSG_INVALID_CHANNEL_TYPE: "invalid channel_type",
    MSG_INSTANCE_NOT_FOUND: "instance not found",
    MSG_JOB_NOT_FOUND: "job not found",
    MSG_INVALID_CRON_EXPR: "invalid cron expression: %s",
    MSG_CONFIG_HASH_MISMATCH: "config has changed (hash mismatch)",
    MSG_EXEC_APPROVAL_DISABLED: "exec approval is not enabled",
    MSG_SENDER_CHANNEL_REQUIRED: "senderId and channel are required",
    MSG_CODE_REQUIRED: "code is required",
    MSG_SENDER_ID_REQUIRED: "sender_id is required",
    MSG_INVALID_AUTH: "invalid authentication",
    MSG_MSGS_REQUIRED: "messages is required",
    MSG_USER_ID_HEADER: "X-GoClaw-User-Id header is required",
    MSG_FILE_TOO_LARGE: "file too large or invalid multipart form",
    MSG_MISSING_FILE_FIELD: "missing 'file' field",
    MSG_INVALID_FILENAME: "invalid filename",
    MSG_METHOD_NOT_ALLOWED: "method not allowed",
    MSG_OWNER_ONLY: "only owner can %s",
    MSG_NO_ACCESS: "no access to this %s",
    MSG_INVALID_PATH: "invalid path",
    MSG_QUEUE_FULL: "session queue is full",
    MSG_SHUTTING_DOWN: "gateway is shutting down, please retry shortly",
    MSG_PROVIDER_REQ_FAILED: "%s: request failed: %s",
    MSG_UNKNOWN_METHOD: "unknown method: %s",
    MSG_NOT_IMPLEMENTED: "%s not yet implemented",
    MSG_INVALID_DIRECTION: "direction must be outbound, inbound, or bidirectional",
    MSG_SOURCE_TARGET_SAME: "source and target must be different agents",
    MSG_NO_UPDATES: "no updates provided",
    MSG_INVALID_LINK_STATUS: "status must be active or disabled",
    MSG_AGENT_IS_TEAM_LEAD: "agent is already the team lead",
    MSG_CANNOT_REMOVE_TEAM_LEAD: "cannot remove the team lead",
    MSG_STATUS_WORKING: "🔄 I'm working on your request... Please wait.",
    MSG_STATUS_CANCELLED: "✋ Cancelled. What would you like to do next?",
    MSG_INJECTED_ACK: "Got it, I'll incorporate that into what I'm working on.",
    MSG_ENTITY_ID_REQUIRED: "entity_id is required",
    MSG_ENTITY_FIELDS_REQUIRED: "external_id, name, and entity_type are required",
    MSG_TEXT_REQUIRED: "text is required",
    MSG_INVALID_ROLE: "invalid role: allowed values are owner, admin, operator, member, viewer",
    MSG_CONTACT_IDS_REQUIRED: "contact_ids is required",
    MSG_MERGE_TARGET_REQUIRED: "exactly one of tenant_user_id or create_user is required",
    MSG_TENANT_SCOPE_REQUIRED: "tenant scope is required for this operation",
    MSG_FILE_NOT_FOUND: "file not found",
    MSG_FAILED_TO_READ_FILE: "failed to read file",
    MSG_INVALID_VERSION: "invalid version",
    MSG_NO_PENDING_OAUTH: "no pending OAuth flow",
    MSG_FAILED_TO_SAVE_TOKEN: "failed to save token",
    MSG_SKILLS_UPDATE_NOT_SUPPORTED: "skills.update not supported for file-based skills",
    MSG_CANNOT_RESOLVE_SKILL_ID: "cannot resolve skill ID for file-based skill",
    # HTTP API additional
    MSG_STREAMING_NOT_SUPPORTED: "streaming not supported",
    MSG_CHANNEL_KEY_REQUIRED: "channel and key are required",
    MSG_ALREADY_SUMMONING: "agent is already being summoned",
    MSG_SUMMONING_UNAVAILABLE: "summoning not available",
    MSG_NO_DESCRIPTION: "agent has no description to resummon from",
    # Agent links
    MSG_LINKS_NOT_CONFIGURED: "agent links not configured",
    MSG_CANNOT_DELEGATE_OPEN: "cannot delegate to open agents — only predefined agents can be delegation targets",
    # Teams
    MSG_TEAMS_NOT_CONFIGURED: "teams not configured",
    # Channels
    MSG_CANNOT_DELETE_DEFAULT_INST: "cannot delete default channel instance",
    # Logs
    MSG_INVALID_LOG_ACTION: "action must be 'start' or 'stop'",
    # Config
    MSG_RAW_CONFIG_REQUIRED: "raw config is required",
    MSG_RAW_PATCH_REQUIRED: "raw patch is required",
    # Storage
    MSG_CANNOT_DELETE_SKILLS_DIR: "cannot delete skills directories",
    MSG_VERSION_NOT_FOUND: "version not found",
    MSG_FAILED_TO_DELETE_FILE: "failed to delete",
    # Status
    MSG_STATUS_DETAILED: "🔄 I'm currently working on your request...\n%s (iteration %d)\nRunning for: %s\n\nPlease wait — I'll respond when done.",
    MSG_STATUS_PHASE_THINKING: "Phase: Thinking...",
    MSG_STATUS_PHASE_TOOL_EXEC: "Phase: Running %s",
    MSG_STATUS_PHASE_TOOLS: "Phase: Executing tools...",
    MSG_STATUS_PHASE_COMPACT: "Phase: Compacting context...",
    MSG_STATUS_PHASE_DEFAULT: "Phase: Processing...",
    # KG / Provider
    MSG_PROVIDER_MODEL_REQUIRED: "provider and model are required",
    MSG_INVALID_PROVIDER_OR_MODEL: "invalid provider or model",
    # Contact merge
    MSG_TENANT_USER_NOT_FOUND: "tenant user not found",
    MSG_TENANT_MISMATCH: "tenant user does not belong to this tenant",
    # Tool descriptions (English for all locales — LLM consumption)
    MSG_TOOL_READ_FILE: "Read file contents from workspace",
    MSG_TOOL_WRITE_FILE: "Write content to a file in workspace",
    MSG_TOOL_LIST_FILES: "List files in workspace directory",
    MSG_TOOL_EDIT: "Edit a file by replacing exact text",
    MSG_TOOL_EXEC: "Execute shell commands in workspace",
    MSG_TOOL_WEB_SEARCH: "Search the web for information",
    MSG_TOOL_WEB_FETCH: "Fetch content from a URL",
    MSG_TOOL_MEMORY_SEARCH: "Search agent memory for relevant information",
    MSG_TOOL_MEMORY_GET: "Retrieve specific memory by path",
    MSG_TOOL_KG_SEARCH: "Search the knowledge graph for entities",
    MSG_TOOL_READ_IMAGE: "Describe or analyze an image",
    MSG_TOOL_READ_DOCUMENT: "Extract text from PDF, DOCX, or other documents",
    MSG_TOOL_CREATE_IMAGE: "Generate an image from a text description",
    MSG_TOOL_READ_AUDIO: "Transcribe speech from an audio file",
    MSG_TOOL_READ_VIDEO: "Describe or analyze video content",
    MSG_TOOL_CREATE_VIDEO: "Generate a short video from a description",
    MSG_TOOL_CREATE_AUDIO: "Generate speech from text via TTS",
    MSG_TOOL_TTS: "Convert text to speech audio",
    MSG_TOOL_BROWSER: "Automate browser actions",
    MSG_TOOL_SESSIONS_LIST: "List active sessions for this agent",
    MSG_TOOL_SESSION_STATUS: "Get status of a specific session",
    MSG_TOOL_SESSIONS_HISTORY: "Get recent messages from a session",
    MSG_TOOL_SESSIONS_SEND: "Send a message to another session",
    MSG_TOOL_MESSAGE: "Send a message to a channel",
    MSG_TOOL_CRON: "Manage scheduled tasks",
    MSG_TOOL_SPAWN: "Delegate task to another agent",
    MSG_TOOL_SKILL_SEARCH: "Search available skills",
    MSG_TOOL_USE_SKILL: "Execute a skill",
    MSG_TOOL_SKILL_MANAGE: "Manage skills (create/update/delete)",
    MSG_TOOL_PUBLISH_SKILL: "Publish a skill to the registry",
    MSG_TOOL_TEAM_TASKS: "Manage team tasks (create/claim/complete/cancel)",
    # Skill nudges
    MSG_SKILL_NUDGE_POSTSCRIPT: "\n\n---\n*Tip: This response can be saved as a reusable skill.*",
    MSG_SKILL_NUDGE_70_PCT: "You're 70% through this skill. Consider checkpointing your progress.",
    MSG_SKILL_NUDGE_90_PCT: "You're 90% through this skill. Consider saving your work as a skill version.",
})

# ── Vietnamese catalog ────────────────────────────────────────────────────────

register("vi", {
    MSG_REQUIRED: "%s là bắt buộc",
    MSG_INVALID_ID: "ID %s không hợp lệ",
    MSG_NOT_FOUND: "%s không tìm thấy: %s",
    MSG_ALREADY_EXISTS: "%s đã tồn tại: %s",
    MSG_INVALID_REQUEST: "yêu cầu không hợp lệ: %s",
    MSG_INVALID_JSON: "JSON không hợp lệ",
    MSG_UNAUTHORIZED: "không được phép",
    MSG_PERMISSION_DENIED: "từ chối quyền: vai trò không đủ cho %s",
    MSG_INTERNAL_ERROR: "lỗi nội bộ: %s",
    MSG_INVALID_SLUG: "%s phải là slug hợp lệ (chữ thường, số, dấu gạch ngang)",
    MSG_FAILED_TO_LIST: "không thể liệt kê %s",
    MSG_FAILED_TO_CREATE: "không thể tạo %s: %s",
    MSG_FAILED_TO_UPDATE: "không thể cập nhật %s: %s",
    MSG_FAILED_TO_DELETE: "không thể xóa %s: %s",
    MSG_FAILED_TO_SAVE: "không thể lưu %s: %s",
    MSG_INVALID_UPDATES: "cập nhật không hợp lệ",
    MSG_AGENT_NOT_FOUND: "không tìm thấy agent: %s",
    MSG_CANNOT_DELETE_DEFAULT: "không thể xóa agent mặc định",
    MSG_USER_CTX_REQUIRED: "yêu cầu ngữ cảnh người dùng",
    MSG_RATE_LIMIT: "vượt giới hạn tốc độ — vui lòng chờ",
    MSG_NO_USER_MESSAGE: "không tìm thấy tin nhắn người dùng",
    MSG_USER_ID_REQUIRED: "user_id là bắt buộc",
    MSG_MSG_REQUIRED: "tin nhắn là bắt buộc",
    MSG_INVALID_CHANNEL_TYPE: "loại kênh không hợp lệ",
    MSG_INSTANCE_NOT_FOUND: "không tìm thấy instance",
    MSG_JOB_NOT_FOUND: "không tìm thấy công việc",
    MSG_INVALID_CRON_EXPR: "biểu thức cron không hợp lệ: %s",
    MSG_CONFIG_HASH_MISMATCH: "cấu hình đã thay đổi (hash không khớp)",
    MSG_EXEC_APPROVAL_DISABLED: "phê duyệt thực thi không được bật",
    MSG_SENDER_CHANNEL_REQUIRED: "senderId và channel là bắt buộc",
    MSG_CODE_REQUIRED: "code là bắt buộc",
    MSG_INVALID_AUTH: "xác thực không hợp lệ",
    MSG_METHOD_NOT_ALLOWED: "phương thức không được phép",
    MSG_QUEUE_FULL: "hàng đợi phiên đã đầy",
    MSG_SHUTTING_DOWN: "cổng đang tắt, vui lòng thử lại sau",
    MSG_UNKNOWN_METHOD: "phương thức không xác định: %s",
    MSG_NOT_IMPLEMENTED: "%s chưa được triển khai",
    MSG_STATUS_WORKING: "🔄 Tôi đang xử lý yêu cầu của bạn... Vui lòng chờ.",
    MSG_STATUS_CANCELLED: "✋ Đã hủy. Bạn muốn làm gì tiếp theo?",
    MSG_FILE_NOT_FOUND: "không tìm thấy tệp",
    MSG_INVALID_VERSION: "phiên bản không hợp lệ",
    # Additional vi keys
    MSG_CANNOT_RESOLVE_SKILL_ID: "không thể xác định ID skill cho skill dựa trên file",
    MSG_STREAMING_NOT_SUPPORTED: "không hỗ trợ streaming",
    MSG_ALREADY_SUMMONING: "agent đang trong quá trình tái tạo",
    MSG_LINKS_NOT_CONFIGURED: "liên kết agent chưa được cấu hình",
    MSG_TEAMS_NOT_CONFIGURED: "nhóm chưa được cấu hình",
    MSG_CANNOT_DELETE_DEFAULT_INST: "không thể xóa channel instance mặc định",
    MSG_INVALID_LOG_ACTION: "hành động phải là 'start' hoặc 'stop'",
    MSG_RAW_CONFIG_REQUIRED: "raw config là bắt buộc",
    MSG_VERSION_NOT_FOUND: "không tìm thấy phiên bản",
    MSG_STATUS_DETAILED: "🔄 Tôi đang xử lý yêu cầu...\n%s (lần %d)\nĐã chạy: %s\n\nVui lòng chờ.",
    MSG_STATUS_PHASE_THINKING: "Pha: Đang suy nghĩ...",
    MSG_STATUS_PHASE_TOOL_EXEC: "Pha: Đang chạy %s",
    MSG_STATUS_PHASE_TOOLS: "Pha: Đang thực thi công cụ...",
    MSG_STATUS_PHASE_COMPACT: "Pha: Đang nén ngữ cảnh...",
    MSG_STATUS_PHASE_DEFAULT: "Pha: Đang xử lý...",
    MSG_TENANT_USER_NOT_FOUND: "không tìm thấy người dùng tenant",
    MSG_TENANT_MISMATCH: "người dùng tenant không thuộc tenant này",
    # Tool descriptions stay English in vi catalog too
    MSG_TOOL_READ_FILE: "Read file contents from workspace",
    MSG_TOOL_WRITE_FILE: "Write content to a file in workspace",
    MSG_TOOL_LIST_FILES: "List files in workspace directory",
    MSG_TOOL_EDIT: "Edit a file by replacing exact text",
    MSG_TOOL_EXEC: "Execute shell commands in workspace",
    MSG_TOOL_WEB_SEARCH: "Search the web for information",
    MSG_TOOL_WEB_FETCH: "Fetch content from a URL",
    MSG_TOOL_MEMORY_SEARCH: "Search agent memory for relevant information",
    MSG_TOOL_KG_SEARCH: "Search the knowledge graph for entities",
    MSG_TOOL_READ_IMAGE: "Describe or analyze an image",
    MSG_TOOL_READ_DOCUMENT: "Extract text from PDF, DOCX, or other documents",
    MSG_TOOL_CREATE_IMAGE: "Generate an image from a text description",
    MSG_TOOL_READ_AUDIO: "Transcribe speech from an audio file",
    MSG_TOOL_READ_VIDEO: "Describe or analyze video content",
    MSG_TOOL_CREATE_VIDEO: "Generate a short video from a description",
    MSG_TOOL_CREATE_AUDIO: "Generate speech from text via TTS",
    MSG_TOOL_TTS: "Convert text to speech audio",
    MSG_TOOL_SESSIONS_LIST: "List active sessions for this agent",
    MSG_TOOL_SESSION_STATUS: "Get status of a specific session",
    MSG_TOOL_SESSIONS_HISTORY: "Get recent messages from a session",
    MSG_TOOL_SESSIONS_SEND: "Send a message to another session",
    MSG_TOOL_MESSAGE: "Send a message to a channel",
    MSG_TOOL_CRON: "Manage scheduled tasks",
    MSG_TOOL_SPAWN: "Delegate task to another agent",
    MSG_TOOL_SKILL_SEARCH: "Search available skills",
    MSG_TOOL_TEAM_TASKS: "Manage team tasks (create/claim/complete/cancel)",
    MSG_SKILL_NUDGE_POSTSCRIPT: "\n\n---\n*Mẹo: Phản hồi này có thể lưu thành skill tái sử dụng.*",
    # Additional vi translations (completing 100% parity)
    MSG_AGENT_IS_TEAM_LEAD: "agent đã là trưởng nhóm",
    MSG_CANNOT_DELEGATE_OPEN: "không thể ủy quyền cho agent mở — chỉ agent được định nghĩa sẵn mới là đích ủy quyền",
    MSG_CANNOT_DELETE_SKILLS_DIR: "không thể xóa thư mục skills",
    MSG_CANNOT_REMOVE_TEAM_LEAD: "không thể xóa trưởng nhóm",
    MSG_CHANNEL_KEY_REQUIRED: "channel và key là bắt buộc",
    MSG_CONTACT_IDS_REQUIRED: "contact_ids là bắt buộc",
    MSG_ENTITY_FIELDS_REQUIRED: "external_id, name và entity_type là bắt buộc",
    MSG_ENTITY_ID_REQUIRED: "entity_id là bắt buộc",
    MSG_FAILED_TO_DELETE_FILE: "không thể xóa",
    MSG_FAILED_TO_READ_FILE: "không thể đọc tệp",
    MSG_FAILED_TO_SAVE_TOKEN: "không thể lưu token",
    MSG_FILE_TOO_LARGE: "tệp quá lớn hoặc form multipart không hợp lệ",
    MSG_INJECTED_ACK: "Được rồi, tôi sẽ kết hợp điều đó vào công việc đang thực hiện.",
    MSG_INVALID_DIRECTION: "hướng phải là outbound, inbound hoặc bidirectional",
    MSG_INVALID_FILENAME: "tên tệp không hợp lệ",
    MSG_INVALID_LINK_STATUS: "trạng thái phải là active hoặc disabled",
    MSG_INVALID_PATH: "đường dẫn không hợp lệ",
    MSG_INVALID_PROVIDER_OR_MODEL: "provider hoặc model không hợp lệ",
    MSG_INVALID_ROLE: "vai trò không hợp lệ: giá trị cho phép là owner, admin, operator, member, viewer",
    MSG_MERGE_TARGET_REQUIRED: "phải có đúng một trong tenant_user_id hoặc create_user",
    MSG_MISSING_FILE_FIELD: "thiếu trường 'file'",
    MSG_MSGS_REQUIRED: "messages là bắt buộc",
    MSG_NO_ACCESS: "không có quyền truy cập %s này",
    MSG_NO_DESCRIPTION: "agent không có mô tả để tái tạo",
    MSG_NO_PENDING_OAUTH: "không có luồng OAuth đang chờ",
    MSG_NO_UPDATES: "không có cập nhật được cung cấp",
    MSG_OWNER_ONLY: "chỉ chủ sở hữu mới có thể %s",
    MSG_PROVIDER_MODEL_REQUIRED: "provider và model là bắt buộc",
    MSG_PROVIDER_REQ_FAILED: "%s: yêu cầu thất bại: %s",
    MSG_RAW_PATCH_REQUIRED: "raw patch là bắt buộc",
    MSG_SENDER_ID_REQUIRED: "sender_id là bắt buộc",
    MSG_SKILLS_UPDATE_NOT_SUPPORTED: "skills.update không hỗ trợ cho skill dựa trên file",
    MSG_SKILL_NUDGE_70_PCT: "Bạn đã hoàn thành 70% skill này. Hãy xem xét lưu tiến trình.",
    MSG_SKILL_NUDGE_90_PCT: "Bạn đã hoàn thành 90% skill này. Hãy lưu công việc thành skill.",
    MSG_SOURCE_TARGET_SAME: "nguồn và đích phải là các agent khác nhau",
    MSG_SUMMONING_UNAVAILABLE: "không có sẵn chức năng tái tạo",
    MSG_TENANT_SCOPE_REQUIRED: "cần phạm vi tenant cho thao tác này",
    MSG_TEXT_REQUIRED: "text là bắt buộc",
    MSG_TOOL_BROWSER: "Tự động hóa trình duyệt",
    MSG_TOOL_MEMORY_GET: "Lấy bộ nhớ cụ thể theo đường dẫn",
    MSG_TOOL_PUBLISH_SKILL: "Xuất bản skill lên registry",
    MSG_TOOL_SKILL_MANAGE: "Quản lý skills (tạo/cập nhật/xóa)",
    MSG_TOOL_USE_SKILL: "Thực thi một skill",
    MSG_USER_ID_HEADER: "Header X-GoClaw-User-Id là bắt buộc",
})

# ── Chinese catalog ───────────────────────────────────────────────────────────

register("zh", {
    MSG_REQUIRED: "%s 是必填项",
    MSG_INVALID_ID: "%s ID 无效",
    MSG_NOT_FOUND: "%s 未找到：%s",
    MSG_ALREADY_EXISTS: "%s 已存在：%s",
    MSG_INVALID_REQUEST: "请求无效：%s",
    MSG_INVALID_JSON: "JSON 无效",
    MSG_UNAUTHORIZED: "未授权",
    MSG_PERMISSION_DENIED: "权限被拒绝：%s 角色不足",
    MSG_INTERNAL_ERROR: "内部错误：%s",
    MSG_INVALID_SLUG: "%s 必须是有效的 slug（小写字母、数字、连字符）",
    MSG_FAILED_TO_LIST: "无法列出 %s",
    MSG_FAILED_TO_CREATE: "无法创建 %s：%s",
    MSG_FAILED_TO_UPDATE: "无法更新 %s：%s",
    MSG_FAILED_TO_DELETE: "无法删除 %s：%s",
    MSG_FAILED_TO_SAVE: "无法保存 %s：%s",
    MSG_INVALID_UPDATES: "无效的更新",
    MSG_AGENT_NOT_FOUND: "未找到代理：%s",
    MSG_CANNOT_DELETE_DEFAULT: "无法删除默认代理",
    MSG_USER_CTX_REQUIRED: "需要用户上下文",
    MSG_RATE_LIMIT: "超出速率限制——请稍候",
    MSG_NO_USER_MESSAGE: "未找到用户消息",
    MSG_USER_ID_REQUIRED: "user_id 是必填项",
    MSG_MSG_REQUIRED: "消息是必填项",
    MSG_INVALID_CHANNEL_TYPE: "channel_type 无效",
    MSG_INSTANCE_NOT_FOUND: "未找到实例",
    MSG_JOB_NOT_FOUND: "未找到任务",
    MSG_INVALID_CRON_EXPR: "cron 表达式无效：%s",
    MSG_CONFIG_HASH_MISMATCH: "配置已更改（哈希不匹配）",
    MSG_EXEC_APPROVAL_DISABLED: "未启用执行审批",
    MSG_SENDER_CHANNEL_REQUIRED: "senderId 和 channel 为必填项",
    MSG_CODE_REQUIRED: "code 为必填项",
    MSG_INVALID_AUTH: "身份验证无效",
    MSG_METHOD_NOT_ALLOWED: "方法不允许",
    MSG_QUEUE_FULL: "会话队列已满",
    MSG_SHUTTING_DOWN: "网关正在关闭，请稍后重试",
    MSG_UNKNOWN_METHOD: "未知方法：%s",
    MSG_NOT_IMPLEMENTED: "%s 尚未实现",
    MSG_STATUS_WORKING: "🔄 我正在处理您的请求，请稍候。",
    MSG_STATUS_CANCELLED: "✋ 已取消。您想做什么？",
    MSG_FILE_NOT_FOUND: "文件未找到",
    MSG_INVALID_VERSION: "无效版本",
    # Additional zh keys
    MSG_CANNOT_RESOLVE_SKILL_ID: "无法解析基于文件的技能ID",
    MSG_STREAMING_NOT_SUPPORTED: "不支持流式传输",
    MSG_ALREADY_SUMMONING: "代理正在重新生成中",
    MSG_LINKS_NOT_CONFIGURED: "代理链接未配置",
    MSG_TEAMS_NOT_CONFIGURED: "团队未配置",
    MSG_CANNOT_DELETE_DEFAULT_INST: "无法删除默认频道实例",
    MSG_INVALID_LOG_ACTION: "操作必须为 'start' 或 'stop'",
    MSG_RAW_CONFIG_REQUIRED: "原始配置为必填项",
    MSG_VERSION_NOT_FOUND: "未找到版本",
    MSG_STATUS_DETAILED: "🔄 我正在处理您的请求...\n%s（第 %d 次迭代）\n运行时间：%s\n\n请稍候。",
    MSG_STATUS_PHASE_THINKING: "阶段：思考中...",
    MSG_STATUS_PHASE_TOOL_EXEC: "阶段：运行 %s",
    MSG_STATUS_PHASE_TOOLS: "阶段：执行工具...",
    MSG_STATUS_PHASE_COMPACT: "阶段：压缩上下文...",
    MSG_STATUS_PHASE_DEFAULT: "阶段：处理中...",
    MSG_TENANT_USER_NOT_FOUND: "未找到租户用户",
    MSG_TENANT_MISMATCH: "租户用户不属于此租户",
    # Tool descriptions stay English in zh catalog too
    MSG_TOOL_READ_FILE: "Read file contents from workspace",
    MSG_TOOL_WRITE_FILE: "Write content to a file in workspace",
    MSG_TOOL_LIST_FILES: "List files in workspace directory",
    MSG_TOOL_EDIT: "Edit a file by replacing exact text",
    MSG_TOOL_EXEC: "Execute shell commands in workspace",
    MSG_TOOL_WEB_SEARCH: "Search the web for information",
    MSG_TOOL_WEB_FETCH: "Fetch content from a URL",
    MSG_TOOL_MEMORY_SEARCH: "Search agent memory for relevant information",
    MSG_TOOL_KG_SEARCH: "Search the knowledge graph for entities",
    MSG_TOOL_READ_IMAGE: "Describe or analyze an image",
    MSG_TOOL_READ_DOCUMENT: "Extract text from PDF, DOCX, or other documents",
    MSG_TOOL_CREATE_IMAGE: "Generate an image from a text description",
    MSG_TOOL_READ_AUDIO: "Transcribe speech from an audio file",
    MSG_TOOL_READ_VIDEO: "Describe or analyze video content",
    MSG_TOOL_CREATE_VIDEO: "Generate a short video from a description",
    MSG_TOOL_CREATE_AUDIO: "Generate speech from text via TTS",
    MSG_TOOL_TTS: "Convert text to speech audio",
    MSG_TOOL_SESSIONS_LIST: "List active sessions for this agent",
    MSG_TOOL_SESSION_STATUS: "Get status of a specific session",
    MSG_TOOL_SESSIONS_HISTORY: "Get recent messages from a session",
    MSG_TOOL_SESSIONS_SEND: "Send a message to another session",
    MSG_TOOL_MESSAGE: "Send a message to a channel",
    MSG_TOOL_CRON: "Manage scheduled tasks",
    MSG_TOOL_SPAWN: "Delegate task to another agent",
    MSG_TOOL_SKILL_SEARCH: "Search available skills",
    MSG_TOOL_TEAM_TASKS: "Manage team tasks (create/claim/complete/cancel)",
    MSG_SKILL_NUDGE_POSTSCRIPT: "\n\n---\n*提示：此回复可保存为可重用技能。*",
    # Additional zh translations (completing 100% parity)
    MSG_AGENT_IS_TEAM_LEAD: "该智能体已是团队负责人",
    MSG_CANNOT_DELEGATE_OPEN: "无法委派给开放智能体 — 只有预定义智能体才能作为委派目标",
    MSG_CANNOT_DELETE_SKILLS_DIR: "无法删除技能目录",
    MSG_CANNOT_REMOVE_TEAM_LEAD: "无法移除团队负责人",
    MSG_CHANNEL_KEY_REQUIRED: "channel 和 key 为必填项",
    MSG_CONTACT_IDS_REQUIRED: "contact_ids 为必填项",
    MSG_ENTITY_FIELDS_REQUIRED: "external_id、name 和 entity_type 为必填项",
    MSG_ENTITY_ID_REQUIRED: "entity_id 为必填项",
    MSG_FAILED_TO_DELETE_FILE: "删除失败",
    MSG_FAILED_TO_READ_FILE: "读取文件失败",
    MSG_FAILED_TO_SAVE_TOKEN: "保存令牌失败",
    MSG_FILE_TOO_LARGE: "文件过大或 multipart 表单无效",
    MSG_INJECTED_ACK: "好的，我会将其纳入当前工作中。",
    MSG_INVALID_DIRECTION: "方向必须为 outbound、inbound 或 bidirectional",
    MSG_INVALID_FILENAME: "文件名无效",
    MSG_INVALID_LINK_STATUS: "状态必须为 active 或 disabled",
    MSG_INVALID_PATH: "路径无效",
    MSG_INVALID_PROVIDER_OR_MODEL: "提供商或模型无效",
    MSG_INVALID_ROLE: "角色无效：允许的值为 owner、admin、operator、member、viewer",
    MSG_MERGE_TARGET_REQUIRED: "tenant_user_id 或 create_user 中只能有一个",
    MSG_MISSING_FILE_FIELD: "缺少 'file' 字段",
    MSG_MSGS_REQUIRED: "messages 为必填项",
    MSG_NO_ACCESS: "没有访问此 %s 的权限",
    MSG_NO_DESCRIPTION: "智能体没有用于重新生成的描述",
    MSG_NO_PENDING_OAUTH: "没有待处理的 OAuth 流程",
    MSG_NO_UPDATES: "未提供任何更新",
    MSG_OWNER_ONLY: "只有所有者可以 %s",
    MSG_PROVIDER_MODEL_REQUIRED: "提供商和模型为必填项",
    MSG_PROVIDER_REQ_FAILED: "%s：请求失败：%s",
    MSG_RAW_PATCH_REQUIRED: "raw patch 为必填项",
    MSG_SENDER_ID_REQUIRED: "sender_id 为必填项",
    MSG_SKILLS_UPDATE_NOT_SUPPORTED: "基于文件的技能不支持 skills.update",
    MSG_SKILL_NUDGE_70_PCT: "您已完成此技能的 70%，请考虑保存进度。",
    MSG_SKILL_NUDGE_90_PCT: "您已完成此技能的 90%，请将工作保存为技能版本。",
    MSG_SOURCE_TARGET_SAME: "源和目标必须是不同的智能体",
    MSG_SUMMONING_UNAVAILABLE: "召唤功能不可用",
    MSG_TENANT_SCOPE_REQUIRED: "此操作需要租户范围",
    MSG_TEXT_REQUIRED: "text 为必填项",
    MSG_TOOL_BROWSER: "自动化浏览器操作",
    MSG_TOOL_MEMORY_GET: "通过路径获取特定记忆",
    MSG_TOOL_PUBLISH_SKILL: "将技能发布到注册表",
    MSG_TOOL_SKILL_MANAGE: "管理技能（创建/更新/删除）",
    MSG_TOOL_USE_SKILL: "执行技能",
    MSG_USER_ID_HEADER: "X-GoClaw-User-Id 请求头为必填项",
})
