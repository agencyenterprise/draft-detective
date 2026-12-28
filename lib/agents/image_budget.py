"""Keep the images in one model request within what the provider accepts.

``view_image`` puts an image in the history as base64, and the whole history goes to
the model on every call. An agent that looks at one figure after another, or at many in
one step, builds a request the provider refuses for its size (``413
request_too_large``: 10 MiB on some gateways), and the turn ends there.

So before each model call the newest images are kept, up to ``MAX_REQUEST_IMAGE_CHARS``
together, and each older one is replaced by a note saying how to see it again. Only the
request is changed, not the history in the agent's state. It runs in every deep agent
and subagent (``deep_agent_setup.agent_middleware``), and as a wrapper around the model
call it adds no graph step to count against the recursion limit.
"""

from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AnyMessage, BaseMessage, ToolMessage

# Base64 characters, which is what the request carries. Leaves 4 MiB of a 10 MiB
# request for the text, and holds three of the largest images ``view_image`` returns.
MAX_REQUEST_IMAGE_CHARS = 6 * 1024 * 1024

LEFT_OUT_NOTE = (
    "[This image is not shown: the images viewed so far are too large to send together. "
    "If you still need to see it, view it again, with few other images in the same step.]"
)


def _image_chars(block: Any) -> int:
    if not (isinstance(block, dict) and block.get("type") == "image"):
        return 0
    return len(block.get("data") or block.get("base64") or "")


def fit_images[M: BaseMessage](messages: Sequence[M]) -> list[M]:
    """The messages with the images in tool results cut to the budget, newest kept.

    Once one image doesn't fit, every older one is left out too, so what the model
    sees is always its latest looks. Copies only the messages it changes.
    """

    remaining = MAX_REQUEST_IMAGE_CHARS
    fitted: list[M] = []
    for message in reversed(messages):
        if isinstance(message, ToolMessage) and isinstance(message.content, list):
            content: list[Any] = []
            for block in reversed(message.content):
                size = _image_chars(block)
                if size > remaining:
                    remaining = 0
                    block = {"type": "text", "text": LEFT_OUT_NOTE}
                else:
                    remaining -= size
                content.append(block)
            content.reverse()
            if content != message.content:
                message = message.model_copy(update={"content": content})
        fitted.append(message)
    fitted.reverse()
    return fitted


class ImageBudgetMiddleware(AgentMiddleware[Any, Any, Any]):
    """Cuts the images in each model request to the budget."""

    def _fit(self, request: ModelRequest) -> ModelRequest:
        messages: list[AnyMessage] = fit_images(request.messages)
        return request.override(messages=messages)

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse:
        return handler(self._fit(request))

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
    ) -> ModelResponse:
        return await handler(self._fit(request))
