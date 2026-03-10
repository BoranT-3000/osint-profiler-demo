from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from src.utils.config import Config
from src.utils.logger import setup_logger
from src.rag.vector_store import PsychologyRAG

logger = setup_logger(__name__)

class PsychologyProfiler:
    """Groq LLM with RAG for psychological profiling"""
    
    def __init__(self):
        self.llm = ChatGroq(
            api_key=Config.GROQ_API_KEY,
            model="llama-3.3-70b-versatile",
            temperature=0.5
        )
        
        # RAG will be initialized when needed
        self.rag = None
        
        logger.info("✅ Psychology Profiler initialized (Groq + RAG)")
    
    def analyze(self, texts: list, visual_analysis: dict, target_name: str) -> dict:
        """
        Generate psychological profile using RAG
        
        Args:
            texts: List of text content from web
            visual_analysis: Results from Gemini Vision
            target_name: Name of target
        
        Returns:
            Psychological profile (OCEAN traits, patterns)
        """
        
        logger.info(f"🧠 Generating psychological profile for {target_name}...")
        
        # Combine all text data
        if texts:
            combined_text = "\n\n".join([
                t.get('content', '') if isinstance(t, dict) else str(t) 
                for t in texts
            ])
        else:
            combined_text = "No web content available."
        
        visual_text = visual_analysis.get('analysis', 'No visual analysis available.')
        
        # Initialize RAG if needed
        psychology_context = ""
        if self.rag is None:
            try:
                self.rag = PsychologyRAG()
                rag_query = f"personality assessment, Big Five OCEAN traits, behavioral analysis"
                rag_results = self.rag.retrieve(rag_query, n_results=3)
                psychology_context = "\n\n".join(rag_results['documents'])
            except Exception as e:
                logger.warning(f"RAG not available: {e}")
                psychology_context = "Using LLM knowledge without RAG context."
        
        # Prompt
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert psychologist trained in personality assessment using the Big Five (OCEAN) model.

Psychology Research Context:
{psychology_context}

Analyze the provided data and generate a comprehensive psychological profile."""),
            ("human", """Target: {target_name}

**Visual Analysis (from images):**
{visual_analysis}

**Web Content (from online sources):**
{web_content}

Generate a detailed psychological profile with:

1. **Big Five (OCEAN) Traits** - Score each 1-10 with justification:
   - **Openness to Experience**: Creativity, curiosity, unconventional thinking
   - **Conscientiousness**: Organization, discipline, goal-orientation
   - **Extraversion**: Social energy, assertiveness, enthusiasm
   - **Agreeableness**: Compassion, cooperation, trust
   - **Neuroticism**: Emotional stability, anxiety, stress response

2. **Behavioral Patterns**:
   - Communication style (formal/informal, direct/indirect)
   - Social behavior (group preference, leadership traits)
   - Decision-making patterns (analytical/intuitive, risk-taking)

3. **Key Insights**:
   - Strengths and positive traits
   - Potential vulnerabilities or areas of concern
   - Recommendations for engagement or security assessment

Provide concrete evidence from the data for each conclusion. Format response as structured JSON.""")
        ])
        
        # Generate profile
        try:
            chain = prompt | self.llm
            response = chain.invoke({
                "psychology_context": psychology_context,
                "target_name": target_name,
                "visual_analysis": visual_text,
                "web_content": combined_text[:5000]  # Limit context
            })
            
            return {
                "status": "success",
                "profile": response.content,
                "rag_used": self.rag is not None
            }
        
        except Exception as e:
            logger.error(f"Profile generation failed: {e}")
            return {
                "status": "error",
                "error": str(e)
            }