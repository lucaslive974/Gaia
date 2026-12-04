from collections.abc import Callable

from pyingestion.core.ports import TransformStream


class ChunkerTransformStream(TransformStream[str, list[dict[str, object]]]):
    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 100,
        embedder: Callable[[str], list[float]] | None = None,
        device: str | None = None,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.device = device
        if embedder is not None:
            self.embedder = embedder
        else:
            try:
                from sentence_transformers import SentenceTransformer

                self._model: SentenceTransformer | None = None

                def sentence_transformer_embedder(text: str) -> list[float]:
                    if self._model is None:
                        self._model = SentenceTransformer(
                            "all-MiniLM-L6-v2", device=self.device
                        )
                    emb = self._model.encode(text)
                    if hasattr(emb, "tolist"):
                        return [float(x) for x in emb.tolist()]
                    return [float(x) for x in emb]

                self.embedder = sentence_transformer_embedder
            except ImportError as e:
                raise ImportError(
                    "The 'sentence-transformers' package is required for embeddings. "
                    "Please install it using 'pip install pyingestion[rag]'."
                ) from e

    def transform(self, data: str) -> list[dict[str, object]]:
        chunks = self._chunk_text(data)
        results: list[dict[str, object]] = []
        for i, chunk in enumerate(chunks):
            embedding = self.embedder(chunk)
            results.append(
                {
                    "chunk_index": i,
                    "text": chunk,
                    "embedding": embedding,
                    "metadata": {
                        "length": len(chunk),
                    },
                }
            )
        return results

    def _chunk_text(self, text: str) -> list[str]:
        if not text:
            return []
        chunks = []
        start = 0
        text_len = len(text)
        while start < text_len:
            end = start + self.chunk_size
            chunks.append(text[start:end])
            start += self.chunk_size - self.chunk_overlap
            if start >= text_len or (end >= text_len):
                break
        return chunks
