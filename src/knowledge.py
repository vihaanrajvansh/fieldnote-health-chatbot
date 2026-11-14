import asyncio
import json
import math
from pathlib import Path
from typing import Any

KNOWLEDGE_PATH = Path(__file__).resolve().parents[1] / "data" / "health_knowledge.json"
EMBEDDING_MODEL = "@cf/baai/bge-m3"
MIN_SIMILARITY = 0.35


def load_health_knowledge(path: Path = KNOWLEDGE_PATH) -> list[dict[str, Any]]:
	with path.open(encoding="utf-8") as knowledge_file:
		documents = json.load(knowledge_file)
	if not isinstance(documents, list):
		raise ValueError("Health knowledge must be a list of source documents.")
	return documents


def cosine_similarity(left: list[float], right: list[float]) -> float:
	if len(left) != len(right) or not left:
		return 0.0
	left_norm = math.sqrt(sum(value * value for value in left))
	right_norm = math.sqrt(sum(value * value for value in right))
	if not left_norm or not right_norm:
		return 0.0
	return sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)


class HealthKnowledgeIndex:
	def __init__(
		self,
		*,
		path: Path = KNOWLEDGE_PATH,
		documents: list[dict[str, Any]] | None = None,
		min_similarity: float = MIN_SIMILARITY,
	) -> None:
		self.path = path
		self.documents = documents
		self.min_similarity = min_similarity
		self._cached_contexts: tuple[str, ...] | None = None
		self._document_vectors: list[list[float]] = []
		self._embedding_lock = asyncio.Lock()

	def _load_documents(self) -> list[dict[str, Any]]:
		return self.documents if self.documents is not None else load_health_knowledge(self.path)

	@staticmethod
	def _context_for(document: dict[str, Any]) -> str:
		keywords = ", ".join(document.get("keywords", []))
		return f"{document.get('title', '')}\n{keywords}\n{document.get('text', '')}"

	async def retrieve(self, query: str, client: Any, limit: int = 3) -> list[dict[str, Any]]:
		if not query.strip() or limit <= 0:
			return []
		documents = self._load_documents()
		if not documents:
			return []
		contexts = tuple(self._context_for(document) for document in documents)

		async with self._embedding_lock:
			if contexts != self._cached_contexts:
				response = await client.embeddings.create(model=EMBEDDING_MODEL, input=list(contexts))
				ordered_vectors: list[list[float] | None] = [None] * len(contexts)
				for item in response.data:
					ordered_vectors[item.index] = item.embedding
				if any(vector is None for vector in ordered_vectors):
					raise ValueError("Embedding response did not contain every health source.")
				self._document_vectors = [vector for vector in ordered_vectors if vector is not None]
				self._cached_contexts = contexts

		query_response = await client.embeddings.create(model=EMBEDDING_MODEL, input=query)
		query_vector = query_response.data[0].embedding
		scored_documents = [
			(cosine_similarity(query_vector, document_vector), index, document)
			for index, (document, document_vector) in enumerate(zip(documents, self._document_vectors))
		]
		scored_documents.sort(key=lambda result: result[0], reverse=True)
		return [
			document
			for similarity, _, document in scored_documents[:limit]
			if similarity >= self.min_similarity
		]


health_knowledge_index = HealthKnowledgeIndex()
import json
import re
from pathlib import Path
from typing import Any

KNOWLEDGE_PATH = Path(__file__).resolve().parents[1] / "data" / "health_knowledge.json"
TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
STOP_WORDS = {
	"a", "about", "and", "are", "can", "do", "for", "give", "how", "i", "in",
	"is", "it", "me", "of", "on", "should", "some", "that", "the", "there",
	"to", "what", "when", "with", "you", "your",
}


def load_health_knowledge(path: Path = KNOWLEDGE_PATH) -> list[dict[str, Any]]:
	with path.open(encoding="utf-8") as knowledge_file:
		documents = json.load(knowledge_file)
	if not isinstance(documents, list):
		raise ValueError("Health knowledge must be a list of source documents.")
	return documents


def _terms(text: str) -> set[str]:
	return {
		token
		for token in TOKEN_PATTERN.findall(text.lower())
		if len(token) > 1 and token not in STOP_WORDS
	}


def retrieve_health_knowledge(
	query: str,
	*,
	documents: list[dict[str, Any]] | None = None,
	limit: int = 3,
) -> list[dict[str, Any]]:
	if limit <= 0:
		return []
	query_terms = _terms(query)
	if not query_terms:
		return []

	sources = documents if documents is not None else load_health_knowledge()
	scored_sources = []
	for document in sources:
		searchable_text = " ".join(
			[
				document.get("title", ""),
				document.get("text", ""),
				" ".join(document.get("keywords", [])),
			]
		)
		matched_terms = query_terms & _terms(searchable_text)
		if matched_terms:
			scored_sources.append((len(matched_terms), document))

	scored_sources.sort(key=lambda result: result[0], reverse=True)
	return [document for _, document in scored_sources[:limit]]