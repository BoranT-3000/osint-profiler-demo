from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
import base64
from pathlib import Path
from src.utils.config import Config
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

class VisualAnalysisAgent:
    """Gemini 2.5 Flash Vision agent for psychological image analysis"""
    
    def __init__(self):
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash",  # 🔥 Gemini 2.5 Flash
            google_api_key=Config.GEMINI_API_KEY,
            temperature=0.3
        )
        
        logger.info("✅ Visual Agent initialized (Gemini 2.5 Flash)")
    
    def analyze(self, image_paths: list[str], target_name: str) -> dict:
        """
        Analyze images using Gemini Vision for psychological insights
        
        Args:
            image_paths: List of image file paths
            target_name: Name of person being analyzed
        
        Returns:
            Dictionary with comprehensive visual analysis
        """
        
        if not image_paths:
            logger.warning("No images provided for analysis")
            return {
                "status": "no_images", 
                "analysis": "No images were provided for visual analysis."
            }
        
        logger.info(f"🔍 Analyzing {len(image_paths)} images with Gemini 2.5 Flash...")
        
        # Prepare images (max 10 to avoid token limits)
        image_data = []
        for img_path in image_paths[:10]:
            try:
                with open(img_path, "rb") as f:
                    image_bytes = f.read()
                    image_data.append({
                        "type": "image_url",
                        "image_url": f"data:image/jpeg;base64,{base64.b64encode(image_bytes).decode()}"
                    })
                logger.debug(f"✓ Loaded image: {Path(img_path).name}")
            except Exception as e:
                logger.warning(f"✗ Failed to load image {img_path}: {e}")
        
        if not image_data:
            return {
                "status": "no_valid_images",
                "analysis": "Failed to load any images for analysis."
            }
        
        # Comprehensive psychology prompt
        prompt = f"""You are an expert psychologist specializing in visual behavior analysis and personality assessment.

Analyze the provided images of **{target_name}** and provide a comprehensive psychological evaluation.

## Analysis Framework:

### 1. Facial Expression Analysis
- Identify dominant emotions across all images
- Analyze micro-expressions and their authenticity
- Assess emotional range and consistency
- Note any discrepancies between stated and displayed emotions

### 2. Body Language Assessment
- Posture: Open vs. closed, confident vs. defensive
- Gestures: Natural vs. controlled, expressive vs. reserved
- Physical presence: Comfortable vs. uncomfortable in various settings
- Proximity patterns in social situations

### 3. Environmental Context
- Settings reveal lifestyle preferences and values
- Social situations: Alone, small groups, large gatherings
- Professional vs. casual environments
- Consistency across different contexts

### 4. Big Five (OCEAN) Personality Indicators

**Openness to Experience:**
- Creative/artistic environments
- Diverse experiences and activities
- Unconventional vs. traditional settings
- Intellectual curiosity signals

**Conscientiousness:**
- Organization and professionalism visible in settings
- Attention to detail in appearance
- Consistency and discipline indicators

**Extraversion:**
- Frequency and nature of social situations
- Energy in group vs. solo photos
- Center of attention vs. background presence
- Social engagement patterns

**Agreeableness:**
- Warmth in interpersonal interactions
- Cooperative vs. competitive body language
- Genuine vs. forced smiles
- Approachability signals

**Neuroticism (Emotional Stability):**
- Stress indicators in facial expressions
- Mood consistency across contexts
- Signs of anxiety or tension
- Emotional regulation patterns

### 5. Key Psychological Insights
- Overall personality impression
- Behavioral patterns and tendencies
- Potential strengths and vulnerabilities
- Recommendations for engagement

## Output Requirements:
- Provide concrete evidence from the images for each observation
- Note patterns across multiple images
- Highlight any inconsistencies or red flags
- Be objective and evidence-based
- Structure your analysis clearly with headers

Begin your comprehensive analysis:"""

        # Call Gemini Vision API
        try:
            message = HumanMessage(
                content=[
                    {"type": "text", "text": prompt},
                    *image_data
                ]
            )
            
            response = self.llm.invoke([message])
            
            logger.info(f"✅ Visual analysis complete ({len(response.content)} chars)")
            
            return {
                "status": "success",
                "analysis": response.content,
                "images_analyzed": len(image_data)
            }
        
        except Exception as e:
            logger.error(f"❌ Gemini Vision API failed: {e}")
            return {
                "status": "error",
                "error": str(e),
                "analysis": f"Visual analysis failed: {str(e)}"
            }


# # ==================== TEST ====================

# if __name__ == "__main__":
#     # Test visual agent
#     agent = VisualAnalysisAgent()
    
#     # Test with dummy path (replace with real image)
#     result = agent.analyze(
#         image_paths=["data/images/test/image_001.jpg"],
#         target_name="Test Person"
#     )
    
#     print("\n📊 VISUAL ANALYSIS RESULT:")
#     print(result.get('analysis', 'No analysis'))