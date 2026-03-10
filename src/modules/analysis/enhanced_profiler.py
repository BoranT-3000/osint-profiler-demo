"""
Enhanced Psychology Profiler with RAG, Evidence-Based Scoring, and Citations
"""

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from typing import Dict, List
import json
import re
from src.utils.config import Config
from src.utils.logger import setup_logger
from src.rag.enhanced_vector_store import EnhancedPsychologyRAG

logger = setup_logger(__name__)


class EnhancedPsychologyProfiler:
    """
    Advanced psychology profiler with:
    - Multi-query RAG (separate queries for each OCEAN trait)
    - Evidence-based scoring with citations
    - Confidence quantification
    - Contradictory evidence handling
    """

    def __init__(self):
        self.llm = ChatGroq(
            api_key=Config.GROQ_API_KEY,
            model="llama-3.3-70b-versatile",
            temperature=0.3  # Lower temp for more factual responses
        )

        # Initialize enhanced RAG
        self.rag = None
        try:
            self.rag = EnhancedPsychologyRAG()
            logger.info("✅ Enhanced Psychology Profiler initialized (Groq + RAG)")
        except Exception as e:
            logger.warning(f"RAG initialization failed: {e}")
            logger.info("✅ Enhanced Psychology Profiler initialized (Groq only, no RAG)")

    def analyze(self, texts: List[Dict], visual_analysis: Dict, target_name: str) -> Dict:
        """
        Generate evidence-based psychological profile

        Args:
            texts: Web content (list of dicts with 'content' key)
            visual_analysis: Gemini vision results
            target_name: Target person name

        Returns:
            Comprehensive profile with citations and confidence scores
        """
        logger.info(f"🧠 Generating enhanced profile for {target_name}...")

        # Combine text data
        combined_text = self._combine_texts(texts)
        visual_text = visual_analysis.get('analysis', 'No visual analysis available.')

        # Perform trait-specific RAG retrieval
        trait_contexts = self._retrieve_trait_specific_context()

        # Generate profile for each OCEAN trait
        ocean_profiles = {}
        for trait in ['Openness', 'Conscientiousness', 'Extraversion', 'Agreeableness', 'Neuroticism']:
            ocean_profiles[trait] = self._analyze_single_trait(
                trait=trait,
                combined_text=combined_text,
                visual_text=visual_text,
                rag_context=trait_contexts.get(trait, ""),
                target_name=target_name
            )

        # Generate overall summary
        overall_summary = self._generate_overall_summary(
            ocean_profiles=ocean_profiles,
            target_name=target_name
        )

        # Calculate aggregate confidence
        avg_confidence = sum(p['confidence'] for p in ocean_profiles.values()) / len(ocean_profiles)

        return {
            "status": "success",
            "profile": self._format_profile(ocean_profiles, overall_summary),
            "ocean_scores": {trait: p['score'] for trait, p in ocean_profiles.items()},
            "ocean_confidence": {trait: p['confidence'] for trait, p in ocean_profiles.items()},
            "average_confidence": avg_confidence,
            "citations": self._extract_citations(ocean_profiles),
            "rag_used": self.rag is not None
        }

    def _combine_texts(self, texts: List) -> str:
        """Combine web content into single string"""
        if not texts:
            return "No web content available."

        combined = []
        for t in texts:
            if isinstance(t, dict):
                content = t.get('content', '')
            else:
                content = str(t)

            if content:
                combined.append(content)

        return "\n\n".join(combined)[:8000]  # Limit to avoid token overflow

    def _retrieve_trait_specific_context(self) -> Dict[str, str]:
        """
        Retrieve RAG context specific to each OCEAN trait

        Returns:
            Dictionary mapping trait name -> RAG context string
        """
        if not self.rag:
            return {}

        trait_contexts = {}

        try:
            # Multi-query retrieval
            traits = ['openness', 'conscientiousness', 'extraversion', 'agreeableness', 'neuroticism']
            results = self.rag.trait_specific_retrieval(traits, n_results_per_trait=3)

            for trait, data in results.items():
                if data['documents']:
                    # Format context with citations
                    context_parts = []
                    for doc, meta in zip(data['documents'], data['metadatas']):
                        source = meta.get('source', 'Unknown')
                        page = meta.get('page', 0)
                        citation = f"[{source}, p.{page}]"
                        context_parts.append(f"{doc}\n{citation}")

                    trait_contexts[trait.capitalize()] = "\n\n".join(context_parts)
                else:
                    trait_contexts[trait.capitalize()] = "No specific research context available."

            logger.info(f"📚 Retrieved RAG context for {len(trait_contexts)} traits")

        except Exception as e:
            logger.error(f"RAG retrieval failed: {e}")

        return trait_contexts

    def _analyze_single_trait(self, trait: str, combined_text: str, visual_text: str,
                              rag_context: str, target_name: str) -> Dict:
        """
        Analyze a single OCEAN trait with evidence

        Returns:
            {
                'score': int (1-10),
                'confidence': float (0-1),
                'evidence': str,
                'citations': list
            }
        """
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert psychologist analyzing personality trait: {trait}.

