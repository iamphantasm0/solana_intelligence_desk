class UpstreamUnavailable(Exception):  # noqa: N818
    """Upstream could not serve the request. The message carries only the endpoint name."""

    def __init__(self, endpoint: str) -> None:
        super().__init__(endpoint)
        self.endpoint = endpoint


class UpstreamBadRequest(Exception):  # noqa: N818
    """Upstream rejected the request (4xx other than 429). Never retried, never masked."""

    def __init__(self, endpoint: str, status: int) -> None:
        super().__init__(f"{endpoint}: {status}")
        self.endpoint = endpoint
        self.status = status
