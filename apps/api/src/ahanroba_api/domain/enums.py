from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    RECRUITER = "recruiter"
    HIRING_MANAGER = "hiring_manager"
    VIEWER = "viewer"
    OPS = "ops"


class RecordStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DO_NOT_CONTACT = "do_not_contact"


class ContactType(StrEnum):
    EMAIL = "email"
    PHONE = "phone"
    TELEGRAM = "telegram"
    BALE = "bale"


class Channel(StrEnum):
    EMAIL = "email"
    SMS = "sms"


CHANNEL_CONTACT = {Channel.EMAIL: ContactType.EMAIL, Channel.SMS: ContactType.PHONE}


class SourceType(StrEnum):
    CV_UPLOAD = "cv_upload"
    SPREADSHEET = "spreadsheet"
    ATS_EXPORT = "ats_export"
    KADR = "kadr"
    MANUAL = "manual"
    REFERRAL = "referral"
    RESANA_NETWORK = "resana_network"


class LawfulBasis(StrEnum):
    APPLIED_TO_ORG = "applied_to_org"
    CANDIDATE_SUBMITTED = "candidate_submitted"
    REFERRAL_WITH_CONSENT = "referral_with_consent"
    EXPLICIT_CONSENT = "explicit_consent"
    UNKNOWN = "unknown"


class ContactState(StrEnum):
    ALLOWED = "allowed"
    ONE_TO_ONE_ONLY = "one_to_one_only"
    RE_PERMISSION_ONLY = "re_permission_only"
    BLOCKED = "blocked"


class ImportStatus(StrEnum):
    UPLOADING = "uploading"
    MAPPING = "mapping"
    PROCESSING = "processing"
    READY_TO_COMMIT = "ready_to_commit"
    COMMITTING = "committing"
    COMMITTED = "committed"
    CANCELLED = "cancelled"
    FAILED = "failed"
    REVERTED = "reverted"


class MergeStatus(StrEnum):
    PENDING = "pending"
    MERGED = "merged"
    DISMISSED = "dismissed"


class PoolVisibility(StrEnum):
    PRIVATE = "private"
    TEAM = "team"


class PoolStage(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    REPLIED = "replied"
    INTERESTED = "interested"
    NOT_NOW = "not_now"
    NOT_A_FIT = "not_a_fit"
    HANDED_OFF = "handed_off"


class PoolSource(StrEnum):
    MANUAL = "manual"
    MISSION = "mission"
    KADR = "kadr"
    SEARCH = "search"
    MCP = "mcp"


class TimelineKind(StrEnum):
    IMPORTED = "imported"
    UPDATED = "updated"
    NOTE = "note"
    MESSAGE_SENT = "message_sent"
    REPLY = "reply"
    CALL = "call"
    MEETING = "meeting"
    POOL_ADDED = "pool_added"
    KADR_STAGE = "kadr_stage"
    UNSUBSCRIBED = "unsubscribed"
    MERGED = "merged"
    PREFERENCE = "preference"
    CONTACT_REQUEST = "contact_request"
    ARCHIVED = "archived"
    DO_NOT_CONTACT = "do_not_contact"
    TASK = "task"
    RE_PERMISSION = "re_permission"
    POOL_STAGE = "pool_stage"


INTERACTION_KINDS = frozenset(
    {
        TimelineKind.REPLY,
        TimelineKind.CALL,
        TimelineKind.MEETING,
        TimelineKind.CONTACT_REQUEST,
        TimelineKind.KADR_STAGE,
        TimelineKind.RE_PERMISSION,
    }
)


class SearchScope(StrEnum):
    OWN = "own"
    NETWORK = "network"
    BOTH = "both"


class AlertCadence(StrEnum):
    NONE = "none"
    DAILY = "daily"
    WEEKLY = "weekly"


class CampaignGoal(StrEnum):
    OUTREACH = "outreach"
    NURTURE = "nurture"
    RE_PERMISSION = "re_permission"


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class PauseReason(StrEnum):
    MANUAL = "manual"
    SENDER_HEALTH = "sender_health"
    QUOTA = "quota"
    OUTREACH_SUSPENDED = "outreach_suspended"


class EnrollmentState(StrEnum):
    QUEUED = "queued"
    ACTIVE = "active"
    REPLIED = "replied"
    STOPPED = "stopped"
    UNSUBSCRIBED = "unsubscribed"
    BOUNCED = "bounced"
    COMPLETED = "completed"


TERMINAL_ENROLLMENT = frozenset(
    {
        EnrollmentState.REPLIED,
        EnrollmentState.STOPPED,
        EnrollmentState.UNSUBSCRIBED,
        EnrollmentState.BOUNCED,
        EnrollmentState.COMPLETED,
    }
)


class RequestStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


class MissionStatus(StrEnum):
    DRAFT = "draft"
    BRIEF_PENDING = "brief_pending"
    RUNNING = "running"
    PAUSED = "paused"
    SHORTLIST_READY = "shortlist_ready"
    BUDGET_EXHAUSTED = "budget_exhausted"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Decision(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"
    DISCARDED = "discarded"


class SenderType(StrEnum):
    MAILBOX = "mailbox"
    RESANA_DOMAIN = "resana_domain"
    SMS = "sms"


class SenderHealth(StrEnum):
    OK = "ok"
    THROTTLED = "throttled"
    SUSPENDED = "suspended"


class TemplateKind(StrEnum):
    OUTREACH = "outreach"
    NURTURE = "nurture"
    RE_PERMISSION = "re_permission"
    NETWORK_REQUEST = "network_request"


class ReplyClass(StrEnum):
    INTERESTED = "interested"
    NOT_NOW = "not_now"
    NOT_INTERESTED = "not_interested"
    UNSUBSCRIBE = "unsubscribe"
    AUTO_REPLY = "auto_reply"
    OTHER = "other"


class PreferenceState(StrEnum):
    OPTED_IN = "opted_in"
    OPTED_OUT = "opted_out"
    SNOOZED = "snoozed"


class PreferenceSource(StrEnum):
    PREFERENCE_PAGE = "preference_page"
    REPLY = "reply"
    COMMS = "comms"
    RECRUITER = "recruiter"


class TaskKind(StrEnum):
    FOLLOW_UP = "follow_up"
    CALL = "call"
    SEND_TO_KADR = "send_to_kadr"
    REVIEW_UNKNOWN = "review_unknown"
    REMINDER = "reminder"


class TaskStatus(StrEnum):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"


class DsrKind(StrEnum):
    EXPORT = "export"
    DELETE = "delete"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
