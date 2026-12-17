from enum import StrEnum

from ahanroba_api.domain.enums import Role


class Action(StrEnum):
    SETTINGS = "settings"
    BILLING = "billing"
    IMPORT = "import"
    IMPORT_REVERT = "import_revert"
    VIEW_RECORDS = "view_records"
    VIEW_SHARED_POOLS = "view_shared_pools"
    VIEW_CONTACTS = "view_contacts"
    EDIT_RECORDS = "edit_records"
    DELETE_RECORDS = "delete_records"
    UNMERGE = "unmerge"
    NETWORK = "network"
    CAMPAIGNS = "campaigns"
    MISSIONS = "missions"
    SEND_TO_KADR = "send_to_kadr"
    REPORTS = "reports"
    REPORTS_AGGREGATE = "reports_aggregate"
    EXPORT = "export"
    COMPLIANCE_READ = "compliance_read"
    COMPLIANCE_WRITE = "compliance_write"
    ORG_SENDERS = "org_senders"
    DELETE_TAGS = "delete_tags"
    OPS = "ops"


_O, _A, _R, _H, _V = Role.OWNER, Role.ADMIN, Role.RECRUITER, Role.HIRING_MANAGER, Role.VIEWER

MATRIX: dict[Action, frozenset[Role]] = {
    Action.SETTINGS: frozenset({_O, _A}),
    Action.BILLING: frozenset({_O}),
    Action.IMPORT: frozenset({_O, _A, _R}),
    Action.IMPORT_REVERT: frozenset({_O, _A}),
    Action.VIEW_RECORDS: frozenset({_O, _A, _R}),
    Action.VIEW_SHARED_POOLS: frozenset({_O, _A, _R, _H, _V}),
    Action.VIEW_CONTACTS: frozenset({_O, _A, _R}),
    Action.EDIT_RECORDS: frozenset({_O, _A, _R}),
    Action.DELETE_RECORDS: frozenset({_O, _A}),
    Action.UNMERGE: frozenset({_O, _A}),
    Action.NETWORK: frozenset({_O, _A, _R}),
    Action.CAMPAIGNS: frozenset({_O, _A, _R}),
    Action.MISSIONS: frozenset({_O, _A, _R}),
    Action.SEND_TO_KADR: frozenset({_O, _A, _R}),
    Action.REPORTS: frozenset({_O, _A, _R}),
    Action.REPORTS_AGGREGATE: frozenset({_O, _A, _R, _V}),
    Action.EXPORT: frozenset({_O, _A}),
    Action.COMPLIANCE_READ: frozenset({_O, _A, _R}),
    Action.COMPLIANCE_WRITE: frozenset({_O, _A}),
    Action.ORG_SENDERS: frozenset({_O, _A}),
    Action.DELETE_TAGS: frozenset({_O, _A}),
    Action.OPS: frozenset({Role.OPS}),
}

LARGE_CAMPAIGN_THRESHOLD = 500


def can(role: Role | str | None, action: Action) -> bool:
    if role is None:
        return False
    try:
        return Role(role) in MATRIX[action]
    except ValueError:
        return False


def is_admin(role: Role | str | None) -> bool:
    return role in {Role.OWNER, Role.ADMIN}


def campaign_approvers(
    *,
    requester_id: str,
    requester_role: Role | str,
    audience_size: int,
    admins: list[str],
    threshold: int = LARGE_CAMPAIGN_THRESHOLD,
) -> list[str]:
    approvers = list(admins)
    if requester_role == Role.RECRUITER and audience_size <= threshold:
        approvers.append(requester_id)
    if is_admin(requester_role) and requester_id not in approvers:
        approvers.append(requester_id)
    return sorted(set(approvers))
