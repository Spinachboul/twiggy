"""Optional local language model for discovery. No checkout actions."""

import os
import httpx
from pydantic import BaseModel, Field


class Hint(BaseModel):
    query: str = Field(default="", max_length=60)
    cuisine: str = Field(default="", max_length=40)
    min_spice: int = Field(default=1, ge=1, le=5)
    max_spice: int = Field(default=5, ge=1, le=5)
    clarify: bool = True


def discover(text, names):
    model = os.getenv("OLLAMA_MODEL")
    if not model:
        return {}
    instruction = (
        "Map this food request to search filters. Choose a dish substring from "
        + ", ".join(sorted(names))
        + ". Use clarify=true when vague, unavailable or unclear. "
        "Cuisine choices: South Indian, North Indian, Healthy, Chinese, Seafood, Desserts, Street Food, Biryani. "
        "Leave unused strings empty. Return JSON."
    )
    try:
        response = httpx.post(
            os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat",
            json=dict(
                model=model,
                stream=False,
                format=Hint.model_json_schema(),
                messages=[
                    dict(role="system", content=instruction),
                    dict(role="user", content=text),
                ],
            ),
            timeout=12,
            trust_env=False,
        )
        hint = Hint.model_validate_json(
            response.raise_for_status().json()["message"]["content"]
        )
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return {}
    if hint.clarify or not (hint.query or hint.cuisine):
        return {}
    return hint.model_dump(exclude={"clarify"})
