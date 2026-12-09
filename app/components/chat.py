"""Shared, pipeline-grounded chat launcher."""
from __future__ import annotations

import re
from html import escape

import streamlit as st

from app.components.i18n import t

_DISPLAY_FILTER = re.compile(r"Simulated|From project brief — unverified|[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\uFE0F]", re.IGNORECASE)
_SUGGESTIONS = (
    "chat.month_question",
    "chat.cbam_question",
    "chat.options_question",
    "chat.anomaly_question",
)

_CHAT_ICON = (
    '<svg class="cl-chat-fab-icon" viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M5 5.5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-4.5 3v-3H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z" '
    'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>'
    '<path d="M7.5 10h9M7.5 13.5h6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>'
    "</svg>"
)


def ask_question(c, question: str, history: list[dict] | None = None, lang: str = "en"):
    """Keep the chat answer path small and independently testable."""
    return c.ask(question, history, lang=lang)


def _clean(text: str) -> str:
    return _DISPLAY_FILTER.sub("", str(text))


def _display_text(text: str) -> str:
    value = escape(_clean(text))
    if st.session_state.get("lang") == "ar":
        value = re.sub(
            r"(?<![\w])(?:[A-Za-z][A-Za-z0-9]*(?:[./][A-Za-z0-9]+)*(?:[ /_-][A-Za-z][A-Za-z0-9]*(?:[./][A-Za-z0-9]+)*)*|[+-]?\d[\d,.:%/+−–—-]*)(?![\w])",
            lambda match: f'<bdi dir="ltr">{match.group(0)}</bdi>',
            value,
        )
    return value


def _store_answer(c, question: str) -> None:
    question = question.strip()
    if not question:
        return
    history = [
        {"role": message["role"], "content": message["content"]}
        for message in st.session_state["chat"]
    ]
    answer = ask_question(c, question, history, lang=st.session_state.get("lang", "en"))
    st.session_state["chat"].extend((
        {"role": "user", "content": _clean(question)},
        {"role": "assistant", "content": _clean(answer.text), "nums": answer.numbers_used},
    ))


def _submit_form(c) -> None:
    _store_answer(c, st.session_state.get("cl_chat_question", ""))
    st.session_state["cl_chat_question"] = ""


def _clear_chat() -> None:
    st.session_state["chat"] = []


def render_chat(c) -> None:
    if st.session_state.get("chat_src") != id(c):
        st.session_state["chat"] = []
        st.session_state["chat_src"] = id(c)

    with st.container(key="cl_chat_fab"):
        st.markdown(_CHAT_ICON, unsafe_allow_html=True)
        with st.popover(t("chat.open"), help=t("chat.open")):
            st.markdown(f"#### {t('chat.title')}")
            st.caption(t("chat.subtitle"))

            if not st.session_state["chat"]:
                for index, question_key in enumerate(_SUGGESTIONS):
                    st.button(
                        t(question_key),
                        key=f"cl-chat-suggestion-{index}",
                        use_container_width=True,
                        on_click=_store_answer,
                        args=(c, t(question_key)),
                    )

            with st.container(key="cl_chat_history"):
                if not st.session_state["chat"]:
                    with st.chat_message("assistant"):
                        st.markdown(_display_text(t("chat.greeting")), unsafe_allow_html=True)
                for message in st.session_state["chat"]:
                    with st.chat_message(message["role"]):
                        st.markdown(_display_text(message["content"]), unsafe_allow_html=True)
                        if message["role"] == "assistant":
                            st.caption(t("chat.numbers", numbers=", ".join(message.get("nums", []))))

            with st.form("cl-chat-form", clear_on_submit=True):
                st.text_input(t("chat.question"), key="cl_chat_question", label_visibility="collapsed",
                              placeholder=t("chat.placeholder"))
                st.form_submit_button(t("chat.send"), on_click=_submit_form, args=(c,), use_container_width=True)
            if st.session_state["chat"]:
                st.button(t("chat.clear"), on_click=_clear_chat, key="cl-chat-clear", use_container_width=True)
