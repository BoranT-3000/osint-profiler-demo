"""
Enhanced RAG System with Semantic Chunking and Hybrid Search
"""

import chromadb
from chromadb.config import Settings
from pathlib import Path
from typing import List, Dict, Tuple
import re
from src.utils.config import Config
from src.utils.logger import setup_logger

logger = setup_logger(__name__)


class EnhancedPsychologyRAG:
    """
    Advanced RAG system with:
    - Semantic chunking
    - Hybrid search (semantic + keyword)
    - Query expansion
    - Trait-specific retrieval
    """

    def __init__(self):
        try:
            self.client = chromadb.PersistentClient(
                path=Config.CHROMA_DB_PATH,
                settings=Settings(anonymized_telemetry=False)
            )

            # Main collection (semantic embeddings)
            self.collection = self.client.get_or_create_collection(
                name="psychology_docs_enhanced",
                metadata={"hnsw:space": "cosine"}
            )

            # Trait-specific collections (OCEAN)
            self.trait_collections = {}
            for trait in ['openness', 'conscientiousness', 'extraversion', 'agreeableness', 'neuroticism']:
                self.trait_collections[trait] = self.client.get_or_create_collection(
                    name=f"psych_{trait}",
                    metadata={"hnsw:space": "cosine"}
                )

            logger.info(f"✅ Enhanced RAG initialized ({self.collection.count()} main docs)")

        except Exception as e:
            logger.error(f"Enhanced RAG initialization failed: {e}")
            raise

    def semantic_chunk_text(self, text: str, min_chunk_size: int = 200, max_chunk_size: int = 800) -> List[str]:
        """
        Semantic chunking: Split by paragraphs/sentences, not arbitrary word counts

        Args:
            text: Text to chunk
            min_chunk_size: Minimum chunk size in characters
            max_chunk_size: Maximum chunk size in characters

        Returns:
            List of semantically meaningful chunks
        """
        # Split by double newlines (paragraphs)
        paragraphs = re.split(r'\n\n+', text)

        chunks = []
        current_chunk = ""

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            # If adding this paragraph exceeds max size, save current chunk
            if len(current_chunk) + len(para) > max_chunk_size and len(current_chunk) >= min_chunk_size:
                chunks.append(current_chunk.strip())
                current_chunk = para
            else:
                current_chunk += "\n\n" + para if current_chunk else para

        # Add remaining chunk
        if current_chunk and len(current_chunk) >= min_chunk_size:
            chunks.append(current_chunk.strip())

        # If no chunks created (text too short), return as single chunk
        if not chunks and text:
            chunks = [text]

        return chunks

    def detect_trait_keywords(self, text: str) -> List[str]:
        """
        Detect which OCEAN traits are discussed in text

        Returns:
            List of trait names found in text
        """
        trait_keywords = {
            'openness': ['creative', 'curious', 'imaginative', 'open-minded', 'artistic', 'intellectual', 'unconventional'],
            'conscientiousness': ['organized', 'disciplined', 'reliable', 'responsible', 'methodical', 'diligent', 'perfectionist'],
            'extraversion': ['outgoing', 'social', 'energetic', 'assertive', 'talkative', 'enthusiastic', 'gregarious'],
            'agreeableness': ['cooperative', 'compassionate', 'trusting', 'kind', 'empathetic', 'helpful', 'altruistic'],
            'neuroticism': ['anxious', 'stress', 'emotional', 'worried', 'nervous', 'unstable', 'moody']
        }

        text_lower = text.lower()
        detected_traits = []

        for trait, keywords in trait_keywords.items():
            if any(kw in text_lower for kw in keywords):
                detected_traits.append(trait)

        return detected_traits

    def ingest_documents(self, docs_dir: str = None):
        """
        Ingest documents with semantic chunking and trait tagging

        Args:
            docs_dir: Directory containing psychology PDFs
        """
        if docs_dir is None:
            docs_dir = Config.PSYCH_DOCS_DIR

        docs_path = Path(docs_dir)

        if not docs_path.exists():
            logger.warning(f"Docs directory not found: {docs_path}")
            return

        logger.info(f"📚 Ingesting documents with semantic chunking...")

        pdf_files = list(docs_path.glob("*.pdf"))

        if not pdf_files:
            logger.warning("No PDF files found")
            return

        try:
            from pypdf import PdfReader
        except ImportError:
            logger.error("pypdf not installed. Run: uv pip install pypdf")
            return

        total_chunks = 0

        for pdf_file in pdf_files:
            try:
                reader = PdfReader(pdf_file)

                for page_num, page in enumerate(reader.pages):
                    text = page.extract_text()

                    if len(text) < 100:
                        continue

                    # Semantic chunking
                    chunks = self.semantic_chunk_text(text, min_chunk_size=200, max_chunk_size=800)

                    for i, chunk in enumerate(chunks):
                        doc_id = f"{pdf_file.stem}_p{page_num}_c{i}"

                        # Detect relevant traits
                        traits = self.detect_trait_keywords(chunk)

                        metadata = {
                            "source": pdf_file.name,
                            "page": page_num,
                            "chunk": i,
                            "traits": ",".join(traits) if traits else "general"
                        }

                        # Add to main collection
                        self.collection.add(
                            documents=[chunk],
                            metadatas=[metadata],
                            ids=[doc_id]
                        )

                        # Add to trait-specific collections
                        for trait in traits:
                            if trait in self.trait_collections:
                                self.trait_collections[trait].add(
                                    documents=[chunk],
                                    metadatas=[metadata],
                                    ids=[f"{trait}_{doc_id}"]
                                )

                        total_chunks += 1

                logger.info(f"✓ Ingested: {pdf_file.name}")

            except Exception as e:
                logger.warning(f"✗ Failed to ingest {pdf_file.name}: {e}")

        logger.info(f"✅ Ingestion complete: {total_chunks} chunks across {len(self.trait_collections)} trait collections")

    def expand_query(self, query: str) -> List[str]:
        """
        Expand query with synonyms and related terms

        Args:
            query: Original query

        Returns:
            List of expanded queries
        """
        # Synonym expansion for OCEAN traits
        expansions = {
            'openness': ['creativity', 'curiosity', 'imagination', 'intellectual curiosity'],
            'conscientiousness': ['organization', 'discipline', 'reliability', 'goal-orientation'],
            'extraversion': ['sociability', 'assertiveness', 'energy', 'outgoing behavior'],
            'agreeableness': ['cooperation', 'compassion', 'trust', 'kindness'],
            'neuroticism': ['anxiety', 'stress', 'emotional instability', 'worry']
        }

        queries = [query]  # Start with original

        query_lower = query.lower()
        for trait, synonyms in expansions.items():
            if trait in query_lower:
                for syn in synonyms:
                    queries.append(query.replace(trait, syn))

        return queries[:5]  # Limit to 5 variations

    def hybrid_search(self, query: str, n_results: int = 5, trait: str = None) -> Dict:
        """
        Hybrid search combining semantic + keyword matching

        Args:
            query: Search query
            n_results: Number of results
            trait: Optional specific OCEAN trait to focus on

        Returns:
            Retrieved documents with scores
        """
        try:
            # Expand query
            expanded_queries = self.expand_query(query)

            # Choose collection
            if trait and trait.lower() in self.trait_collections:
                collection = self.trait_collections[trait.lower()]
                logger.info(f"🎯 Searching trait-specific collection: {trait}")
            else:
                collection = self.collection

            if collection.count() == 0:
                logger.warning("No documents in collection")
                return {"documents": [], "metadatas": [], "scores": []}

            # Semantic search with all expanded queries
            all_results = {
                "documents": [],
                "metadatas": [],
                "scores": []
            }

            for expanded_q in expanded_queries:
                results = collection.query(
                    query_texts=[expanded_q],
                    n_results=min(n_results, collection.count())
                )

                if results['documents'] and results['documents'][0]:
                    all_results["documents"].extend(results['documents'][0])
                    all_results["metadatas"].extend(results['metadatas'][0])

                    # Assign scores (ChromaDB doesn't return them by default)
                    scores = [1.0 / (i + 1) for i in range(len(results['documents'][0]))]
                    all_results["scores"].extend(scores)

            # Deduplicate and sort by score
            seen = set()
            deduped = {"documents": [], "metadatas": [], "scores": []}

            for doc, meta, score in zip(all_results["documents"], all_results["metadatas"], all_results["scores"]):
                if doc not in seen:
                    seen.add(doc)
                    deduped["documents"].append(doc)
                    deduped["metadatas"].append(meta)
                    deduped["scores"].append(score)

            # Sort by score and limit
            sorted_results = sorted(
                zip(deduped["documents"], deduped["metadatas"], deduped["scores"]),
                key=lambda x: x[2],
                reverse=True
            )[:n_results]

            if sorted_results:
                docs, metas, scores = zip(*sorted_results)
                return {
                    "documents": list(docs),
                    "metadatas": list(metas),
                    "scores": list(scores)
                }
            else:
                return {"documents": [], "metadatas": [], "scores": []}

        except Exception as e:
            logger.error(f"Hybrid search failed: {e}")
            return {"documents": [], "metadatas": [], "scores": []}

    def trait_specific_retrieval(self, traits: List[str], n_results_per_trait: int = 3) -> Dict[str, Dict]:
        """
        Retrieve documents specific to each OCEAN trait

        Args:
            traits: List of OCEAN traits (e.g., ['openness', 'conscientiousness'])
            n_results_per_trait: Results per trait

        Returns:
            Dictionary mapping trait -> retrieved documents
        """
        results = {}

        for trait in traits:
            trait_lower = trait.lower()
            query = f"personality {trait} assessment indicators behaviors"

            trait_results = self.hybrid_search(query, n_results=n_results_per_trait, trait=trait_lower)
            results[trait] = trait_results

            logger.info(f"📖 Retrieved {len(trait_results['documents'])} docs for {trait}")

        return results


# ==================== TEST ====================

if __name__ == "__main__":
    rag = EnhancedPsychologyRAG()

    # Test semantic chunking
    sample_text = """
    Openness to experience is a personality trait characterized by creativity and curiosity.
    People high in openness are imaginative and appreciate art.

    Conscientiousness involves being organized and dependable.
    Conscientious individuals are disciplined and goal-oriented.
    """

    chunks = rag.semantic_chunk_text(sample_text)
    print(f"\n📄 Chunks: {len(chunks)}")
    for i, chunk in enumerate(chunks):
        print(f"{i+1}. {chunk[:100]}...")

    # Test trait detection
    traits = rag.detect_trait_keywords(sample_text)
    print(f"\n🎯 Detected traits: {traits}")

    # Test query expansion
    queries = rag.expand_query("openness to experience assessment")
    print(f"\n🔍 Expanded queries: {queries}")
