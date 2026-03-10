from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.tools import tool
from typing import TypedDict, Annotated, List
import operator
import json

from src.modules.web_scraper.email_finder import EmailFinder
from src.modules.web_scraper.content_fetcher import ContentFetcher
from src.modules.web_scraper.wmn_scraper import WhatsMyNameScraper
from src.agents.visual_agent import VisualAnalysisAgent
from src.modules.analysis.llm_profiler import PsychologyProfiler
from src.modules.analysis.report_generator import ReportGenerator

from src.utils.config import Config
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

# Global cache for tool results (needed because tools can't modify state directly)
_tool_results_cache = {}


# ==================== TOOLS ====================

@tool
def analyze_visuals_gemini(image_paths: List[str], target_name: str) -> str:
    """
    Analyze uploaded images using Gemini 2.0 Flash Vision model.
    Extracts psychological insights from facial expressions, body language, and context.

    Args:
        image_paths: List of image file paths
        target_name: Name of the target person

    Returns:
        String summary of visual analysis
    """
    logger.info(f"🔧 TOOL: analyze_visuals_gemini called for {len(image_paths)} images")

    try:
        agent = VisualAnalysisAgent()
        result = agent.analyze(image_paths, target_name)

        # Cache actual data
        _tool_results_cache['visual_analysis'] = result

        if result.get('status') == 'success':
            analysis = result.get('analysis', 'No analysis available')
            return f"Visual analysis completed successfully for {len(image_paths)} images.\n\nKey insights:\n{analysis[:500]}..."
        else:
            return f"Visual analysis failed: {result.get('error', 'Unknown error')}"

    except Exception as e:
        logger.error(f"Visual analysis tool failed: {e}")
        _tool_results_cache['visual_analysis'] = {"status": "error", "error": str(e)}
        return f"Visual analysis failed: {str(e)}"


@tool
def fetch_web_content(urls: List[str]) -> str:
    """
    Fetch and extract text content from provided web URLs.

    Args:
        urls: List of URLs to scrape

    Returns:
        String summary of fetched content
    """
    logger.info(f"🔧 TOOL: fetch_web_content called for {len(urls)} URLs")

    try:
        fetcher = ContentFetcher()
        results = fetcher.fetch_all(urls)

        # Cache actual data
        _tool_results_cache['web_content'] = results

        if not results:
            return "No web content could be fetched from the provided URLs."

        # Format results as string
        summary = f"Successfully fetched content from {len(results)} URL(s):\n"
        for i, result in enumerate(results, 1):
            url = result.get('url', 'Unknown')
            content = result.get('content', '')
            status = result.get('status', 'unknown')

            if status == 'success' and content:
                preview = content[:200] + "..." if len(content) > 200 else content
                summary += f"{i}. {url}\n   Preview: {preview}\n"
            else:
                summary += f"{i}. {url} - Failed to fetch content\n"

        return summary
    except Exception as e:
        logger.error(f"Web fetcher tool failed: {e}")
        _tool_results_cache['web_content'] = []
        return f"Web content fetching failed: {str(e)}"


@tool
def find_email_addresses(target_name: str) -> str:
    """
    Search for email addresses associated with the target name using Google search.

    Args:
        target_name: Full name of the person

    Returns:
        String with found email addresses or "No emails found"
    """
    logger.info(f"🔧 TOOL: find_email_addresses called for {target_name}")

    try:
        finder = EmailFinder()
        emails = finder.find_emails(target_name)

        # Cache actual data
        _tool_results_cache['emails_found'] = emails

        if not emails:
            return "No email addresses found for the target."

        return f"Found {len(emails)} email(s): " + ", ".join(emails)
    except Exception as e:
        logger.error(f"Email finder failed: {e}")
        _tool_results_cache['emails_found'] = []
        return f"Email search failed: {str(e)}"


