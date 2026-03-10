"""
Advanced Image Analysis UI for OSINT Profiler
Displays multi-vision analysis results with interactive charts and comparisons
"""

import streamlit as st
from pathlib import Path
import plotly.graph_objects as go
import plotly.express as px
from PIL import Image
import re
from typing import Dict, List


def extract_emotion_scores(text: str) -> Dict[str, float]:
    """
    Extract emotion scores from analysis text

    Args:
        text: Analysis text from vision model

    Returns:
        Dictionary of emotion: confidence score
    """
    emotions = {}

    # Common emotion keywords
    emotion_patterns = {
        'happy': r'happy|joy|cheerful|pleased',
        'sad': r'sad|unhappy|melancholy|down',
        'neutral': r'neutral|calm|composed|stoic',
        'angry': r'angry|mad|furious|irritated',
        'surprised': r'surprised|shocked|astonished',
        'fearful': r'fear|scared|afraid|anxious',
        'disgusted': r'disgust|repulsed|revolted'
    }

    # Search for emotions and confidence scores
    for emotion, pattern in emotion_patterns.items():
        if re.search(pattern, text.lower()):
            # Try to find associated confidence score
            confidence_match = re.search(r'(\d+)%', text)
            if confidence_match:
                emotions[emotion] = float(confidence_match.group(1))
            else:
                emotions[emotion] = 50.0  # Default if no score found

    # If no emotions found, default to neutral
    if not emotions:
        emotions['neutral'] = 70.0

    return emotions


def extract_ocean_scores(text: str) -> Dict[str, int]:
    """
    Extract Big Five OCEAN scores from aggregate analysis

    Args:
        text: Aggregate analysis text

    Returns:
        Dictionary of trait: score (1-10)
    """
    ocean = {
        'Openness': 5,
        'Conscientiousness': 5,
        'Extraversion': 5,
        'Agreeableness': 5,
        'Neuroticism': 5
    }

    # Search for OCEAN scores (e.g., "Openness: 7" or "Score: 8/10")
    for trait in ocean.keys():
        pattern = rf'{trait}[:\s]+(\d+)'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            score = int(match.group(1))
            ocean[trait] = min(max(score, 1), 10)  # Clamp to 1-10

    return ocean


def render_image_grid(per_image_results: List[Dict]):
    """
    Render responsive image grid with thumbnails

    Args:
        per_image_results: List of per-image analysis results
    """
    st.subheader("📸 Image Gallery")

    if not per_image_results:
        st.info("No images analyzed yet.")
        return

    # Grid layout (3 columns)
    cols_per_row = 3
    for i in range(0, len(per_image_results), cols_per_row):
        cols = st.columns(cols_per_row)

        for j, col in enumerate(cols):
            idx = i + j
            if idx >= len(per_image_results):
                break

            result = per_image_results[idx]
            image_path = result.get('image_path')
            image_name = result.get('image_name', f'Image {idx + 1}')

            with col:
                # Display thumbnail
                try:
                    img = Image.open(image_path)
                    st.image(img, caption=image_name, use_container_width=True)

                    # Quick stats
                    if result.get('gemini_success'):
                        gemini_emotion = extract_emotion_scores(result['gemini_analysis'])
                        dominant = max(gemini_emotion, key=gemini_emotion.get)
                        st.caption(f"🎭 {dominant.capitalize()} ({gemini_emotion[dominant]:.0f}%)")

                    # Expand button
                    if st.button(f"View Details", key=f"expand_{idx}"):
                        st.session_state[f'expanded_image_{idx}'] = True

                except Exception as e:
                    st.error(f"Failed to load image: {e}")


