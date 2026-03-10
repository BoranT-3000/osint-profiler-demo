import chromadb
from chromadb.config import Settings
from pathlib import Path
from src.utils.config import Config
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

class PsychologyRAG:
    """RAG system for psychology knowledge using ChromaDB"""
    
    def __init__(self):
        try:
            self.client = chromadb.PersistentClient(
                path=Config.CHROMA_DB_PATH,
                settings=Settings(anonymized_telemetry=False)
            )
            
            self.collection = self.client.get_or_create_collection(
                name="psychology_docs",
                metadata={"hnsw:space": "cosine"}
            )
            
            logger.info(f"✅ ChromaDB initialized ({self.collection.count()} documents)")
        
        except Exception as e:
            logger.error(f"ChromaDB initialization failed: {e}")
            raise
    
    def ingest_documents(self, docs_dir: str = None):
        """
        Ingest psychology documents into ChromaDB
        
        Args:
            docs_dir: Directory containing PDF documents
        """
        if docs_dir is None:
            docs_dir = Config.PSYCH_DOCS_DIR
        
        docs_path = Path(docs_dir)
        
        if not docs_path.exists():
            logger.warning(f"Docs directory not found: {docs_path}")
            return
        
        logger.info(f"📚 Ingesting documents from {docs_path}")
        
        pdf_files = list(docs_path.glob("*.pdf"))
        
        if not pdf_files:
            logger.warning("No PDF files found")
            return
        
        try:
            from pypdf import PdfReader
        except ImportError:
            logger.error("pypdf not installed. Run: uv pip install pypdf")
            return
        
        for pdf_file in pdf_files:
            try:
                reader = PdfReader(pdf_file)
                
                for page_num, page in enumerate(reader.pages):
                    text = page.extract_text()
                    
                    if len(text) < 100:
                        continue
                    
                    # Simple chunking
                    chunks = self._chunk_text(text, chunk_size=500)
                    
                    for i, chunk in enumerate(chunks):
                        doc_id = f"{pdf_file.stem}_p{page_num}_c{i}"
                        
                        self.collection.add(
                            documents=[chunk],
                            metadatas=[{
                                "source": pdf_file.name,
                                "page": page_num,
                                "chunk": i
                            }],
                            ids=[doc_id]
                        )
                
                logger.info(f"✓ Ingested: {pdf_file.name}")
            
            except Exception as e:
                logger.warning(f"✗ Failed to ingest {pdf_file.name}: {e}")
        
        logger.info(f"✅ Ingestion complete: {self.collection.count()} total chunks")
    
    def retrieve(self, query: str, n_results: int = 5) -> dict:
        """
        Retrieve relevant documents
        
        Args:
            query: Search query
            n_results: Number of results to return
        
        Returns:
            Dict with documents and metadata
        """
        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=min(n_results, self.collection.count())
            )
            
            return {
                "documents": results['documents'][0] if results['documents'] else [],
                "metadatas": results['metadatas'][0] if results['metadatas'] else []
            }
        
        except Exception as e:
            logger.error(f"RAG query failed: {e}")
            return {"documents": [], "metadatas": []}
    
    def _chunk_text(self, text: str, chunk_size: int = 500) -> list[str]:
        """Simple text chunking by word count"""
        words = text.split()
        chunks = []
        
        for i in range(0, len(words), chunk_size):
            chunk = ' '.join(words[i:i+chunk_size])
            chunks.append(chunk)
        
        return chunks