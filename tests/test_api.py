import asyncio
from types import SimpleNamespace

import src.api as api
from src.knowledge import HealthKnowledgeIndex, load_health_knowledge
from src.api import ChatRequest, ChatTurn, build_messages


class FakeEmbeddingClient:
	def __init__(self, document_vectors: list[list[float]], query_vector: list[float]) -> None:
		self.document_vectors = document_vectors
		self.query_vector = query_vector
		self.embeddings = self

	async def create(self, *, model: str, input: str | list[str]):
		vectors = self.document_vectors if isinstance(input, list) else [self.query_vector]
		return SimpleNamespace(
			data=[SimpleNamespace(index=index, embedding=vector) for index, vector in enumerate(vectors)]
		)


def test_health_prompt_has_clear_medical_safety_limits() -> None:
	request = ChatRequest(message="What could cause a headache?")

	messages = build_messages(request)

	assert "health and fitness information assistant" in messages[0]["content"]
	assert "relevant to people in India" in messages[0]["content"]
	assert "never diagnose, rule out a condition" in messages[0]["content"]
	assert "local emergency services" in messages[0]["content"]
	assert "Do not assess medical images" in messages[0]["content"]
	assert "does not cover it" in messages[0]["content"]
	assert messages[-1] == {"role": "user", "content": "What could cause a headache?"}


def test_chat_history_is_preserved_before_current_message() -> None:
	request = ChatRequest(
		message="Can you suggest a simple bedtime routine?",
		history=[ChatTurn(role="user", content="I want to sleep better."), ChatTurn(role="assistant", content="What usually disrupts your sleep?")],
	)

	messages = build_messages(request)

	assert messages[1:] == [
		{"role": "user", "content": "I want to sleep better."},
		{"role": "assistant", "content": "What usually disrupts your sleep?"},
		{"role": "user", "content": "Can you suggest a simple bedtime routine?"},
	]


def test_semantic_retrieval_finds_sleep_for_a_paraphrased_question() -> None:
	documents = [
		{"title": "WHO activity", "text": "Weekly movement guidance."},
		{"title": "CDC sleep", "text": "Sleep quality and bedtime habits."},
	]
	client = FakeEmbeddingClient([[1.0, 0.0], [0.0, 1.0]], [0.0, 1.0])
	index = HealthKnowledgeIndex(documents=documents)

	references = asyncio.run(index.retrieve("Why do I feel unrestored in the morning?", client))

	assert [reference["title"] for reference in references] == ["CDC sleep"]


def test_semantic_retrieval_rejects_dissimilar_sources() -> None:
	documents = [{"title": "WHO activity", "text": "Weekly movement guidance."}]
	client = FakeEmbeddingClient([[1.0, 0.0]], [0.0, 1.0])
	index = HealthKnowledgeIndex(documents=documents)

	assert asyncio.run(index.retrieve("How do I write a Python function?", client)) == []


def test_knowledge_library_covers_sleep_nutrition_strength_and_protein() -> None:
	titles = {document["title"] for document in load_health_knowledge()}

	assert "CDC: About Sleep" in titles
	assert "WHO: Healthy diet" in titles
	assert "NHS: Strength exercises" in titles
	assert "ISSN Position Stand: protein and exercise (2017)" in titles


def test_six_pack_protein_answer_is_grounded_and_not_promised() -> None:
	protein_source = next(
		document for document in load_health_knowledge()
		if document["title"] == "ISSN Position Stand: protein and exercise (2017)"
	)
	messages = build_messages(
		ChatRequest(message="Exactly how much protein for a six-pack?"),
		[protein_source],
	)
	system_message = messages[0]["content"]

	assert "1.4 to 2.0 grams" in system_message
	assert "state the source's scope and cite it" in system_message
	assert "Never promise a particular body shape" in system_message


def test_retrieved_guidance_and_source_are_added_to_model_request() -> None:
	activity_source = next(
		document for document in load_health_knowledge()
		if document["title"] == "WHO Guidelines on Physical Activity and Sedentary Behaviour (2020): Adults"
	)
	messages = build_messages(
		ChatRequest(message="How much exercise should adults do each week?"),
		[activity_source],
	)

	assert "150 to 300 minutes" in messages[0]["content"]
	assert "WHO Guidelines on Physical Activity" in messages[0]["content"]
	assert "cite its title and URL" in messages[0]["content"]


def test_chat_returns_the_model_reply(monkeypatch) -> None:
	monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "test-key")
	monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "test-account-id")
	monkeypatch.setenv("CLOUDFLARE_MODEL", "test-model")

	async def no_references(query, client):
		return []

	monkeypatch.setattr(api.health_knowledge_index, "retrieve", no_references)
	request_details = {}

	class FakeCompletions:
		async def create(self, **kwargs):
			request_details.update(kwargs)
			return SimpleNamespace(
				choices=[SimpleNamespace(message=SimpleNamespace(content="A reply from the model"))]
			)

	class FakeClient:
		def __init__(self, *, api_key, base_url):
			request_details["api_key"] = api_key
			request_details["base_url"] = base_url
			self.chat = SimpleNamespace(completions=FakeCompletions())

	monkeypatch.setattr(api, "AsyncOpenAI", FakeClient)
	result = asyncio.run(api.chat(ChatRequest(message="How can I build a walking habit?")))

	assert result == {"reply": "A reply from the model"}
	assert request_details["model"] == "test-model"
	assert request_details["base_url"] == (
		"https://api.cloudflare.com/client/v4/accounts/test-account-id/ai/v1"
	)
	assert request_details["messages"][-1] == {
		"role": "user",
		"content": "How can I build a walking habit?",
	}