@tool
def search_username_profiles(username: str, wait_time: int = 40) -> str:
    """
    Search for username across 500+ social media platforms using WhatsMyName.me
    Extracts profile URLs and their content for analysis.

    Args:
        username: Username to search (e.g., "elonmusk", "borantoktay")
        wait_time: Seconds to wait for scan completion (default: 40, max: 60)

    Returns:
        String summary of found profiles with URLs
    """
    logger.info(f"🔧 TOOL: search_username_profiles called for '{username}' (wait: {wait_time}s)")

    scraper = None
    try:
        scraper = WhatsMyNameScraper(headless=True)

        # 1. Search username
        links = scraper.search_username(username, wait_time=wait_time)

        if not links:
            logger.warning("No profile links found")
            _tool_results_cache['username_profiles'] = []
            return f"No social media profiles found for username '{username}'."

        # 2. Verify and extract content
        results = scraper.verify_and_extract_content(links)

        if not results:
            _tool_results_cache['username_profiles'] = []
            return f"No active profiles verified for username '{username}' (links found but content extraction failed)."

        # 3. Save report
        scraper.save_results(username, results)

        # Cache actual data
        _tool_results_cache['username_profiles'] = results

        logger.info(f"✅ Found {len(results)} active profiles for '{username}'")

        # Format results as string
        summary = f"Found {len(results)} active profile(s) for '{username}':\n"
        for i, result in enumerate(results[:10], 1):  # Limit to first 10
            summary += f"{i}. {result['title']} - {result['url']} (Status: {result['status']})\n"

        if len(results) > 10:
            summary += f"... and {len(results) - 10} more profiles."

        return summary

    except Exception as e:
        logger.error(f"Username search failed: {e}")
        _tool_results_cache['username_profiles'] = []
        return f"Username search failed: {str(e)}"

    finally:
        if scraper:
            scraper.close()


@tool
def generate_psychological_profile_groq(target_name: str) -> str:
    """
    Generate comprehensive psychological profile using Groq LLM with RAG.
    Analyzes Big Five (OCEAN) personality traits and behavioral patterns.
    Uses data from previous tool calls (web content, visual analysis).

    Args:
        target_name: Name of the target person

    Returns:
        String summary of psychological profile
    """
    logger.info(f"🔧 TOOL: generate_psychological_profile_groq called")

    try:
        # Get data from cache
        texts = _tool_results_cache.get('web_content', [])
        visual_analysis = _tool_results_cache.get('visual_analysis', {})

        profiler = PsychologyProfiler()
        result = profiler.analyze(texts, visual_analysis, target_name)

        # Cache actual data
        _tool_results_cache['psychological_profile'] = result

        if result.get('status') == 'success':
            profile = result.get('profile', 'No profile available')
            return f"Psychological profile generated successfully.\n\nProfile summary:\n{profile[:500]}..."
        else:
            return f"Profile generation failed: {result.get('error', 'Unknown error')}"

    except Exception as e:
        logger.error(f"Psychology profiler tool failed: {e}")
        _tool_results_cache['psychological_profile'] = {"status": "error", "error": str(e)}
        return f"Psychological profiling failed: {str(e)}"


# ==================== STATE ====================

class AgentState(TypedDict):
    """Shared state across all agents in the workflow"""
    messages: Annotated[List, operator.add]
    target_name: str
    image_paths: List[str]
    web_urls: List[str]
    search_emails: bool
    username: str | None
    wait_time: int
    
    # Tool results
    emails_found: List[str]
    username_profiles: List[dict]
    web_content: List[dict]
    visual_analysis: dict
    psychological_profile: dict
    
    # Final output
    final_report: dict
    next_step: str
    error: str | None


# ==================== ORCHESTRATOR ====================

