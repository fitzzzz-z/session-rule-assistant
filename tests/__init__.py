"""Test package. Isolate optional LLM env so default runs stay offline."""

from tests.support import isolate_llm_env

isolate_llm_env()
