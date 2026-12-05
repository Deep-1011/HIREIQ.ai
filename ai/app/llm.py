"""Thin wrapper over the Anthropic SDK with structured output, streaming, retries and usage logging.

Set LLM_PROVIDER=fake to run everything offline: callers pass a `fake` function that produces a
deterministic heuristic answer, which keeps tests and CI free of API keys.
"""

import time
from collections.abc import Callable, Iterator
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .config import settings
from .tracing import observe, update_generation
from .usage import Usage, record

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


_client = None


def _anthropic():
    global _client
    if _client is None:
        import anthropic

        # The SDK retries 429/5xx itself (max_retries); the timeout is our LLM fallback trigger.
        _client = anthropic.Anthropic(timeout=settings.llm_timeout_s, max_retries=2)
    return _client


def _check_stop(message) -> None:
    if message.stop_reason == "refusal":
        raise LLMError("The model declined this request")
    if message.stop_reason == "max_tokens":
        raise LLMError("The model ran out of output tokens")


@observe(as_type="generation")
def structured(
    schema: type[T],
    system: str,
    prompt: str,
    *,
    purpose: str,
    fake: Callable[[], T],
    max_tokens: int = 8000,
    retries: int = 2,
    candidate_id: str | None = None,
    job_id: str | None = None,
) -> tuple[T, Usage]:
    """Return a validated `schema` instance. Re-asks the model with the validation error on failure."""
    usage = Usage(purpose=purpose, model=settings.llm_model, candidate_id=candidate_id, job_id=job_id)
    if settings.llm_provider == "fake":
        usage.model = "fake"
        result = fake()
        record(usage.finalize())
        return result, usage

    import anthropic

    messages = [{"role": "user", "content": prompt}]
    last_error: Exception | None = None
    for attempt in range(1, retries + 2):
        usage.attempts = attempt
        start = time.perf_counter()
        try:
            response = _anthropic().messages.parse(
                model=settings.llm_model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
                output_format=schema,
                output_config={"effort": settings.llm_effort},
            )
        except anthropic.APITimeoutError as e:
            last_error = e
            continue
        except anthropic.APIStatusError as e:
            usage.ok = False
            record(usage.finalize())
            raise LLMError(f"Anthropic API error {e.status_code}") from e
        except ValidationError as e:  # schema-valid JSON that fails our extra validators
            last_error = e
            messages = messages[:1] + [
                {"role": "user", "content": f"{prompt}\n\nYour previous answer failed validation: {e}. Fix it."}
            ]
            continue
        finally:
            usage.latency_ms += int((time.perf_counter() - start) * 1000)

        usage.input_tokens += response.usage.input_tokens
        usage.output_tokens += response.usage.output_tokens
        try:
            _check_stop(response)
            if response.parsed_output is None:
                raise LLMError("No structured output returned")
            result = schema.model_validate(response.parsed_output.model_dump())
        except (LLMError, ValidationError) as e:
            last_error = e
            continue
        record(usage.finalize())
        update_generation(
            model=settings.llm_model,
            usage_details={"input": usage.input_tokens, "output": usage.output_tokens},
            cost_details={"total": usage.cost_usd},
        )
        return result, usage

    usage.ok = False
    record(usage.finalize())
    raise LLMError(f"Structured output failed after {usage.attempts} attempts: {last_error}")


def stream_text(
    system: str,
    prompt: str,
    *,
    purpose: str,
    fake: Callable[[], str],
    max_tokens: int = 4000,
    job_id: str | None = None,
) -> Iterator[str | Usage]:
    """Yield text chunks, then a final Usage object."""
    usage = Usage(purpose=purpose, model=settings.llm_model, job_id=job_id)
    if settings.llm_provider == "fake":
        usage.model = "fake"
        for word in fake().split(" "):
            yield word + " "
        record(usage.finalize())
        yield usage
        return

    start = time.perf_counter()
    try:
        with _anthropic().messages.stream(
            model=settings.llm_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": settings.llm_effort},
        ) as stream:
            yield from stream.text_stream
            final = stream.get_final_message()
        _check_stop(final)
        usage.input_tokens = final.usage.input_tokens
        usage.output_tokens = final.usage.output_tokens
    except Exception:
        usage.ok = False
        raise
    finally:
        usage.latency_ms = int((time.perf_counter() - start) * 1000)
        record(usage.finalize())
    yield usage
