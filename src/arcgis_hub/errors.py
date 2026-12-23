"""Errors the CLI maps to exit codes: HubError subclasses exit 1, CredentialError exits 3."""


class HubError(Exception):
    """A failure the run record names; exit 1."""


class ContractError(HubError):
    """A source project's export does not match the contract the hub reads."""


class StaleUpstreamError(HubError):
    """The source has not refreshed within the allowed number of days."""


class PublishError(HubError):
    """ArcGIS Online refused or did not complete a publish step."""


class PrivacyError(HubError):
    """A hub item was shared beyond private; it has been reset."""


class BudgetError(HubError):
    """The projected yearly credit burn passes the ceiling."""


class LockTimeoutError(HubError):
    """Another publish held the hub lock for the whole wait."""


class CredentialError(Exception):
    """Missing credentials or a failed sign-in; exit 3."""