Research Context:
{rag_context}

Analyze the provided data and assess this specific trait."""),
            ("human", """Target: {target_name}

**Visual Analysis:**
{visual_analysis}

**Web Content:**
{web_content}

Assess the trait **{trait}** (1-10 scale) based on evidence.

Provide response in this EXACT JSON format:
{{
    "score": <int 1-10>,
    "confidence": <float 0.0-1.0>,
    "evidence": "<concrete observations from data>",
    "citations": ["<source 1>", "<source 2>"],
    "contradictions": "<any conflicting evidence>"
}}

Be objective. Only use evidence present in the data.""")
        ])

        try:
            chain = prompt | self.llm
            response = chain.invoke({
                "trait": trait,
                "rag_context": rag_context,
                "target_name": target_name,
                "visual_analysis": visual_text[:2000],
                "web_content": combined_text[:3000]
            })

            # Parse JSON response
            content = response.content.strip()

            # Extract JSON from markdown code blocks if present
            json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
            if json_match:
                json_str = json_match.group(1)
            else:
                json_str = content

            result = json.loads(json_str)

            # Validate
            if not all(k in result for k in ['score', 'confidence', 'evidence']):
                raise ValueError("Missing required fields in response")

            logger.info(f"  ✅ {trait}: {result['score']}/10 (confidence: {result['confidence']:.2f})")

            return result

        except Exception as e:
            logger.error(f"  ❌ {trait} analysis failed: {e}")
            # Fallback
            return {
                'score': 5,
                'confidence': 0.3,
                'evidence': f"Analysis failed: {str(e)}",
                'citations': [],
                'contradictions': ""
            }

    def _generate_overall_summary(self, ocean_profiles: Dict, target_name: str) -> str:
        """Generate overall personality summary"""

        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are a psychologist summarizing a personality assessment."),
            ("human", """Target: {target_name}

OCEAN Trait Scores:
{ocean_summary}

Write a concise 2-3 sentence overall personality summary highlighting key traits and patterns.""")
        ])

        ocean_summary = "\n".join([
            f"- {trait}: {data['score']}/10 ({data['evidence'][:100]}...)"
            for trait, data in ocean_profiles.items()
        ])

        try:
            chain = prompt | self.llm
            response = chain.invoke({
                "target_name": target_name,
                "ocean_summary": ocean_summary
            })
            return response.content.strip()
        except Exception as e:
            logger.error(f"Summary generation failed: {e}")
            return "Unable to generate summary."

    def _format_profile(self, ocean_profiles: Dict, summary: str) -> str:
        """Format profile as markdown"""

        profile = f"# Psychological Profile\n\n"
        profile += f"**Overall Summary:**\n{summary}\n\n"
        profile += f"---\n\n"

        profile += f"## Big Five (OCEAN) Trait Analysis\n\n"

        for trait, data in ocean_profiles.items():
            score = data['score']
            confidence = data['confidence']
            evidence = data['evidence']
            citations = data.get('citations', [])
            contradictions = data.get('contradictions', '')

            # Score bar
            bar = "█" * score + "░" * (10 - score)

            profile += f"### {trait}: {score}/10\n"
            profile += f"`{bar}` (Confidence: {confidence:.0%})\n\n"
            profile += f"**Evidence:**\n{evidence}\n\n"

            if citations:
                profile += f"**Citations:** {', '.join(citations)}\n\n"

            if contradictions:
                profile += f"**⚠️ Contradictions:** {contradictions}\n\n"

            profile += "---\n\n"

        return profile

    def _extract_citations(self, ocean_profiles: Dict) -> List[str]:
        """Extract all unique citations"""
        all_citations = []
        for data in ocean_profiles.values():
            all_citations.extend(data.get('citations', []))

        return list(set(all_citations))


# ==================== TEST ====================

if __name__ == "__main__":
    profiler = EnhancedPsychologyProfiler()

    # Test analysis
    sample_texts = [
        {"content": "The person shows high creativity and curiosity in their work."},
        {"content": "They are very organized and reliable in completing tasks."}
    ]

    sample_visual = {
        "analysis": "Subject displays confident body language and genuine smiles."
    }

    result = profiler.analyze(sample_texts, sample_visual, "Test Person")

    print("\n📊 PROFILE GENERATED:")
    print(result['profile'][:500])
    print(f"\n🎯 OCEAN Scores: {result['ocean_scores']}")
    print(f"📈 Average Confidence: {result['average_confidence']:.0%}")
    print(f"📚 Citations: {result.get('citations', [])}")
