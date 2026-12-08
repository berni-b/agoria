from anthropic import Anthropic

SONNET = "claude-sonnet-4-6"
OPUS = "claude-opus-4-6"

_client: Anthropic | None = None


def get_client() -> Anthropic:
    global _client
    if _client is None:
        _client = Anthropic()  # reads ANTHROPIC_API_KEY from environment
    return _client


def call(
    *,
    system: str,
    messages: list[dict],
    model: str = SONNET,
    max_tokens: int = 4096,
) -> str:
    """Single-turn call; returns the text of the first content block."""
    response = get_client().messages.create(
        model=model,
        system=system,
        messages=messages,
        max_tokens=max_tokens,
    )
    return response.content[0].text
