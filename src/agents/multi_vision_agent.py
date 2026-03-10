"""
Multi-Vision Analysis Agent
Analyzes images using both Gemini 2.0 Flash and Groq Vision (llama-3.2-90b-vision)
"""

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage
import base64
from pathlib import Path
from typing import List, Dict
from src.utils.config import Config
from src.utils.logger import setup_logger

logger = setup_logger(__name__)


class MultiVisionAnalyzer:
    """Analyze images with multiple vision models for comparison"""

    def __init__(self):
        # Initialize Gemini Vision
        self.gemini = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash",
            google_api_key=Config.GEMINI_API_KEY,
            temperature=0.3
        )

        # Initialize Groq Vision
        self.groq = ChatGroq(
            api_key=Config.GROQ_API_KEY,
            model="moonshotai/kimi-k2-instruct-0905",
            temperature=0.3
        )

        logger.info("✅ Multi-Vision Analyzer initialized (Gemini + Groq)")

    def _encode_image(self, image_path: str) -> str:
        """Encode image to base64"""
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode()

    def analyze_single_image(self, image_path: str, target_name: str) -> Dict:
        """
        Analyze a single image with both Gemini and Groq Vision

        Args:
            image_path: Path to image file
            target_name: Name of person

        Returns:
            Dictionary with analysis from both models
        """
        logger.info(f"🔍 Analyzing single image: {Path(image_path).name}")

        image_b64 = self._encode_image(image_path)

        # Prompt for per-image analysis
        prompt = f"""Analyze this image of {target_name}. Provide:

1. **Primary Emotion**: Main emotion displayed (happy, sad, neutral, angry, surprised, fearful, disgusted)
2. **Emotion Confidence**: How confident are you? (0-100%)
3. **Secondary Emotions**: Any other emotions visible
4. **Facial Expression Details**: Specific observations (smile, frown, eye contact, etc.)
5. **Body Language**: Posture, gestures, overall demeanor
6. **Context Clues**: Setting, clothing, background, social situation
7. **Age Estimate**: Approximate age range (e.g., 25-30)
8. **Gender**: Male/Female/Other
9. **Personality Indicators**: What does this image reveal about personality?

Be concise but specific. Use a structured format."""

        results = {
            "image_path": image_path,
            "image_name": Path(image_path).name,
            "gemini_analysis": None,
            "groq_analysis": None,
            "gemini_success": False,
            "groq_success": False
        }

        # Analyze with Gemini
        try:
            gemini_msg = HumanMessage(
                content=[
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": f"data:image/jpeg;base64,{image_b64}"
                    }
                ]
            )

            gemini_response = self.gemini.invoke([gemini_msg])
            results["gemini_analysis"] = gemini_response.content
            results["gemini_success"] = True
            logger.info(f"  ✅ Gemini analysis complete")

        except Exception as e:
            logger.error(f"  ❌ Gemini failed: {e}")
            results["gemini_analysis"] = f"Analysis failed: {str(e)}"

        # Analyze with Groq Vision
        try:
            groq_msg = HumanMessage(
                content=[
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{image_b64}"
                        }
                    }
                ]
            )

            groq_response = self.groq.invoke([groq_msg])
            results["groq_analysis"] = groq_response.content
            results["groq_success"] = True
            logger.info(f"  ✅ Groq Vision analysis complete")

        except Exception as e:
            logger.error(f"  ❌ Groq Vision failed: {e}")
            results["groq_analysis"] = f"Analysis failed: {str(e)}"

        return results

    def analyze_multiple_images(self, image_paths: List[str], target_name: str) -> Dict:
        """
        Analyze multiple images with both models

        Args:
            image_paths: List of image file paths
            target_name: Name of person

        Returns:
            Dictionary with per-image and aggregate analysis
        """
        if not image_paths:
            logger.warning("No images provided")
            return {
                "status": "no_images",
                "per_image_results": [],
                "aggregate_analysis": "No images provided for analysis."
            }

        logger.info(f"🔍 Analyzing {len(image_paths)} images with Gemini + Groq Vision")

        # Analyze each image
        per_image_results = []
        for img_path in image_paths[:10]:  # Limit to 10 images
            try:
                result = self.analyze_single_image(img_path, target_name)
                per_image_results.append(result)
            except Exception as e:
                logger.error(f"Failed to analyze {img_path}: {e}")
                per_image_results.append({
                    "image_path": img_path,
                    "image_name": Path(img_path).name,
                    "error": str(e)
                })

        # Aggregate analysis (using all images with Gemini)
        aggregate_analysis = self._aggregate_analysis(image_paths[:10], target_name)

        return {
            "status": "success",
            "images_analyzed": len(per_image_results),
            "per_image_results": per_image_results,
            "aggregate_analysis": aggregate_analysis
        }

    def _aggregate_analysis(self, image_paths: List[str], target_name: str) -> Dict:
        """
        Create aggregate psychological profile from all images

        Args:
            image_paths: List of image paths
            target_name: Person name

        Returns:
            Aggregate analysis from both models
        """
        logger.info("📊 Creating aggregate psychological profile...")

        # Encode all images
        image_data = []
        for img_path in image_paths:
            try:
                image_b64 = self._encode_image(img_path)
                image_data.append({
                    "type": "image_url",
                    "image_url": f"data:image/jpeg;base64,{image_b64}"
                })
            except Exception as e:
                logger.warning(f"Failed to load {img_path}: {e}")

        if not image_data:
            return {
                "gemini_aggregate": "No valid images",
                "groq_aggregate": "No valid images"
            }

        # Aggregate prompt
        prompt = f"""You are analyzing {len(image_data)} images of {target_name}. Provide an aggregate psychological profile:

**Overall Personality Assessment (Big Five OCEAN):**
1. **Openness**: Creative, curious, open to new experiences? (Score: 1-10)
2. **Conscientiousness**: Organized, disciplined, responsible? (Score: 1-10)
3. **Extraversion**: Outgoing, energetic, social? (Score: 1-10)
4. **Agreeableness**: Cooperative, warm, compassionate? (Score: 1-10)
5. **Neuroticism**: Anxious, moody, emotionally unstable? (Score: 1-10)

**Dominant Emotions Across Images:**
- Most frequent emotion
- Emotional range (consistent vs. varied)
- Authenticity of expressions

**Behavioral Patterns:**
- Social vs. solitary situations
- Professional vs. casual contexts
- Confidence level
- Approachability

**Key Insights:**
- 3 main personality traits
- Potential strengths
- Areas of vulnerability

**Summary:** One paragraph personality summary.

Use evidence from the images. Be objective and balanced."""

        results = {}

        # Gemini aggregate
        try:
            gemini_msg = HumanMessage(
                content=[
                    {"type": "text", "text": prompt},
                    *image_data
                ]
            )
            gemini_response = self.gemini.invoke([gemini_msg])
            results["gemini_aggregate"] = gemini_response.content
            logger.info("  ✅ Gemini aggregate analysis complete")
        except Exception as e:
            logger.error(f"  ❌ Gemini aggregate failed: {e}")
            results["gemini_aggregate"] = f"Aggregate analysis failed: {str(e)}"

        # Groq aggregate (single image for now - API limitation)
        try:
            # Use first image as representative
            if image_data:
                # Convert Gemini format to Groq format
                first_image_url = image_data[0]["image_url"]

                groq_msg = HumanMessage(
                    content=[
                        {"type": "text", "text": f"Based on this representative image of {target_name}, provide a personality assessment using Big Five (OCEAN) traits. Rate each trait 1-10 and explain."},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": first_image_url
                            }
                        }
                    ]
                )
                groq_response = self.groq.invoke([groq_msg])
                results["groq_aggregate"] = groq_response.content
                logger.info("  ✅ Groq aggregate analysis complete")
        except Exception as e:
            logger.error(f"  ❌ Groq aggregate failed: {e}")
            results["groq_aggregate"] = f"Aggregate analysis failed: {str(e)}"

        return results


# ==================== TEST ====================

if __name__ == "__main__":
    analyzer = MultiVisionAnalyzer()

    # Test with sample images
    test_images = [
        "data/images/test/image_001.jpg",
        "data/images/test/image_002.jpg"
    ]

    result = analyzer.analyze_multiple_images(test_images, "Test Person")

    print("\n📊 MULTI-VISION ANALYSIS RESULTS:")
    print(f"Status: {result['status']}")
    print(f"Images analyzed: {result['images_analyzed']}")
    print("\nPer-image results:", len(result['per_image_results']))
    print("\nAggregate analysis keys:", result['aggregate_analysis'].keys())
