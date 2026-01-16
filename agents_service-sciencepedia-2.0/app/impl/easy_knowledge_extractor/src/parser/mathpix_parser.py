import os
from typing import Optional

from .base_parser import BaseParser
from mpxpy.mathpix_client import MathpixClient

class MathpixParser(BaseParser):
    """PDF document parser using Mathpix"""
    
    def __init__(self, api_id: str, api_key: str):
        super().__init__("MathpixParser")

        self.client = MathpixClient(
            app_id = api_id,
            app_key = api_key
        )
    
    def parse(
        self, 
        file_path: str, 
        output_path: str,
        file_name: Optional[str] = None,
        convert_to_md: bool = True,
        convert_to_docx: bool = False,
        convert_to_html: bool = False,
        timeout: int = 2000
    ) -> str:
        """
        Parse PDF file to Markdown
        
        Args:
            file_path: PDF file path
            output_path: Output directory
            file_name: Output file name (optional)
            convert_to_md: Whether to convert to Markdown
            convert_to_docx: Whether to convert to DOCX
            convert_to_html: Whether to convert to HTML
            timeout: Processing timeout (seconds)
            
        Returns:
            Markdown text content
        """
        self.log(f"Starting to parse PDF: {file_path}")
        
        try:
            # Call PDF processing client
            pdf = self.client.pdf_new(
                file_path=file_path,
                convert_to_md=convert_to_md,
                convert_to_docx=convert_to_docx,
                convert_to_html=convert_to_html
            )
            
            # Wait for processing to complete
            pdf.wait_until_complete(timeout=timeout)
            
            # Generate output file name
            if not file_name:
                base_name = os.path.basename(file_path)
                file_name = os.path.splitext(base_name)[0] + '.md'
            
            # Save Markdown file
            md_output_path = os.path.join(output_path, file_name)
            md_text = pdf.to_md_text()
            pdf.to_md_file(path=md_output_path)
            
            self.log(f"Parsing completed, saved to: {md_output_path}")
            
            return md_text
        
        except Exception as e:
            self.log(f"Parsing failed: {e}", level="error")
            raise