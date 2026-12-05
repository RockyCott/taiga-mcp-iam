"""Safe exception taxonomy shared across adapters."""


class TaigaMCPError(Exception):
    """Base exception safe to translate at the presentation boundary."""

    code = "internal_error"


class AuthenticationRequired(TaigaMCPError):
    code = "authentication_required"


class InsufficientScope(TaigaMCPError):
    code = "insufficient_scope"


class InputValidationError(TaigaMCPError):
    code = "invalid_input"


class AccountLinkRequired(TaigaMCPError):
    code = "taiga_account_link_required"


class CredentialExpired(TaigaMCPError):
    code = "taiga_reauthentication_required"


class UpstreamUnauthorized(TaigaMCPError):
    code = "taiga_unauthorized"


class UpstreamForbidden(TaigaMCPError):
    code = "taiga_forbidden"


class UpstreamNotFound(TaigaMCPError):
    code = "taiga_not_found"


class UpstreamValidationError(TaigaMCPError):
    code = "taiga_validation_error"


class UpstreamConflict(TaigaMCPError):
    code = "taiga_conflict"


class UpstreamRateLimited(TaigaMCPError):
    code = "taiga_rate_limited"


class UpstreamUnavailable(TaigaMCPError):
    code = "taiga_unavailable"


class UpstreamTimeout(TaigaMCPError):
    code = "taiga_timeout"


class UnexpectedUpstreamResponse(TaigaMCPError):
    code = "taiga_unexpected_response"


class WorkflowApprovalRequired(TaigaMCPError):
    code = "workflow_approval_required"


class WorkflowPlanInvalid(TaigaMCPError):
    code = "workflow_plan_invalid"


class WorkflowPlanExpired(TaigaMCPError):
    code = "workflow_plan_expired"


class WorkflowPlanReplay(TaigaMCPError):
    code = "workflow_plan_replayed"
