import markdown
from weasyprint import HTML, CSS
from config import REPORTS_DIR
import os

STYLES = """
@page { size: A4; margin: 2cm; }
body { font-family: 'Helvetica', sans-serif; line-height: 1.6; color: #333; }
h1 { color: #2c3e50; border-bottom: 2px solid #2c3e50; padding-bottom: 10px; }
h2 { color: #2980b9; margin-top: 20px; }
h3 { color: #16a085; }
table { width: 100%; border-collapse: collapse; margin: 15px 0; }
th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
th { background-color: #f2f2f2; color: #333; }
blockquote { border-left: 4px solid #eee; padding-left: 15px; color: #666; font-style: italic; }
"""

def convert_md_to_pdf(session_id: str):
    session_dir = REPORTS_DIR / f"session_{session_id}"
    md_path = session_dir / "report_draft.md"
    pdf_path = session_dir / "final_report.pdf"
    
    if not md_path.exists():
        raise FileNotFoundError("Markdown report not found")
        
    with open(md_path, 'r', encoding='utf-8') as f:
        md_text = f.read()
        
    html_content = markdown.markdown(md_text, extensions=['tables', 'fenced_code'])
    
    final_html = f"""
    <html>
    <head><title>HR Report</title><style>{STYLES}</style></head>
    <body>{html_content}</body>
    </html>
    """
    
    HTML(string=final_html).write_pdf(str(pdf_path))
    return pdf_path