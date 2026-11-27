class LLMError(Exception):
    """Base exception for LLM-related failures."""


class LLMUnavailableError(LLMError):
    """LLM service cannot be reached."""


class LLMTimeoutError(LLMError):
    """LLM request timed out."""


class LLMRequestError(LLMError):
    """LLM rejected or could not process the request."""


class InvalidLLMResponseError(LLMError):
    """LLM response failed application schema validation."""




class GitHubError(Exception):
    """Base exception for GitHub integration failures."""


class GitHubPaginationLimitError(GitHubError):
    """Raised when GitHub pagination exceeds the configured limit."""


class GitHubAuthenticationError(GitHubError):
    """GitHub authentication failed."""


class GitHubPermissionError(GitHubError):
    """Insufficient permissions for the requested operation."""


class GitHubNotFoundError(GitHubError):
    """Requested GitHub resource was not found."""


class GitHubValidationError(GitHubError):
    """GitHub rejected the request due to invalid parameters."""


class GitHubRateLimitError(GitHubError):
    """GitHub API rate limit was exceeded."""


class GitHubServerError(GitHubError):
    """GitHub server encountered an error."""


class GitHubConnectionError(GitHubError):
    """Unable to connect to GitHub."""


class GitHubTimeoutError(GitHubError):
    """GitHub request timed out."""

class LocalWorkspaceError(Exception):
    """Base exception for local workspace integration failures."""


class LocalWorkspaceConfigurationError(LocalWorkspaceError):
    """Workspace configuration is missing or invalid."""


class LocalWorkspaceValidationError(LocalWorkspaceError):
    """A workspace path or operation argument is invalid."""


class LocalWorkspaceNotFoundError(LocalWorkspaceError):
    """A requested workspace resource does not exist."""


class LocalWorkspacePermissionError(LocalWorkspaceError):
    """The requested workspace resource cannot be accessed."""


class LocalWorkspaceLimitError(LocalWorkspaceError):
    """A configured workspace output or resource limit was exceeded."""


class LocalWorkspaceGitError(LocalWorkspaceError):
    """A Git command failed or Git is unavailable."""
