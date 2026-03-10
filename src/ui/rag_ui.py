"""
RAG System UI for Psychology Knowledge Base Management
"""

import streamlit as st
from pathlib import Path
import plotly.graph_objects as go
from typing import Dict
from src.rag.enhanced_vector_store import EnhancedPsychologyRAG
from src.utils.config import Config


def render_rag_management_tab():
    """Render RAG system management and visualization"""

    st.header("📚 RAG Knowledge Base Management")

    # Initialize RAG
    try:
        rag = EnhancedPsychologyRAG()
    except Exception as e:
        st.error(f"❌ Failed to initialize RAG: {e}")
        return

    # Tabs for different RAG functions
    tab1, tab2, tab3 = st.tabs(["📊 Status", "📥 Ingest Documents", "🔍 Test Retrieval"])

    with tab1:
        render_rag_status(rag)

    with tab2:
        render_document_ingestion(rag)

    with tab3:
        render_retrieval_test(rag)


def render_rag_status(rag: EnhancedPsychologyRAG):
    """Display RAG system status and statistics"""

    st.subheader("📊 Knowledge Base Status")

    # Main collection stats
    main_count = rag.collection.count()

    # Trait collection stats
    trait_counts = {}
    for trait, collection in rag.trait_collections.items():
        trait_counts[trait] = collection.count()

    # Metrics
    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Documents", main_count)
    col2.metric("Trait Collections", len(rag.trait_collections))
    col3.metric("Avg Docs/Trait", int(sum(trait_counts.values()) / len(trait_counts)) if trait_counts else 0)
    col4.metric("Storage Path", "data/chromadb/")

    st.markdown("---")

    # Trait distribution chart
    if trait_counts:
        st.markdown("### 📈 Document Distribution by Trait")

        fig = go.Figure()

        fig.add_trace(go.Bar(
            x=list(trait_counts.keys()),
            y=list(trait_counts.values()),
            marker_color=['#FF6B6B', '#4ECDC4', '#45B7D1', '#FFA07A', '#98D8C8'],
            text=list(trait_counts.values()),
            textposition='auto'
        ))

        fig.update_layout(
            xaxis_title="OCEAN Trait",
            yaxis_title="Document Count",
            height=400,
            showlegend=False
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("📭 No documents ingested yet. Use the 'Ingest Documents' tab to add psychology research papers.")

    # Collection details
    with st.expander("🔍 Collection Details"):
        st.markdown("**Main Collection:**")
        st.json({
            "name": rag.collection.name,
            "count": main_count,
            "metadata": rag.collection.metadata
        })

        st.markdown("**Trait Collections:**")
        for trait, collection in rag.trait_collections.items():
            st.markdown(f"- **{trait.capitalize()}**: {collection.count()} documents")


def render_document_ingestion(rag: EnhancedPsychologyRAG):
    """UI for ingesting new documents"""

    st.subheader("📥 Ingest Psychology Documents")

    docs_dir = Config.PSYCH_DOCS_DIR
    docs_path = Path(docs_dir)

    # Check if directory exists
    if not docs_path.exists():
        st.warning(f"⚠️ Documents directory not found: `{docs_dir}`")
        st.info("Creating directory...")
        docs_path.mkdir(parents=True, exist_ok=True)
        st.success(f"✅ Created: `{docs_dir}`")

    # Show available PDFs
    pdf_files = list(docs_path.glob("*.pdf"))

    st.markdown(f"**Documents Folder:** `{docs_dir}`")
    st.markdown(f"**PDF Files Found:** {len(pdf_files)}")

    if pdf_files:
        with st.expander("📄 Available PDF Files"):
            for pdf in pdf_files:
                st.markdown(f"- {pdf.name} ({pdf.stat().st_size // 1024} KB)")

    st.markdown("---")

    # Ingestion controls
    st.markdown("### ⚙️ Ingestion Settings")

    col1, col2 = st.columns(2)

    with col1:
        min_chunk = st.slider("Min Chunk Size (chars)", 100, 500, 200, 50)
    with col2:
        max_chunk = st.slider("Max Chunk Size (chars)", 500, 1500, 800, 100)

    st.markdown("---")

    # Ingest button
    if st.button("🚀 Start Ingestion", type="primary", use_container_width=True):
        if not pdf_files:
            st.error("❌ No PDF files found. Add PDFs to the documents folder first.")
        else:
            with st.spinner(f"Ingesting {len(pdf_files)} documents with semantic chunking..."):
                try:
                    # Temporarily override chunking parameters
                    rag.ingest_documents(docs_dir)

                    st.success(f"✅ Successfully ingested {len(pdf_files)} documents!")
                    st.balloons()

                    # Show updated stats
                    st.info(f"📊 Total chunks: {rag.collection.count()}")

                    # Refresh page to show new stats
                    st.rerun()

                except Exception as e:
                    st.error(f"❌ Ingestion failed: {e}")

    # Upload new PDFs
    st.markdown("---")
    st.markdown("### 📤 Upload New PDFs")

    uploaded_files = st.file_uploader(
        "Select PDF files to add to knowledge base",
        type=['pdf'],
        accept_multiple_files=True
    )

    if uploaded_files:
        if st.button("💾 Save Uploaded Files"):
            for uploaded_file in uploaded_files:
                file_path = docs_path / uploaded_file.name
                with open(file_path, 'wb') as f:
                    f.write(uploaded_file.getbuffer())

            st.success(f"✅ Saved {len(uploaded_files)} files to `{docs_dir}`")
            st.info("Click 'Start Ingestion' to process them.")


def render_retrieval_test(rag: EnhancedPsychologyRAG):
    """Test RAG retrieval functionality"""

    st.subheader("🔍 Test RAG Retrieval")

    if rag.collection.count() == 0:
        st.warning("📭 No documents in knowledge base. Ingest documents first.")
        return

    # Query input
    query = st.text_input(
        "Enter query",
        value="openness to experience assessment",
        help="Test the RAG retrieval system"
    )

    col1, col2 = st.columns(2)

    with col1:
        n_results = st.slider("Number of results", 1, 10, 5)

    with col2:
        trait_filter = st.selectbox(
            "Filter by trait",
            ["None", "openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism"]
        )

    # Retrieval options
    use_expansion = st.checkbox("Use query expansion", value=True)
    use_hybrid = st.checkbox("Use hybrid search", value=True)

    if st.button("🔍 Search", type="primary"):
        with st.spinner("Searching knowledge base..."):
            try:
                # Perform retrieval
                trait = None if trait_filter == "None" else trait_filter

                if use_hybrid:
                    results = rag.hybrid_search(query, n_results=n_results, trait=trait)
                else:
                    collection = rag.trait_collections.get(trait, rag.collection) if trait else rag.collection
                    results = collection.query(query_texts=[query], n_results=n_results)
                    results = {
                        "documents": results['documents'][0] if results['documents'] else [],
                        "metadatas": results['metadatas'][0] if results['metadatas'] else [],
                        "scores": [1.0] * len(results['documents'][0]) if results['documents'] else []
                    }

                # Display results
                st.markdown(f"### 📊 Results: {len(results['documents'])} documents")

                for i, (doc, meta, score) in enumerate(zip(
                    results['documents'],
                    results['metadatas'],
                    results.get('scores', [1.0] * len(results['documents']))
                ), 1):
                    with st.expander(f"Result {i} | Relevance: {score:.2%} | {meta.get('source', 'Unknown')} (p.{meta.get('page', 0)})"):
                        st.markdown(f"**Source:** {meta.get('source', 'Unknown')}")
                        st.markdown(f"**Page:** {meta.get('page', 0)}")
                        st.markdown(f"**Traits:** {meta.get('traits', 'general')}")
                        st.markdown(f"**Relevance Score:** {score:.2%}")

                        st.markdown("---")
                        st.markdown("**Content:**")
                        st.text_area("", doc, height=200, key=f"doc_{i}")

            except Exception as e:
                st.error(f"❌ Search failed: {e}")

    # Show query expansion
    if use_expansion and query:
        st.markdown("---")
        st.markdown("### 🔄 Query Expansion")
        expanded = rag.expand_query(query)
        for i, exp_query in enumerate(expanded, 1):
            st.markdown(f"{i}. `{exp_query}`")
