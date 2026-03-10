from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib import colors
from datetime import datetime
from pathlib import Path
from src.utils.config import Config
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

class ReportGenerator:
    """Generate comprehensive PDF reports for OSINT analysis"""
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self.title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#1f77b4'),
            spaceAfter=30,
            alignment=1  # Center
        )
        logger.info("✅ Report Generator initialized")
    
    def create(self, data: dict) -> str:
        """
        Create comprehensive PDF report
        
        Args:
            data: Complete analysis results
        
        Returns:
            Path to generated PDF file
        """
        logger.info(f"📄 Generating PDF report for {data['target_name']}")
        
        # Output file
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{data['target_name'].replace(' ', '_')}_{timestamp}.pdf"
        filepath = Config.PROFILES_DIR / filename
        
        # Create PDF
        doc = SimpleDocTemplate(str(filepath), pagesize=A4)
        story = []
        
        # Title
        title = Paragraph(f"OSINT Intelligence Report<br/>{data['target_name']}", self.title_style)
        story.append(title)
        story.append(Spacer(1, 0.3*inch))
        
        # Metadata
        meta_data = [
            ["Report Date", datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
            ["Target Name", data['target_name']],
            ["Username", data.get('username', 'N/A')],
            ["Images Analyzed", str(len(data.get('image_paths', [])))],
            ["URLs Analyzed", str(len(data.get('web_urls', [])))],
            ["Emails Found", str(len(data.get('emails_found', [])))],
            ["Social Profiles", str(len(data.get('username_profiles', [])))]
        ]
        
        meta_table = Table(meta_data, colWidths=[2.5*inch, 4*inch])
        meta_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.lightgrey),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        story.append(meta_table)
        story.append(Spacer(1, 0.4*inch))
        
        # Email Addresses
        if data.get('emails_found'):
            story.append(Paragraph("📧 Email Addresses", self.styles['Heading2']))
            story.append(Spacer(1, 0.1*inch))
            for email in data['emails_found']:
                story.append(Paragraph(f"• {email}", self.styles['Normal']))
            story.append(Spacer(1, 0.3*inch))
        
        # Username Profiles
        if data.get('username_profiles'):
            story.append(PageBreak())
            story.append(Paragraph(f"🔍 Social Media Profiles ({len(data['username_profiles'])} found)", self.styles['Heading2']))
            story.append(Spacer(1, 0.2*inch))
            
            for i, profile in enumerate(data['username_profiles'][:20], 1):  # Limit to 20
                story.append(Paragraph(f"<b>{i}. {profile['title']}</b>", self.styles['Normal']))
                story.append(Paragraph(f"URL: {profile['url']}", self.styles['Normal']))
                story.append(Paragraph(f"Status: {profile['status']}", self.styles['Normal']))
                
                if profile.get('content'):
                    content_preview = profile['content'][:300].replace('\n', ' ')
                    story.append(Paragraph(f"Content: {content_preview}...", self.styles['Normal']))
                
                story.append(Spacer(1, 0.2*inch))
        
        # Visual Analysis
        if data.get('visual_analysis', {}).get('analysis'):
            story.append(PageBreak())
            story.append(Paragraph("👁️ Visual Analysis (Gemini Vision)", self.styles['Heading2']))
            story.append(Spacer(1, 0.2*inch))
            
            analysis_text = data['visual_analysis']['analysis']
            # Split into paragraphs
            for para in analysis_text.split('\n\n'):
                if para.strip():
                    story.append(Paragraph(para.strip(), self.styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
        
        # Psychological Profile
        if data.get('psychological_profile', {}).get('profile'):
            story.append(PageBreak())
            story.append(Paragraph("🧠 Psychological Profile (OCEAN)", self.styles['Heading2']))
            story.append(Spacer(1, 0.2*inch))
            
            profile_text = data['psychological_profile']['profile']
            for para in profile_text.split('\n\n'):
                if para.strip():
                    story.append(Paragraph(para.strip(), self.styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
        
        # Footer
        story.append(PageBreak())
        story.append(Spacer(1, 2*inch))
        story.append(Paragraph("─" * 80, self.styles['Normal']))
        story.append(Paragraph(
            "This report is generated for educational and security research purposes only.",
            self.styles['Normal']
        ))
        story.append(Paragraph(
            f"Generated by OSINT Profiler • {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            self.styles['Normal']
        ))
        
        # Build PDF
        doc.build(story)
        
        logger.info(f"✅ PDF generated: {filepath}")
        return str(filepath)