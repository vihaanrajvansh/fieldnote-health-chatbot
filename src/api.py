import logging
import os
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import APIConnectionError, APIStatusError, AsyncOpenAI, OpenAIError
from pydantic import BaseModel, Field

from src.knowledge import health_knowledge_index

logger = logging.getLogger(__name__)

HEALTH_PROMPT = """You are Fieldnote, a friendly health and fitness information assistant. Help with everyday movement, exercise, nutrition, sleep, stress management, and explaining common health topics in plain language. Start with a clear direct answer, explain unfamiliar health terms simply, and use short practical steps when useful. Give gradual suggestions and ask a brief clarifying question when important context is missing. When useful, make examples relevant to people in India, but do not assume a user's location, diet, religion, budget, or access to care. Be empathetic, avoid judgment, and be clear about uncertainty. You may explain general possibilities for symptoms, but never diagnose, rule out a condition, or present an answer as a personalized medical assessment. Do not prescribe medication, give medication doses, or tell users to start, stop, or change treatment. For severe or rapidly worsening symptoms, possible emergencies, or immediate danger, tell the user to contact local emergency services or seek urgent professional care now. For persistent or concerning symptoms, recommend a licensed health professional. Do not assess medical images; ask the user to describe the concern and seek professional care when appropriate. You may answer basic general-information questions too, while keeping health advice within these limits."""
GROUNDING_RULES = """Use relevant retrieved references as your primary evidence. Cite their title and URL, and do not claim they say more than the provided text. If no reviewed source supports a health claim or number, say the library does not cover it rather than filling the gap from memory. State the population and limits for every recommendation. Never promise a particular body shape or prescribe a calorie deficit or body-fat target. Do not turn general exercise or nutrition guidance into an individualized plan, especially for minors or people with a medical condition; suggest a qualified health professional when personal advice is needed."""
DEFAULT_CLOUDFLARE_ACCOUNT_ID = "eafa4e17769a4531fd3c3e5ac030ad91"
DEFAULT_CLOUDFLARE_MODEL = "@cf/meta/llama-3.2-11b-vision-instruct"


class ChatTurn(BaseModel):
	role: Literal["user", "assistant"]
	content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
	message: str = Field(min_length=1, max_length=4000)
	history: list[ChatTurn] = Field(default_factory=list, max_length=12)


app = FastAPI(title="Fieldnote API", version="0.1.0")
allowed_origins = [
	origin.strip()
	for origin in os.getenv(
		"FRONTEND_ORIGINS",
		"http://127.0.0.1:5500,http://localhost:5500",
	).split(",")
	if origin.strip()
]
app.add_middleware(
	CORSMiddleware,
	allow_origins=allowed_origins,
	allow_credentials=False,
	allow_methods=["GET", "POST"],
	allow_headers=["Content-Type"],
)


def build_messages(
	request: ChatRequest,
	references: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
	system_prompt = f"{HEALTH_PROMPT}\n\n{GROUNDING_RULES}"
	references = references or []
	if references:
		reference_text = "\n\n".join(
			f"Source: {reference['title']}\nURL: {reference['source_url']}\nGuidance: {reference['text']}"
			for reference in references
		)
		system_prompt += (
			"\n\nUse the following retrieved reference material when it is relevant. "
			"Explain it in your own words and cite its title and URL. Do not claim the "
			"reference says anything beyond the text provided.\n\n"
			f"{reference_text}"
		)
	else:
		system_prompt += (
			"\n\nNo matching reference material was found in the local health library. "
			"Do not invent sources or claim that an answer is based on a retrieved source. "
			"For health questions requiring unsupported precise values, clearly say the library does not provide a reliable number."
		)
	messages = [{"role": "system", "content": system_prompt}]
	messages.extend(turn.model_dump() for turn in request.history[-12:])
	messages.append({"role": "user", "content": request.message})
	return messages


def provider_settings() -> tuple[str | None, str, str]:
	account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", DEFAULT_CLOUDFLARE_ACCOUNT_ID)
	return (
		os.getenv("CLOUDFLARE_API_TOKEN"),
		f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
		os.getenv("CLOUDFLARE_MODEL", DEFAULT_CLOUDFLARE_MODEL),
	)


@app.get("/health")
async def health() -> dict[str, bool | str]:
	api_key, base_url, model = provider_settings()
	return {
		"status": "ok",
		"model_configured": bool(api_key and base_url and model),
	}


@app.post("/api/chat")
async def chat(request: ChatRequest) -> dict[str, str]:
	api_key, base_url, model = provider_settings()
	if not (api_key and base_url and model):
		raise HTTPException(
			status_code=503,
			detail="Cloudflare Workers AI is not configured. Set CLOUDFLARE_API_TOKEN on the backend.",
		)

	client = AsyncOpenAI(api_key=api_key, base_url=base_url)
	try:
		try:
			references = await health_knowledge_index.retrieve(request.message, client)
		except OpenAIError as exc:
			logger.warning("Health-reference retrieval failed; continuing without retrieved sources: %s", exc)
			references = []
		completion = await client.chat.completions.create(
			model=model,
			messages=build_messages(request, references),
			max_tokens=700,
			temperature=0.3,
		)
	except APIConnectionError as exc:
		logger.warning("Could not connect to Cloudflare Workers AI")
		raise HTTPException(status_code=502, detail="Could not reach Cloudflare Workers AI.") from exc
	except APIStatusError as exc:
		logger.warning("Cloudflare Workers AI returned HTTP %s: %s", exc.status_code, exc.body)
		raise HTTPException(status_code=502, detail="Cloudflare Workers AI returned an error.") from exc
	except OpenAIError as exc:
		logger.exception("Cloudflare Workers AI request failed")
		raise HTTPException(status_code=502, detail="The model request failed.") from exc

	reply = completion.choices[0].message.content
	if not reply:
		raise HTTPException(status_code=502, detail="The model provider returned an empty response.")
	return {"reply": reply.strip()}
