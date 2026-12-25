from llama_index.core.embeddings import BaseEmbedding
from llama_index.core.llms import MockLLM
from pydantic import PrivateAttr
from sklearn.feature_extraction.text import HashingVectorizer


class OfflineEmbedding(BaseEmbedding):
    """Deterministic lexical Mock Provider, not a trained semantic model."""

    model_name: str = "mock-char-hash-v1"
    _dense: HashingVectorizer = PrivateAttr()
    _sparse: HashingVectorizer = PrivateAttr()

    def __init__(self) -> None:
        super().__init__()
        options = {"analyzer": "char", "ngram_range": (1, 3), "alternate_sign": False}
        self._dense = HashingVectorizer(n_features=256, **options)
        self._sparse = HashingVectorizer(n_features=65536, **options)

    def _get_text_embedding(self, text: str) -> list[float]:
        return self._dense.transform([text]).toarray()[0].tolist()

    def _get_query_embedding(self, query: str) -> list[float]:
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        return self._get_query_embedding(query)

    def sparse(self, texts: list[str]) -> tuple[list[list[int]], list[list[float]]]:
        matrix = self._sparse.transform(texts)
        return ([row.indices.tolist() for row in matrix], [row.data.tolist() for row in matrix])

    def rerank(self, question: str, nodes: list, top_k: int) -> list:
        # Offline lexical reranking uses sklearn, with an evidence threshold.
        query = self._sparse.transform([question])
        ranked = []
        for node in nodes:
            score = float(
                (self._sparse.transform([node.node.get_content()]) @ query.T).toarray()[0, 0]
            )
            if score >= 0.08:
                node.score = score
                ranked.append(node)
        return sorted(ranked, key=lambda item: item.score, reverse=True)[:top_k]


def offline_llm() -> MockLLM:
    return MockLLM(max_tokens=64)
