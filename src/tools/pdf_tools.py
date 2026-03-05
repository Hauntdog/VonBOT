"""
PDF Generation Tool for VonBot.
Generates PDFs from URLs with improved error handling and content extraction.
"""
import os
import asyncio
from typing import Dict, Any, Optional
from tools.base import BaseTool
from utils.logger import get_logger

logger = get_logger(__name__)


class PDFTool(BaseTool):
    """
    Generate a PDF from a URL and save it to the Documents folder.
    """
    
    def get_name(self) -> str:
        return "generate_pdf"
    
    def get_description(self) -> str:
        return """
        Generate a PDF document from a URL.
        Parameters:
        - url: The URL to fetch and convert to PDF (required)
        - title: The title/filename for the PDF (without extension, optional)
        - output_path: Custom output path (optional, default is Documents folder)
        """
    
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        url = parameters.get('url')
        title = parameters.get('title', 'document')
        custom_output_path = parameters.get('output_path')
        
        if not url:
            return "❌ No URL provided for PDF generation. Please provide a URL parameter."
        
        # Validate URL
        url = url.strip()
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        
        # Determine output path
        if custom_output_path:
            save_path = custom_output_path
            if not save_path.endswith('.pdf'):
                save_path += '.pdf'
        else:
            # Get user's Documents folder
            documents_path = os.path.join(os.path.expanduser("~"), "Documents")
            os.makedirs(documents_path, exist_ok=True)
            
            # Sanitize filename
            safe_title = "".join(c for c in title if c.isalnum() or c in (' ', '-', '_')).strip()
            safe_title = safe_title[:50]  # Limit length
            safe_title = safe_title.replace(" ", "_")
            filename = f"{safe_title}.pdf"
            save_path = os.path.join(documents_path, filename)
        
        try:
            # Fetch web content
            import aiohttp
            from bs4 import BeautifulSoup
            from reportlab.lib.pagesizes import letter, A4
            from reportlab.pdfgen import canvas
            from reportlab.lib.units import inch
            from reportlab.lib import colors
            
            async with aiohttp.ClientSession() as session:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                }
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=60), headers=headers) as resp:
                    if resp.status != 200:
                        return f"❌ Failed to fetch URL: HTTP {resp.status}"
                    
                    html = await resp.text()
                    
                    # Parse HTML and extract text
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Remove unwanted elements
                    for element in soup(["script", "style", "nav", "footer", "header", "aside", "iframe", "noscript", "form"]):
                        element.decompose()
                    
                    # Get text content
                    text = soup.get_text()
                    
                    # Clean up whitespace
                    lines = (line.strip() for line in text.splitlines())
                    chunks = []
                    for line in lines:
                        # Split long lines
                        if len(line) > 100:
                            words = line.split()
                            current = ""
                            for word in words:
                                if len(current + " " + word) <= 100:
                                    current = (current + " " + word).strip()
                                else:
                                    if current:
                                        chunks.append(current)
                                    current = word
                            if current:
                                chunks.append(current)
                        else:
                            if line:
                                chunks.append(line)
                    
                    content = '\n'.join(chunks)
                    
                    # Limit content size to avoid memory issues
                    max_chars = 50000
                    if len(content) > max_chars:
                        content = content[:max_chars] + "\n\n[... Content truncated due to size limit ...]"
            
            # Generate PDF using reportlab
            c = canvas.Canvas(save_path, pagesize=letter)
            width, height = letter
            margin = 72  # 1 inch margin
            max_width = width - 2 * margin
            
            # Add header
            c.setFont("Helvetica-Bold", 18)
            c.setFillColorRGB(0.1, 0.1, 0.1)
            c.drawString(margin, height - margin, safe_title.replace("_", " "))
            
            # Add URL as source
            c.setFont("Helvetica", 10)
            c.setFillColorRGB(0.3, 0.3, 0.3)
            c.drawString(margin, height - margin - 25, f"Source: {url}")
            c.setFillColorRGB(0, 0, 0)
            
            # Add date
            from datetime import datetime
            date_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            c.drawString(margin, height - margin - 45, f"Generated: {date_str}")
            
            # Add separator line
            c.setStrokeColorRGB(0.7, 0.7, 0.7)
            c.line(margin, height - margin - 55, width - margin, height - margin - 55)
            c.setStrokeColorRGB(0, 0, 0)
            
            # Add content
            c.setFont("Helvetica", 11)
            y_position = height - margin - 80
            
            # Word wrap with better handling
            words = content.split()
            current_line = ""
            
            for word in words:
                # Check if adding this word would exceed max width
                test_line = current_line + " " + word if current_line else word
                text_width = c.stringWidth(test_line, "Helvetica", 11)
                
                if text_width <= max_width:
                    current_line = test_line
                else:
                    # Draw current line if not empty
                    if current_line:
                        if y_position < margin:  # New page needed
                            c.showPage()
                            c.setFont("Helvetica", 11)
                            y_position = height - margin
                        c.drawString(margin, y_position, current_line)
                        y_position -= 16  # Line spacing
                    
                    # Handle long words (URLs, etc.)
                    if c.stringWidth(word, "Helvetica", 11) > max_width:
                        # Split long word
                        while len(word) > 0:
                            part = word
                            while c.stringWidth(part, "Helvetica", 11) > max_width and len(part) > 1:
                                part = part[:-1]
                            if y_position < margin:
                                c.showPage()
                                c.setFont("Helvetica", 11)
                                y_position = height - margin
                            c.drawString(margin, y_position, part)
                            y_position -= 16
                            word = word[len(part):]
                    else:
                        current_line = word
            
            # Draw last line
            if current_line:
                if y_position < margin:
                    c.showPage()
                c.drawString(margin, y_position, current_line)
            
            # Add page numbers
            c.setFont("Helvetica", 9)
            c.setFillColorRGB(0.5, 0.5, 0.5)
            page_num = c.getPageNumber()
            c.drawString(width / 2 - 10, margin / 2, f"Page {page_num}")
            
            c.save()
            
            abs_path = os.path.abspath(save_path)
            return f"✅ *PDF Generated Successfully*\n\n📄 *{safe_title}*\n📁 Saved to: `{abs_path}`\n🔗 Source: `{url}`\n\nThe PDF has been saved to your Documents folder."
            
        except ImportError as e:
            missing_lib = str(e).replace("No module named ", "").replace("'", "")
            return f"❌ Missing dependency: {missing_lib}\n\nPlease install required packages:\n```bash\npip install reportlab beautifulsoup4 aiohttp\n```"
        except asyncio.TimeoutError:
            return "❌ PDF generation timed out. The URL may be slow to respond. Try a simpler URL."
        except Exception as e:
            logger.error(f"PDF generation error: {e}")
            return f"❌ Failed to generate PDF: {str(e)}"


class PDFListTool(BaseTool):
    """
    List generated PDFs in the Documents folder.
    """
    
    def get_name(self) -> str:
        return "list_pdfs"
    
    def get_description(self) -> str:
        return """
        List all PDF files in the Documents folder.
        No parameters required.
        """
    
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        try:
            documents_path = os.path.join(os.path.expanduser("~"), "Documents")
            
            if not os.path.exists(documents_path):
                return "❌ Documents folder not found."
            
            pdf_files = [f for f in os.listdir(documents_path) if f.endswith('.pdf')]
            
            if not pdf_files:
                return "📂 No PDF files found in Documents folder."
            
            pdf_list = "\n".join([f"📄 {f}" for f in sorted(pdf_files)])
            return f"📂 *PDFs in Documents*\n\n{pdf_list}"
            
        except Exception as e:
            return f"❌ Failed to list PDFs: {str(e)}"