def render_per_image_analysis(per_image_results: List[Dict]):
    """
    Render detailed per-image analysis with model comparison

    Args:
        per_image_results: List of per-image analysis results
    """
    st.subheader("🔍 Per-Image Analysis")

    for idx, result in enumerate(per_image_results):
        image_name = result.get('image_name', f'Image {idx + 1}')

        with st.expander(f"📷 {image_name}", expanded=False):
            col1, col2 = st.columns(2)

            # Display image
            with col1:
                try:
                    img = Image.open(result['image_path'])
                    st.image(img, use_container_width=True)

                    # Image metadata
                    st.caption(f"**Path:** {result['image_path']}")
                    st.caption(f"**Size:** {img.size[0]}x{img.size[1]}px")

                except Exception as e:
                    st.error(f"Failed to load: {e}")

            # Analysis comparison
            with col2:
                st.markdown("### 🤖 AI Analysis Comparison")

                # Tabs for Gemini vs Groq
                tab1, tab2 = st.tabs(["🟢 Gemini 2.0 Flash", "🟣 Groq Vision"])

                with tab1:
                    if result.get('gemini_success'):
                        st.success("✅ Analysis Complete")
                        st.markdown(result['gemini_analysis'])

                        # Extract and display emotion scores
                        emotions = extract_emotion_scores(result['gemini_analysis'])
                        if emotions:
                            st.markdown("**Emotion Breakdown:**")
                            for emotion, score in sorted(emotions.items(), key=lambda x: x[1], reverse=True):
                                st.progress(score / 100, text=f"{emotion.capitalize()}: {score:.0f}%")
                    else:
                        st.error("❌ Analysis failed")
                        st.text(result.get('gemini_analysis', 'Unknown error'))

                with tab2:
                    if result.get('groq_success'):
                        st.success("✅ Analysis Complete")
                        st.markdown(result['groq_analysis'])

                        # Extract and display emotion scores
                        emotions = extract_emotion_scores(result['groq_analysis'])
                        if emotions:
                            st.markdown("**Emotion Breakdown:**")
                            for emotion, score in sorted(emotions.items(), key=lambda x: x[1], reverse=True):
                                st.progress(score / 100, text=f"{emotion.capitalize()}: {score:.0f}%")
                    else:
                        st.error("❌ Analysis failed")
                        st.text(result.get('groq_analysis', 'Unknown error'))

            st.markdown("---")


def render_aggregate_dashboard(aggregate_analysis: Dict):
    """
    Render aggregate analysis dashboard with interactive charts

    Args:
        aggregate_analysis: Aggregate analysis from both models
    """
    st.subheader("📊 Aggregate Psychological Profile")

    gemini_agg = aggregate_analysis.get('gemini_aggregate', '')
    groq_agg = aggregate_analysis.get('groq_aggregate', '')

    # Display aggregate analysis
    col1, col2 = st.columns(2)

    with col1:
        st.markdown("### 🟢 Gemini 2.0 Flash Analysis")
        if gemini_agg and "failed" not in gemini_agg.lower():
            st.markdown(gemini_agg)

            # Extract OCEAN scores
            ocean_scores = extract_ocean_scores(gemini_agg)

            # Radar chart for Big Five
            st.markdown("#### Big Five (OCEAN) Personality Traits")
            fig_radar = go.Figure()

            fig_radar.add_trace(go.Scatterpolar(
                r=list(ocean_scores.values()),
                theta=list(ocean_scores.keys()),
                fill='toself',
                name='Gemini Assessment',
                line_color='#00D9FF'
            ))

            fig_radar.update_layout(
                polar=dict(
                    radialaxis=dict(
                        visible=True,
                        range=[0, 10]
                    )
                ),
                showlegend=False,
                height=400
            )

            st.plotly_chart(fig_radar, use_container_width=True)

            # Bar chart
            st.markdown("#### Trait Scores")
            fig_bar = px.bar(
                x=list(ocean_scores.keys()),
                y=list(ocean_scores.values()),
                labels={'x': 'Trait', 'y': 'Score (1-10)'},
                color=list(ocean_scores.values()),
                color_continuous_scale='Blues'
            )
            fig_bar.update_layout(height=300, showlegend=False)
            st.plotly_chart(fig_bar, use_container_width=True)

        else:
            st.error("Gemini aggregate analysis failed")

    with col2:
        st.markdown("### 🟣 Groq Vision Analysis")
        if groq_agg and "failed" not in groq_agg.lower():
            st.markdown(groq_agg)

            # Extract OCEAN scores
            ocean_scores_groq = extract_ocean_scores(groq_agg)

            # Radar chart for Big Five
            st.markdown("#### Big Five (OCEAN) Personality Traits")
            fig_radar_groq = go.Figure()

            fig_radar_groq.add_trace(go.Scatterpolar(
                r=list(ocean_scores_groq.values()),
                theta=list(ocean_scores_groq.keys()),
                fill='toself',
                name='Groq Assessment',
                line_color='#9D4EDD'
            ))

            fig_radar_groq.update_layout(
                polar=dict(
                    radialaxis=dict(
                        visible=True,
                        range=[0, 10]
                    )
                ),
                showlegend=False,
                height=400
            )

            st.plotly_chart(fig_radar_groq, use_container_width=True)

            # Bar chart
            st.markdown("#### Trait Scores")
            fig_bar_groq = px.bar(
                x=list(ocean_scores_groq.keys()),
                y=list(ocean_scores_groq.values()),
                labels={'x': 'Trait', 'y': 'Score (1-10)'},
                color=list(ocean_scores_groq.values()),
                color_continuous_scale='Purples'
            )
            fig_bar_groq.update_layout(height=300, showlegend=False)
            st.plotly_chart(fig_bar_groq, use_container_width=True)

        else:
            st.error("Groq aggregate analysis failed")


