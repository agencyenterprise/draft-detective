"""Capture completed calls even when a nested mapping agent never returns."""

from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult


class MapUsage(BaseCallbackHandler):
    # One handler per workflow. Append on the event loop, before a helper can
    # start its next request or be interrupted by the supervisor.
    run_inline = True

    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.records = list(records)

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        for batch in response.generations:
            for generation in batch:
                if not isinstance(generation, ChatGeneration):
                    continue
                message = generation.message
                if isinstance(message, AIMessage) and message.usage_metadata:
                    self.records.append(
                        message.model_dump(
                            include={"usage_metadata", "response_metadata"}
                        )
                    )
