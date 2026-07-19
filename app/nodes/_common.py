"""
Shared helper used by every analyst node.

`run_template(name, **vars)` loads the YAML template, renders it with
the supplied variables, picks the right LLM tier, invokes the LLM, and
returns the raw text response.

Centralizes the boilerplate that used to be duplicated across all nodes.
"""
from app.llm import get_llm
from app.prompts_engine.loader import load
from app.utils.logger import log_warning
from app.utils.metrics import track, estimate_tokens, cost_usd


def run_template(prompt_name: str, **vars) -> str:
    spec = load(prompt_name)
    prompt = spec.render(**vars)
    llm = get_llm(spec.model)

    with track("llm_call", prompt=prompt_name, model=getattr(spec, "model", "")) as m:
        m["prompt_tokens"] = estimate_tokens(prompt)
        try:
            response = llm.invoke(prompt)
            text = response.content if hasattr(response, "content") else str(response)
        except Exception as e:
            log_warning(f"LLM call failed for {prompt_name}: {e}")
            m["error"] = str(e)[:200]
            m["response_tokens"] = 0
            m["total_tokens"] = m["prompt_tokens"]
            return ""
        m["response_tokens"] = estimate_tokens(text)
        m["total_tokens"] = m["prompt_tokens"] + m["response_tokens"]
        m["cost_usd"] = cost_usd(m["prompt_tokens"], m["response_tokens"])
        return text
