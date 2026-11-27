
import base64
import binascii
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from developer_assistant.config import Settings
from developer_assistant.core.exceptions import (
    GitHubAuthenticationError,
    GitHubConnectionError,
    GitHubError,
    GitHubNotFoundError,
    GitHubPaginationLimitError,
    GitHubPermissionError,
    GitHubRateLimitError,
    GitHubServerError,
    GitHubTimeoutError,
    GitHubValidationError,
)
from developer_assistant.schemas.github import (
    IssueNumberInput,
    ListIssuesInput,
    ListPullRequestsInput,
    PullRequestInput,
    RepositoryContentsInput,
    RepositoryInput,
)


class GitHubAdapter:
    MAX_PAGES = 20
    MAX_ITEMS = 2000
    MAX_FILE_SIZE = 1_000_000

    def __init__(
        self,
        settings: Settings,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if settings.github_token is None:
            raise ValueError(
                "GitHub token is missing. Configure GITHUB_TOKEN in .env."
            )

        github_token = settings.github_token.get_secret_value()

        self.client = httpx.Client(
            base_url="https://api.github.com",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {github_token}",
                "X-GitHub-Api-Version": "2026-03-10",
            },
            timeout=10.0,
            transport=transport,
        )

    # ---------------------------------------------------------
    # Resource validation and URL construction
    # ---------------------------------------------------------

    def _repository_endpoint(self, owner: str, repo: str) -> str:
        try:
            validated = RepositoryInput(
                owner=owner,
                repo=repo,
            )
        except ValidationError as exc:
            raise GitHubValidationError(
                f"Invalid repository input: {exc}"
            ) from exc

        safe_owner = quote(validated.owner, safe="")
        safe_repo = quote(validated.repo, safe="")

        return f"/repos/{safe_owner}/{safe_repo}"

    # ---------------------------------------------------------
    # Shared pagination
    # ---------------------------------------------------------

    def _paginate(
        self,
        endpoint: str,
        params: dict | None = None,
        max_items: int | None = None,
    ) -> list[dict]:
        results = []
        page = 1
        item_limit = max_items or self.MAX_ITEMS

        while page <= self.MAX_PAGES:
            request_params = {
                **(params or {}),
                "per_page": 100,
                "page": page,
            }

            response = self._request(
                "GET",
                endpoint,
                params=request_params,
            )

            data = response.json()

            if not isinstance(data, list):
                raise GitHubError(
                    "Expected a list response from GitHub."
                )

            results.extend(data)

            # Return at most the configured number of items.
            if len(results) >= item_limit:
                return results[:item_limit]

            # No next link means pagination is complete.
            if "next" not in response.links:
                return results

            page += 1

        raise GitHubPaginationLimitError(
            f"Pagination exceeded {self.MAX_PAGES} pages."
        )

    # ---------------------------------------------------------
    # Repository operations
    # ---------------------------------------------------------

    def list_repositories(self) -> list[dict]:
        return self._paginate("/user/repos")

    def get_repository(
        self,
        owner: str,
        repo: str,
    ) -> dict:
        endpoint = self._repository_endpoint(owner, repo)

        response = self._request("GET", endpoint)

        return response.json()

    # ---------------------------------------------------------
    # Issue operations
    # ---------------------------------------------------------

    def list_issues(
        self,
        owner: str,
        repo: str,
        state: str = "open",
    ) -> list[dict]:
        try:
            validated = ListIssuesInput(
                owner=owner,
                repo=repo,
                state=state,
            )
        except ValidationError as exc:
            raise GitHubValidationError(
                f"Invalid issue parameters: {exc}"
            ) from exc

        endpoint = self._repository_endpoint(
            validated.owner,
            validated.repo,
        ) + "/issues"

        results = self._paginate(
            endpoint,
            params={"state": validated.state},
        )

        # GitHub's Issues API also returns pull requests.
        # Keep this method limited to actual issues.
        return [
            item for item in results
            if "pull_request" not in item
        ]

    def get_issue(
        self,
        owner: str,
        repo: str,
        issue_number: int,
    ) -> dict:
        try:
            validated = IssueNumberInput(
                owner=owner,
                repo=repo,
                issue_number=issue_number,
            )
        except ValidationError as exc:
            raise GitHubValidationError(
                f"Invalid issue parameters: {exc}"
            ) from exc

        endpoint = self._repository_endpoint(
            validated.owner,
            validated.repo,
        ) + f"/issues/{validated.issue_number}"

        response = self._request("GET", endpoint)

        return response.json()

    # ---------------------------------------------------------
    # Pull request operations
    # ---------------------------------------------------------

    def list_pull_requests(
        self,
        owner: str,
        repo: str,
        state: str = "open",
    ) -> list[dict]:
        try:
            validated = ListPullRequestsInput(
                owner=owner,
                repo=repo,
                state=state,
            )
        except ValidationError as exc:
            raise GitHubValidationError(
                f"Invalid pull request parameters: {exc}"
            ) from exc

        endpoint = self._repository_endpoint(
            validated.owner,
            validated.repo,
        ) + "/pulls"

        return self._paginate(
            endpoint,
            params={"state": validated.state},
        )

    def get_pull_request(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> dict:
        try:
            validated = PullRequestInput(
                owner=owner,
                repo=repo,
                pull_number=pull_number,
            )
        except ValidationError as exc:
            raise GitHubValidationError(
                f"Invalid pull request parameters: {exc}"
            ) from exc

        endpoint = self._repository_endpoint(
            validated.owner,
            validated.repo,
        ) + f"/pulls/{validated.pull_number}"

        response = self._request("GET", endpoint)

        return response.json()

    def list_pull_request_reviews(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> list[dict]:
        try:
            validated = PullRequestInput(
                owner=owner,
                repo=repo,
                pull_number=pull_number,
            )
        except ValidationError as exc:
            raise GitHubValidationError(
                f"Invalid pull request parameters: {exc}"
            ) from exc

        endpoint = self._repository_endpoint(
            validated.owner,
            validated.repo,
        ) + f"/pulls/{validated.pull_number}/reviews"

        return self._paginate(endpoint)

    def list_pull_request_commits(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> list[dict]:
        try:
            validated = PullRequestInput(
                owner=owner,
                repo=repo,
                pull_number=pull_number,
            )
        except ValidationError as exc:
            raise GitHubValidationError(
                f"Invalid pull request parameters: {exc}"
            ) from exc

        endpoint = self._repository_endpoint(
            validated.owner,
            validated.repo,
        ) + f"/pulls/{validated.pull_number}/commits"

        # GitHub documents a 250-commit maximum for this endpoint.
        return self._paginate(
            endpoint,
            max_items=250,
        )

    # ---------------------------------------------------------
    # Repository contents and file operations
    # ---------------------------------------------------------

    def get_repository_contents(
        self,
        owner: str,
        repo: str,
        path: str = "",
        ref: str | None = None,
    ) -> dict | list:
        try:
            validated = RepositoryContentsInput(
                owner=owner,
                repo=repo,
                path=path,
                ref=ref,
            )
        except ValidationError as exc:
            raise GitHubValidationError(
                f"Invalid repository contents parameters: {exc}"
            ) from exc

        endpoint = self._repository_endpoint(
            validated.owner,
            validated.repo,
        ) + "/contents"

        if validated.path:
            # Encode each path segment separately.
            # Preserve '/' only as the directory separator.
            safe_path = "/".join(
                quote(segment, safe="")
                for segment in validated.path.split("/")
            )
            endpoint += f"/{safe_path}"

        params = {}

        if validated.ref:
            params["ref"] = validated.ref

        response = self._request(
            "GET",
            endpoint,
            params=params or None,
        )

        return response.json()

    def get_file_contents(
        self,
        owner: str,
        repo: str,
        path: str,
        ref: str | None = None,
    ) -> dict:
        result = self.get_repository_contents(
            owner=owner,
            repo=repo,
            path=path,
            ref=ref,
        )

        if not isinstance(result, dict) or result.get("type") != "file":
            raise GitHubValidationError(
                "The requested repository path is not a file."
            )

        if result.get("size", 0) > self.MAX_FILE_SIZE:
            raise GitHubValidationError(
                "File exceeds the configured 1 MB reading limit."
            )

        if result.get("encoding") != "base64":
            raise GitHubValidationError(
                "GitHub did not return Base64 content. "
                "Large files may require a different retrieval strategy."
            )

        encoded_content = result.get("content")

        if not isinstance(encoded_content, str):
            raise GitHubError(
                "GitHub returned missing or invalid file content."
            )

        try:
            # GitHub may include newline characters in Base64 content.
            compact_content = "".join(encoded_content.split())

            decoded_bytes = base64.b64decode(
                compact_content,
                validate=True,
            )

            decoded_text = decoded_bytes.decode("utf-8")

        except (binascii.Error, UnicodeDecodeError) as exc:
            raise GitHubValidationError(
                "The requested file is not valid UTF-8 text."
            ) from exc

        # Preserve the original Base64 field and add decoded text.
        result["content_text"] = decoded_text

        return result

    # ---------------------------------------------------------
    # Centralized HTTP request handling
    # ---------------------------------------------------------

    def _request(
        self,
        method: str,
        endpoint: str,
        params: dict | None = None,
    ) -> httpx.Response:
        try:
            response = self.client.request(
                method=method,
                url=endpoint,
                params=params,
            )

            if response.is_error:
                self._handle_error_response(response)

            return response

        except httpx.TimeoutException as exc:
            raise GitHubTimeoutError(
                "GitHub request timed out."
            ) from exc

        except httpx.ConnectError as exc:
            raise GitHubConnectionError(
                "Could not connect to GitHub."
            ) from exc

        except httpx.TransportError as exc:
            raise GitHubConnectionError(
                "GitHub transport failure."
            ) from exc

    def _handle_error_response(
        self,
        response: httpx.Response,
    ) -> None:
        status = response.status_code

        if status == 401:
            raise GitHubAuthenticationError(
                "GitHub authentication failed. Check your token."
            )

        if status in {403, 429}:
            remaining = response.headers.get(
                "X-RateLimit-Remaining"
            )
            retry_after = response.headers.get("Retry-After")

            try:
                message = response.json().get("message", "").lower()
            except ValueError:
                message = ""

            is_rate_limited = (
                status == 429
                or remaining == "0"
                or retry_after is not None
                or "secondary rate limit" in message
                or "abuse detection" in message
            )

            if is_rate_limited:
                raise GitHubRateLimitError(
                    "GitHub API rate limit exceeded."
                )

            raise GitHubPermissionError(
                "Insufficient permissions to access this resource."
            )

        if status == 404:
            raise GitHubNotFoundError(
                "Requested GitHub resource was not found."
            )

        if status == 422:
            raise GitHubValidationError(
                "GitHub rejected the request parameters."
            )

        if 500 <= status <= 599:
            raise GitHubServerError(
                "GitHub server encountered an error."
            )

        raise GitHubError(
            f"GitHub API request failed with status {status}."
        )

    # ---------------------------------------------------------
    # Client lifecycle
    # ---------------------------------------------------------

    def close(self) -> None:
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
