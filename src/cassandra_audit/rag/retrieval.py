import hashlib
import json
import re
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from threading import Lock
from uuid import NAMESPACE_URL, uuid5

from . import corpus
from .corpus import CACHE, Chunk, load_corpus

EMBEDDER = "BAAI/bge-small-en-v1.5"
EMBEDDER_REV = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
RERANKER = "cross-encoder/ms-marco-MiniLM-L6-v2"
RERANKER_REV = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
QUERY_PROMPT = "Represent this sentence for searching relevant passages: "
POOL_SIZE = 20


class Hit(Chunk):
    score: float


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def fuse(dense: list[Hit], lexical: list[Hit], limit: int) -> list[Hit]:
    scores: dict[str, float] = defaultdict(float)
    hits = {}
    for ranking in (dense, lexical):
        for rank, hit in enumerate(ranking, 1):
            scores[hit.id] += 1 / (60 + rank)
            hits[hit.id] = hit
    ids = sorted(scores, key=lambda key: (-scores[key], key))[:limit]
    return [hits[key].model_copy(update={"score": scores[key]}) for key in ids]


def embedder(cache: Path):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDER, revision=EMBEDDER_REV, cache_folder=str(cache / "models"),
                               device="cpu", trust_remote_code=False, token=False,
                               model_kwargs={"use_safetensors": True})


def cross_encoder(cache: Path):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(RERANKER, revision=RERANKER_REV, cache_folder=str(cache / "models"),
                        device="cpu", trust_remote_code=False, token=False, max_length=384,
                        model_kwargs={"use_safetensors": True})


def index_path(cache: Path) -> Path:
    signature = hashlib.sha256(Path(corpus.__file__).read_bytes())
    signature.update(f"\0{EMBEDDER}\0{EMBEDDER_REV}".encode())
    return cache / f"index-v1-{signature.hexdigest()[:12]}"


def read_chunks(index: Path) -> list[Chunk]:
    try:
        rows = json.loads((index / "chunks.json").read_text(encoding="utf-8"))
        return [Chunk.model_validate(row) for row in rows] if isinstance(rows, list) else []
    except (OSError, ValueError, RecursionError):
        return []


class Index:
    def __init__(self, cache: Path = CACHE):
        import portalocker
        from rank_bm25 import BM25Okapi

        self.cache = cache
        self.path = index_path(cache)
        self.path.mkdir(parents=True, exist_ok=True)
        self.model = embedder(cache)
        self.reranker = None
        self.disk_lock = portalocker.Lock(self.path / "index.lock", timeout=300)
        manifest = self.path / "chunks.json"
        with self.disk_lock:
            chunks = read_chunks(self.path)
            with self._client() as db:
                ready = chunks and db.collection_exists("chunks") and db.count("chunks").count == len(chunks)
                if not ready:
                    chunks = load_corpus(cache)
                    self._build(db, chunks)
            if not ready:
                pending = manifest.with_suffix(".tmp")
                pending.write_text(json.dumps([chunk.model_dump() for chunk in chunks], ensure_ascii=False),
                                   encoding="utf-8")
                pending.replace(manifest)
        self.chunks = {chunk.id: chunk for chunk in chunks}
        self.bm25 = BM25Okapi([tokens(self.passage(chunk)) for chunk in chunks])

    @staticmethod
    def passage(chunk: Chunk) -> str:
        return f"{chunk.title}\n{chunk.text}"

    def _client(self):
        from qdrant_client import QdrantClient

        return closing(QdrantClient(path=str(self.path / "qdrant")))

    def _build(self, db, chunks: list[Chunk]) -> None:
        from qdrant_client.models import Distance, PointStruct, VectorParams

        vectors = self.model.encode([self.passage(chunk) for chunk in chunks], normalize_embeddings=True,
                                    show_progress_bar=False).tolist()
        if db.collection_exists("chunks"):
            db.delete_collection("chunks")
        db.create_collection("chunks", vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE))
        db.upsert("chunks", [PointStruct(id=str(uuid5(NAMESPACE_URL, chunk.id)), vector=vector,
                                         payload={"id": chunk.id}) for chunk, vector in zip(chunks, vectors)])

    def hit(self, key: str, score: float) -> Hit:
        return Hit(**self.chunks[key].model_dump(), score=float(score))

    def dense(self, query: str, limit: int) -> list[Hit]:
        vector = self.model.encode(QUERY_PROMPT + query, normalize_embeddings=True,
                                   show_progress_bar=False).tolist()
        with self.disk_lock, self._client() as db:
            points = db.query_points("chunks", query=vector, limit=limit, with_payload=True).points
        return [self.hit(point.payload["id"], point.score) for point in points]

    def lexical(self, query: str, limit: int) -> list[Hit]:
        words = tokens(query)
        scores = {key: score for key, score, frequencies in
                  zip(self.chunks, self.bm25.get_scores(words), self.bm25.doc_freqs)
                  if any(word in frequencies for word in words)}
        ids = sorted(scores, key=lambda key: (-scores[key], key))[:limit]
        return [self.hit(key, scores[key]) for key in ids]

    def rerank(self, query: str, hits: list[Hit]) -> list[Hit]:
        if not hits:
            return []
        if self.reranker is None:
            self.reranker = cross_encoder(self.cache)
        pairs = [(query, self.passage(hit)) for hit in hits]
        scores = self.reranker.predict(pairs, show_progress_bar=False)
        hits = [hit.model_copy(update={"score": float(score)}) for hit, score in zip(hits, scores)]
        return sorted(hits, key=lambda hit: -hit.score)


_index: Index | None = None
_lock = Lock()


def search(query: str, k: int = 5, rerank: bool = True) -> list[Hit]:
    """Return up to k supporting passages, ordered by descending relevance."""
    global _index
    if k <= 0 or not query.strip():
        return []
    with _lock:
        if _index is None:
            _index = Index()
        depth = max(k, POOL_SIZE)
        hits = fuse(_index.dense(query, depth), _index.lexical(query, depth), depth)
        if rerank:
            hits = _index.rerank(query, hits)
    return hits[:k]
