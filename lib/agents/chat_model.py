"""The chat model our agents run on, with OpenAI's tool calls kept in strict mode.

The Responses API turns a function tool sent without ``strict`` into a strict one, so
every call the model makes matches the tool's schema. Since langchain-openai 1.8.8
(langchain-ai/langchain#42311), ``ChatOpenAI`` sends ``strict: false`` on every tool
that leaves ``strict`` unset, which covers every tool deepagents and ``create_agent``
bind. With strict mode off, our eval runs showed calls with a wrong argument name
(``write_file`` given ``path``) and fewer issues anchored to a verbatim passage on
long documents. ``StrictToolsChatOpenAI`` sends those tools without ``strict``, as
langchain-openai did before 1.8.8, so the API keeps applying strict mode. A tool that
sets ``strict`` itself keeps its value.
"""

from typing import Any

from langchain.chat_models import BaseChatModel, init_chat_model
from langchain_core.language_models import LanguageModelInput
from langchain_openai import ChatOpenAI
from langchain_openai.chat_models.base import _LEAVE_STRICT_UNSET_KWARG


class StrictToolsChatOpenAI(ChatOpenAI):
    """``ChatOpenAI`` that leaves ``strict`` unset on Responses API function tools."""

    def _get_request_payload(
        self,
        input_: LanguageModelInput,
        *,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> dict:
        kwargs.setdefault(_LEAVE_STRICT_UNSET_KWARG, True)
        return super()._get_request_payload(input_, stop=stop, **kwargs)


def init_agent_chat_model(**kwargs: Any) -> BaseChatModel:
    """``init_chat_model`` for our agents: an ``openai:`` model keeps strict tool calls.

    Other providers (Claude, Gemini) are built by ``init_chat_model`` unchanged.
    """
    provider, _, name = str(kwargs["model"]).rpartition(":")
    if provider == "openai":
        return StrictToolsChatOpenAI(**{**kwargs, "model": name})
    return init_chat_model(**kwargs)
