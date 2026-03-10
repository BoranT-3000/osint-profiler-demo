import streamlit as st
from pathlib import Path
import json
from datetime import datetime
from src.utils.config import Config
from src.utils.logger import setup_logger
from src.agents.orchestrator import OrchestratorAgent
from src.agents.multi_vision_agent import MultiVisionAnalyzer
from src.modules.analysis.enhanced_profiler import EnhancedPsychologyProfiler
from src.ui.image_analysis_ui import render_image_analysis_tab
from src.ui.rag_ui import render_rag_management_tab
import time

logger = setup_logger(__name__)

# Page config
st.set_page_config(
    page_title="OSINT Profiler",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 3rem;
        font-weight: bold;
        text-align: center;
        color: #1f77b4;
        margin-bottom: 2rem;
    }
    .stProgress > div > div > div > div {
        background-color: #1f77b4;
    }
</style>
""", unsafe_allow_html=True)

# Session state
if 'analysis_complete' not in st.session_state:
    st.session_state.analysis_complete = False
if 'profile_data' not in st.session_state:
    st.session_state.profile_data = None
if 'multi_vision_results' not in st.session_state:
    st.session_state.multi_vision_results = None
if 'enhanced_profile' not in st.session_state:
    st.session_state.enhanced_profile = None
if 'use_enhanced_rag' not in st.session_state:
    st.session_state.use_enhanced_rag = True

def main():
    # Header
    st.markdown('<h1 class="main-header">🔍 OSINT Psychological Profiler</h1>', unsafe_allow_html=True)
    st.markdown("---")
    
    # Sidebar
    with st.sidebar:
        st.header("⚙️ Settings")
        
        # API status
        st.subheader("🔑 API Status")
        if Config.GROQ_API_KEY:
            st.success("✓ Groq API Connected")
        else:
            st.error("✗ Groq API Missing")
        
        if Config.GEMINI_API_KEY:
            st.success("✓ Gemini API Connected")
        else:
            st.error("✗ Gemini API Missing")
        
        st.markdown("---")
        
        # About
        with st.expander("ℹ️ About"):
            st.write("""
            **OSINT Profiler** features:
            - 📸 Visual analysis (Gemini 2.0 Flash)
            - 🔍 Username search (500+ platforms)
            - 📧 Email discovery (Google search)
            - 🌐 Web content extraction
            - 🧠 Psychological profiling (RAG)
            - 📄 PDF report generation
            """)
    
    # Main tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🎯 New Analysis",
        "📊 Results",
        "🎨 Image Analysis",
        "🧠 Enhanced Profile",
        "📚 RAG System"
    ])

    with tab1:
        analysis_tab()

    with tab2:
        results_tab()

    with tab3:
        image_analysis_tab()

    with tab4:
        enhanced_profile_tab()

    with tab5:
        render_rag_management_tab()

def analysis_tab():
    """New analysis interface"""
    st.header("🎯 Start New Analysis")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        # Target info
        st.subheader("👤 Target Information")
        target_name = st.text_input("Full Name *", placeholder="e.g., Boran Toktay")
        
        # Username search
        st.subheader("🔍 Username Search")
        target_username = st.text_input(
            "Username (optional)",
            placeholder="e.g., borantoktay",
            help="Search this username across 500+ social platforms"
        )
        
        if target_username:
            wait_time = st.slider(
                "Scan wait time (seconds)",
                min_value=20,
                max_value=60,
                value=40,
                step=5,
                help="How long to wait for WhatsMyName scan to complete"
            )
        else:
            wait_time = 40
        
        # Email search
        enable_email_search = st.checkbox("📧 Search for email addresses", value=True)
    
    with col2:
        st.subheader("📁 Upload Images")
        uploaded_files = st.file_uploader(
            "Select images (optional)",
            type=['jpg', 'jpeg', 'png', 'webp'],
            accept_multiple_files=True,
            help="Upload images of the target person"
        )
        
        if uploaded_files:
            st.success(f"✓ {len(uploaded_files)} images uploaded")
            # Show thumbnails
            cols = st.columns(3)
            for i, img in enumerate(uploaded_files[:6]):
                with cols[i % 3]:
                    st.image(img, width=100)
    
    st.markdown("---")
    
    # Web URLs (optional)
    with st.expander("🌐 Add Web URLs (Optional)"):
        urls_text = st.text_area(
            "Paste URLs (one per line)",
            placeholder="https://linkedin.com/in/borantoktay\nhttps://twitter.com/borantoktay\nhttps://github.com/borantoktay",
            height=100
        )
        urls = [url.strip() for url in urls_text.split('\n') if url.strip()]
        if urls:
            st.info(f"✓ Added {len(urls)} URLs")
    
    # Start button
    st.markdown("---")
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        if st.button("🚀 Start Analysis", use_container_width=True, type="primary"):
            if not target_name:
                st.error("❌ Please enter target name")
            else:
                run_analysis(
                    target_name,
                    uploaded_files if uploaded_files else [],
                    urls,
                    enable_email_search,
                    target_username if target_username else None,
                    wait_time
                )

def run_analysis(name: str, images, urls: list, search_emails: bool, username: str, wait_time: int):
    """Run analysis workflow"""

    # Save uploaded images
    image_paths = []
    if images:
        st.info("📥 Saving uploaded images...")
        save_dir = Config.IMAGES_DIR / name.replace(' ', '_').lower()
        save_dir.mkdir(parents=True, exist_ok=True)

        for i, uploaded_file in enumerate(images):
            file_path = save_dir / f"uploaded_{i:03d}.{uploaded_file.name.split('.')[-1]}"
            with open(file_path, 'wb') as f:
                f.write(uploaded_file.getbuffer())
            image_paths.append(str(file_path))

        st.success(f"✓ Saved {len(image_paths)} images")

    # Progress bar
    progress_bar = st.progress(0)
    status_text = st.empty()

    try:
        # Run multi-vision analysis if images provided
        if image_paths:
            status_text.text("🎨 Running multi-vision image analysis (Gemini + Groq)...")
            progress_bar.progress(10)

            multi_vision = MultiVisionAnalyzer()
            vision_results = multi_vision.analyze_multiple_images(image_paths, name)

            st.session_state.multi_vision_results = vision_results
            logger.info(f"✅ Multi-vision analysis complete: {vision_results.get('images_analyzed', 0)} images")

            progress_bar.progress(15)

        # Initialize orchestrator
        orchestrator = OrchestratorAgent()

        # Run orchestration
        status_text.text("🤖 Running AI orchestration...")
        progress_bar.progress(20)

        result = orchestrator.run(
            target_name=name,
            image_paths=image_paths,
            web_urls=urls,
            search_emails=search_emails,
            username=username,
            wait_time=wait_time
        )

        progress_bar.progress(90)
        status_text.text("✅ Analysis complete!")

        # Save to session state
        st.session_state.profile_data = result
        st.session_state.analysis_complete = True

        # Generate enhanced profile if enabled
        if st.session_state.use_enhanced_rag:
            status_text.text("🧠 Generating enhanced RAG profile...")
            progress_bar.progress(95)

            try:
                enhanced_profiler = EnhancedPsychologyProfiler()
                enhanced_result = enhanced_profiler.analyze(
                    texts=result.get('web_content', []),
                    visual_analysis=result.get('visual_analysis', {}),
                    target_name=name
                )
                st.session_state.enhanced_profile = enhanced_result
                logger.info("✅ Enhanced RAG profile generated")
            except Exception as e:
                logger.warning(f"Enhanced profile failed: {e}")

        progress_bar.progress(100)
        status_text.text("✅ All analysis complete!")

        # Save to disk
        save_profile(result)

        st.success("🎉 Analysis completed successfully!")
        st.balloons()

        # Auto-switch to results
        time.sleep(2)
        st.rerun()

    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        st.error(f"❌ Analysis failed: {e}")
        progress_bar.empty()
        status_text.empty()

def results_tab():
    """Display results"""
    if not st.session_state.analysis_complete:
        st.info("📭 No analysis results yet. Start a new analysis!")
        return
    
    data = st.session_state.profile_data
    
    st.header(f"📊 Analysis Results: {data['target_name']}")
    if data.get('username'):
        st.caption(f"Username: @{data['username']}")
    
    # Metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Images", len(data.get('image_paths', [])))
    col2.metric("URLs", len(data.get('web_urls', [])))
    col3.metric("Emails", len(data.get('emails_found', [])))
    col4.metric("Profiles", len(data.get('username_profiles', [])))
    
    st.markdown("---")
    
    # Email Addresses
    if data.get('emails_found'):
        with st.expander("📧 Email Addresses Found", expanded=True):
            for email in data['emails_found']:
                st.code(email, language=None)
    
    # Username Profiles
    if data.get('username_profiles'):
        with st.expander(f"🔍 Username Profiles ({len(data['username_profiles'])} found)", expanded=True):
            for i, profile in enumerate(data['username_profiles'], 1):
                col1, col2 = st.columns([4, 1])
                
                with col1:
                    st.markdown(f"**{i}. {profile['title']}**")
                    st.markdown(f"🔗 [{profile['url']}]({profile['url']})")
                
                with col2:
                    status_color = "🟢" if profile['status'] == 'active' else "🟡"
                    st.markdown(f"{status_color} {profile['status']}")
                
                if profile.get('content') and len(profile['content']) > 100:
                    with st.expander("📄 View Content"):
                        st.text_area(
                            "Content",
                            profile['content'][:2000],
                            height=200,
                            key=f"content_{i}"
                        )
                
                st.markdown("---")
    
    # Visual Analysis
    if data.get('visual_analysis', {}).get('analysis'):
        with st.expander("👁️ Visual Analysis (Gemini Vision)", expanded=True):
            st.markdown(data['visual_analysis']['analysis'])
    
    # Psychological Profile
    if data.get('psychological_profile', {}).get('profile'):
        with st.expander("🧠 Psychological Profile (OCEAN)", expanded=True):
            st.markdown(data['psychological_profile']['profile'])
    
    # Download PDF
    st.markdown("---")
    if st.button("📥 Download PDF Report", type="primary", use_container_width=True):
        if data.get('pdf_path'):
            with open(data['pdf_path'], 'rb') as f:
                st.download_button(
                    label="📥 Download PDF",
                    data=f,
                    file_name=f"{data['target_name']}_report.pdf",
                    mime="application/pdf"
                )
        else:
            st.error("PDF not generated")

def image_analysis_tab():
    """Display advanced image analysis results"""
    st.header("🎨 Advanced Image Analysis")

    if not st.session_state.multi_vision_results:
        st.info("📭 No image analysis results yet. Upload images in the 'New Analysis' tab and run analysis.")
        return

    # Render the advanced UI
    render_image_analysis_tab(st.session_state.multi_vision_results)


def enhanced_profile_tab():
    """Display enhanced RAG-based psychological profile"""
    st.header("🧠 Enhanced Psychological Profile (RAG)")

    if not st.session_state.enhanced_profile:
        st.info("📭 No enhanced profile yet. Run an analysis with 'Enhanced RAG' enabled.")

        # Option to regenerate with enhanced RAG
        if st.session_state.profile_data:
            st.markdown("---")
            st.markdown("### 🔄 Regenerate with Enhanced RAG")

            if st.button("🚀 Generate Enhanced Profile", type="primary"):
                with st.spinner("Generating enhanced profile with RAG..."):
                    try:
                        profiler = EnhancedPsychologyProfiler()

                        result = profiler.analyze(
                            texts=st.session_state.profile_data.get('web_content', []),
                            visual_analysis=st.session_state.profile_data.get('visual_analysis', {}),
                            target_name=st.session_state.profile_data.get('target_name', 'Unknown')
                        )

                        st.session_state.enhanced_profile = result
                        st.success("✅ Enhanced profile generated!")
                        st.rerun()

                    except Exception as e:
                        st.error(f"❌ Failed: {e}")
        return

    profile = st.session_state.enhanced_profile

    # Summary metrics
    col1, col2, col3, col4 = st.columns(4)

    avg_conf = profile.get('average_confidence', 0)
    col1.metric("Average Confidence", f"{avg_conf:.0%}")
    col2.metric("RAG Used", "✅" if profile.get('rag_used') else "❌")
    col3.metric("Citations", len(profile.get('citations', [])))
    col4.metric("Status", profile.get('status', 'unknown').upper())

    st.markdown("---")

    # Display profile
    st.markdown(profile.get('profile', 'No profile available'))

    st.markdown("---")

    # OCEAN scores visualization
    st.markdown("### 📊 OCEAN Trait Scores")

    ocean_scores = profile.get('ocean_scores', {})
    ocean_confidence = profile.get('ocean_confidence', {})

    if ocean_scores:
        import plotly.graph_objects as go

        # Radar chart
        fig = go.Figure()

        fig.add_trace(go.Scatterpolar(
            r=list(ocean_scores.values()),
            theta=list(ocean_scores.keys()),
            fill='toself',
            name='OCEAN Profile',
            line_color='#00D9FF'
        ))

        fig.update_layout(
            polar=dict(
                radialaxis=dict(
                    visible=True,
                    range=[0, 10]
                )
            ),
            showlegend=False,
            height=500
        )

        st.plotly_chart(fig, use_container_width=True)

        # Confidence scores
        st.markdown("### 📈 Confidence Scores")

        for trait, conf in ocean_confidence.items():
            st.progress(conf, text=f"{trait}: {conf:.0%}")

    # Citations
    citations = profile.get('citations', [])
    if citations:
        st.markdown("---")
        st.markdown("### 📚 Research Citations")
        for i, citation in enumerate(citations, 1):
            st.markdown(f"{i}. {citation}")


def history_tab():
    """Show previous analyses"""
    st.header("📚 Analysis History")
    
    profiles_dir = Config.PROFILES_DIR
    if not profiles_dir.exists():
        st.info("No previous analyses found.")
        return
    
    profile_files = list(profiles_dir.glob("*.json"))
    
    if not profile_files:
        st.info("No previous analyses found.")
        return
    
    for profile_file in sorted(profile_files, reverse=True):
        try:
            with open(profile_file) as f:
                data = json.load(f)
            
            with st.expander(f"👤 {data['target_name']} - {profile_file.stem.split('_')[-2]}"):
                col1, col2, col3 = st.columns(3)
                col1.metric("Images", len(data.get('image_paths', [])))
                col2.metric("Emails", len(data.get('emails_found', [])))
                col3.metric("Profiles", len(data.get('username_profiles', [])))
                
                if st.button("Load This Analysis", key=profile_file.stem):
                    st.session_state.profile_data = data
                    st.session_state.analysis_complete = True
                    st.rerun()
        except:
            continue

def save_profile(data: dict):
    """Save profile to JSON"""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{data['target_name'].replace(' ', '_').lower()}_{timestamp}.json"
    filepath = Config.PROFILES_DIR / filename
    
    with open(filepath, 'w') as f:
        json.dump(data, f, indent=2)
    
    logger.info(f"Profile saved: {filepath}")

if __name__ == "__main__":
    try:
        Config.validate()
        main()
    except Exception as e:
        st.error(f"❌ Initialization failed: {e}")
        logger.error(f"App failed: {e}")