class OrchestratorAgent:
    """
    Groq-powered orchestrator using LangGraph to coordinate OSINT analysis workflow.
    """
    
    def __init__(self):
        self.llm = ChatGroq(
            api_key=Config.GROQ_API_KEY,
            model="llama-3.3-70b-versatile",
            temperature=0
        )
        
        # Available tools
        self.tools = [
            analyze_visuals_gemini,
            fetch_web_content,
            find_email_addresses,
            search_username_profiles,
            generate_psychological_profile_groq
        ]
        
        self.llm_with_tools = self.llm.bind_tools(self.tools)
        self.graph = self._build_graph()
        
        logger.info("✅ Orchestrator initialized (Groq + 5 tools)")
    
    def _build_graph(self):
        workflow = StateGraph(AgentState)

        workflow.add_node("orchestrator", self._orchestrator_node)
        workflow.add_node("tools", ToolNode(self.tools))
        workflow.add_node("process_results", self._process_tool_results_node)
        workflow.add_node("finalize", self._finalize_node)

        workflow.set_entry_point("orchestrator")

        workflow.add_conditional_edges(
            "orchestrator",
            self._should_continue,
            {
                "tools": "tools",
                "finalize": "finalize"
            }
        )

        workflow.add_edge("tools", "process_results")
        workflow.add_edge("process_results", "orchestrator")
        workflow.add_edge("finalize", END)

        return workflow.compile()
    
    def _orchestrator_node(self, state: AgentState):
        logger.info("🤖 Orchestrator thinking...")
        
        system_msg = SystemMessage(content=f"""You are an OSINT orchestration agent coordinating analysis of {state['target_name']}.

Available tools:
1. find_email_addresses(target_name: str) - Search for email addresses via Google
2. search_username_profiles(username: str, wait_time: int) - Search username across 500+ platforms
3. fetch_web_content(urls: List[str]) - Extract text from provided URLs
4. analyze_visuals_gemini(image_paths: List[str], target_name: str) - Analyze uploaded images
5. generate_psychological_profile_groq(target_name: str) - Create OCEAN personality profile (call last)

Current state:
- Target: {state['target_name']}
- Username: {state.get('username', 'Not provided')}
- Images uploaded: {len(state['image_paths'])} images
- URLs provided: {len(state['web_urls'])} URLs
- Email search requested: {state['search_emails']}

Completed tasks:
- Emails: {'✓ Found ' + str(len(state.get('emails_found', []))) if state.get('emails_found') else '✗ Not searched'}
- Username profiles: {'✓ Found ' + str(len(state.get('username_profiles', []))) if state.get('username_profiles') else '✗ Not searched'}
- Web content: {'✓ Fetched ' + str(len(state.get('web_content', []))) if state.get('web_content') else '✗ Not fetched'}
- Visual analysis: {'✓ Done' if state.get('visual_analysis', {}).get('status') == 'success' else '✗ Not done'}
- Psychology profile: {'✓ Done' if state.get('psychological_profile', {}).get('status') == 'success' else '✗ Not done'}

Task execution plan:
1. If username '{state.get('username')}' provided and profiles not searched → search_username_profiles(username="{state.get('username')}", wait_time={state.get('wait_time', 40)})
2. If email search requested and not done → find_email_addresses(target_name="{state['target_name']}")
3. If {len(state['web_urls'])} URLs provided and not fetched → fetch_web_content(urls={state['web_urls']})
4. If {len(state['image_paths'])} images uploaded and not analyzed → analyze_visuals_gemini(image_paths={state['image_paths']}, target_name="{state['target_name']}")
5. If data collected but no profile → generate_psychological_profile_groq(target_name="{state['target_name']}")
6. If all tasks complete → respond "ANALYSIS_COMPLETE"

Execute one tool at a time. When all tasks are done, respond with "ANALYSIS_COMPLETE".""")
        
        messages = [system_msg] + state["messages"]
        response = self.llm_with_tools.invoke(messages)
        
        return {"messages": [response]}
    
    def _process_tool_results_node(self, state: AgentState):
        """Transfer cached tool results to state"""
        logger.info("📦 Processing tool results from cache...")

        updates = {}

        # Transfer all cached results to state
        if 'emails_found' in _tool_results_cache:
            updates["emails_found"] = _tool_results_cache['emails_found']
            logger.info(f"✅ Cached {len(updates['emails_found'])} emails")

        if 'username_profiles' in _tool_results_cache:
            updates["username_profiles"] = _tool_results_cache['username_profiles']
            logger.info(f"✅ Cached {len(updates['username_profiles'])} profiles")

        if 'web_content' in _tool_results_cache:
            updates["web_content"] = _tool_results_cache['web_content']
            logger.info(f"✅ Cached {len(updates['web_content'])} web contents")

        if 'visual_analysis' in _tool_results_cache:
            updates["visual_analysis"] = _tool_results_cache['visual_analysis']
            logger.info(f"✅ Cached visual analysis")

        if 'psychological_profile' in _tool_results_cache:
            updates["psychological_profile"] = _tool_results_cache['psychological_profile']
            logger.info(f"✅ Cached psychological profile")

        return updates

    def _should_continue(self, state: AgentState):
        last_message = state["messages"][-1]

        if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
            tool_names = [tc['name'] for tc in last_message.tool_calls]
            logger.info(f"🔧 Calling tools: {', '.join(tool_names)}")
            return "tools"

        if "ANALYSIS_COMPLETE" in str(last_message.content):
            logger.info("✅ Analysis complete, finalizing...")
            return "finalize"

        return "tools"
    
    def _finalize_node(self, state: AgentState):
        logger.info("📊 Finalizing analysis and generating report...")
        
        report_data = {
            "target_name": state["target_name"],
            "username": state.get("username"),
            "image_paths": state["image_paths"],
            "web_urls": state["web_urls"],
            "emails_found": state.get("emails_found", []),
            "username_profiles": state.get("username_profiles", []),
            "web_content": state.get("web_content", []),
            "visual_analysis": state.get("visual_analysis", {}),
            "psychological_profile": state.get("psychological_profile", {}),
            "status": "complete"
        }
        
        # Generate PDF
        try:
            generator = ReportGenerator()
            pdf_path = generator.create(report_data)
            report_data["pdf_path"] = pdf_path
            logger.info(f"✅ PDF report: {pdf_path}")
        except Exception as e:
            logger.error(f"PDF generation failed: {e}")
            report_data["pdf_error"] = str(e)
        
        return {
            "final_report": report_data,
            "next_step": "done"
        }
    
    def run(self, target_name: str, image_paths: List[str], web_urls: List[str] = None,
            search_emails: bool = True, username: str = None, wait_time: int = 40):
        """
        Run complete OSINT analysis workflow

        Args:
            target_name: Full name of the target
            image_paths: List of uploaded image file paths
            web_urls: Optional list of URLs to analyze
            search_emails: Whether to search for email addresses
            username: Optional username for platform search
            wait_time: WhatsMyName scan wait time in seconds

        Returns:
            Dictionary with complete analysis results
        """

        # Clear cache for new analysis
        global _tool_results_cache
        _tool_results_cache = {}
        logger.info("🧹 Cleared tool results cache")

        logger.info(f"🚀 Starting OSINT analysis for: {target_name}")
        logger.info(f"   Username: {username}, Images: {len(image_paths)}, URLs: {len(web_urls or [])}")
        
        initial_state = {
            "messages": [
                HumanMessage(content=f"Analyze target: {target_name}")
            ],
            "target_name": target_name,
            "image_paths": image_paths or [],
            "web_urls": web_urls or [],
            "search_emails": search_emails,
            "username": username,
            "wait_time": wait_time,
            "emails_found": [],
            "username_profiles": [],
            "web_content": [],
            "visual_analysis": {},
            "psychological_profile": {},
            "final_report": {},
            "next_step": "start",
            "error": None
        }
        
        try:
            result = self.graph.invoke(initial_state)
            logger.info("✅ Orchestration complete")
            return result.get("final_report", {})
        
        except Exception as e:
            logger.error(f"❌ Orchestration failed: {e}")
            return {
                "status": "error",
                "error": str(e),
                "target_name": target_name
            }

# ==================== TEST ====================

# if __name__ == "__main__":
#     # Quick test
#     orchestrator = OrchestratorAgent()
    
#     result = orchestrator.run(
#         target_name="Elon Musk",
#         image_paths=[],
#         web_urls=["https://en.wikipedia.org/wiki/Elon_Musk"],
#         search_emails=True
#     )
    
#     print("\n📊 RESULT:")
#     print(result)