def render_model_comparison(aggregate_analysis: Dict):
    """
    Render side-by-side model comparison

    Args:
        aggregate_analysis: Aggregate analysis from both models
    """
    st.subheader("⚖️ Model Comparison: Gemini vs Groq")

    gemini_agg = aggregate_analysis.get('gemini_aggregate', '')
    groq_agg = aggregate_analysis.get('groq_aggregate', '')

    # Extract OCEAN scores
    ocean_gemini = extract_ocean_scores(gemini_agg)
    ocean_groq = extract_ocean_scores(groq_agg)

    # Combined radar chart
    fig = go.Figure()

    fig.add_trace(go.Scatterpolar(
        r=list(ocean_gemini.values()),
        theta=list(ocean_gemini.keys()),
        fill='toself',
        name='Gemini 2.0 Flash',
        line_color='#00D9FF'
    ))

    fig.add_trace(go.Scatterpolar(
        r=list(ocean_groq.values()),
        theta=list(ocean_groq.keys()),
        fill='toself',
        name='Groq Vision',
        line_color='#9D4EDD'
    ))

    fig.update_layout(
        polar=dict(
            radialaxis=dict(
                visible=True,
                range=[0, 10]
            )
        ),
        showlegend=True,
        height=500,
        title="Big Five (OCEAN) - Model Comparison"
    )

    st.plotly_chart(fig, use_container_width=True)

    # Difference analysis
    st.markdown("### 📈 Trait Score Differences")

    differences = {}
    for trait in ocean_gemini.keys():
        diff = ocean_gemini[trait] - ocean_groq[trait]
        differences[trait] = diff

    # Display differences
    cols = st.columns(5)
    for i, (trait, diff) in enumerate(differences.items()):
        with cols[i]:
            if abs(diff) <= 1:
                st.metric(trait, f"{diff:+.0f}", delta_color="off")
                st.caption("🟢 Strong agreement")
            elif abs(diff) <= 2:
                st.metric(trait, f"{diff:+.0f}", delta_color="normal")
                st.caption("🟡 Moderate agreement")
            else:
                st.metric(trait, f"{diff:+.0f}", delta_color="inverse")
                st.caption("🔴 Disagreement")


def render_image_analysis_tab(analysis_results: Dict):
    """
    Main function to render complete image analysis UI

    Args:
        analysis_results: Results from MultiVisionAnalyzer
    """
    if not analysis_results or analysis_results.get('status') == 'no_images':
        st.info("📭 No images analyzed yet. Upload images in the 'New Analysis' tab.")
        return

    st.markdown("---")

    # Summary metrics
    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Images Analyzed", analysis_results.get('images_analyzed', 0))

    # Count successful analyses
    per_image = analysis_results.get('per_image_results', [])
    gemini_success = sum(1 for r in per_image if r.get('gemini_success'))
    groq_success = sum(1 for r in per_image if r.get('groq_success'))

    col2.metric("Gemini Success", f"{gemini_success}/{len(per_image)}")
    col3.metric("Groq Success", f"{groq_success}/{len(per_image)}")
    col4.metric("Combined Coverage", f"{(gemini_success + groq_success) / max(len(per_image) * 2, 1) * 100:.0f}%")

    st.markdown("---")

    # Render sections
    render_image_grid(per_image)
    st.markdown("---")

    render_aggregate_dashboard(analysis_results.get('aggregate_analysis', {}))
    st.markdown("---")

    render_model_comparison(analysis_results.get('aggregate_analysis', {}))
    st.markdown("---")

    render_per_image_analysis(per_image)
