import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Tuple
from datetime import datetime

from .base_extractor import BaseExtractor
from ..utils.data_structure import DocumentChunk, ExtractionResult
from ..llm.base_client import BaseLLMClient
from ..prompts import xml_generation
from ..utils.text_utils import truncate_by_words


class XMLExtractor(BaseExtractor):
    """XML format knowledge extractor"""
    
    def __init__(self, llm_client: BaseLLMClient, output_dir: str = "output"):
        super().__init__("XMLExtractor")
        self.llm_client = llm_client
        self.output_dir = output_dir
        self._file_lock = threading.Lock()
        
        # Create output directories
        self._setup_directories()
    
    def _setup_directories(self):
        """Create output directory structure"""
        dirs = [
            self.output_dir,
            os.path.join(self.output_dir, "xml_by_chunk"),
        ]
        for d in dirs:
            os.makedirs(d, exist_ok=True)
    
    def extract(self, chunks: List[DocumentChunk], max_workers: int = 4, **kwargs) -> Dict[str, str]:
        """
        Extract XML knowledge in parallel
        
        Args:
            chunks: Document chunk list
            max_workers: Number of parallel threads
            
        Returns:
            Dictionary mapping chunk_id to xml_content
        """
        self.log(f"Starting XML extraction, {len(chunks)} chunks in total, {max_workers} threads")
        
        results = {}
        start_time = time.time()
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_chunk = {
                executor.submit(self._extract_single_chunk, i, chunk): chunk.id
                for i, chunk in enumerate(chunks, 1)
            }
            
            completed = 0
            for future in as_completed(future_to_chunk):
                chunk_id = future_to_chunk[future]
                try:
                    result_id, xml_content = future.result()
                    results[result_id] = xml_content
                    completed += 1
                    
                    progress = (completed / len(chunks)) * 100
                    self.log(f"Progress: {completed}/{len(chunks)} ({progress:.1f}%)")
                
                except Exception as e:
                    self.log(f"Failed to process chunk {chunk_id}: {e}", level="error")
                    results[chunk_id] = ""
        
        total_time = time.time() - start_time
        successful = sum(1 for v in results.values() if v)
        
        self.log(f"Completed! Time: {total_time:.1f}s, Successful: {successful}/{len(chunks)}")
        
        # Save results
        self._save_results(results, chunks)
        
        return results
    
    def _extract_single_chunk(self, index: int, chunk: DocumentChunk) -> Tuple[str, str]:
        """Extract single chunk"""
        chunk_id = chunk.id
        chunk_title = chunk.metadata.get('title', f'Chunk {chunk_id}')
        
        self.log(f"[{index}] Processing: {chunk_title}")
        
        try:
            xml_content = self._generate_xml_for_chunk(chunk)
            return chunk_id, xml_content
        
        except Exception as e:
            self.log(f"[{index}] Failed: {e}", level="error")
            return chunk_id, ""
    
    def _generate_xml_for_chunk(self, chunk: DocumentChunk) -> str:
        """Generate XML for chunk"""
        chunk_title = chunk.metadata.get('title', 'Unknown')
        
        # Truncate content
        snippet, truncated = truncate_by_words(chunk.content, max_words=30000)
        
        # Build prompt
        chunk_info = f"""**Chapter/Section Title**: {chunk_title}

**Complete Content**:
{'='*60}
{snippet}
{'='*60}
{'[Content truncated]' if truncated else '[Complete content]'}
"""
        
        system_prompt = xml_generation.gen_xml_note_from_chunk_system_prompt()
        user_prompt = xml_generation.gen_xml_note_from_chunk_user_prompt(chunk_info)
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        response = self.llm_client.chat_completion(messages, temperature=0.3)
        
        # Clean XML
        xml_content = response.strip()
        if xml_content.startswith('```xml'):  
            xml_content = xml_content[6:]  
        if xml_content.startswith('```'):
            xml_content = xml_content[3:]
        if xml_content.endswith('```'):  
            xml_content = xml_content[:-3]  
        
        return xml_content.strip()  
    
    def _save_results(self, results: Dict[str, str], chunks: List[DocumentChunk]):  
        """Save extraction results"""  
        # Save merged XML  
        combined_path = os.path.join(self.output_dir, "structured_analysis.xml")  
        
        with self._file_lock:  
            with open(combined_path, 'w', encoding='utf-8') as f:  
                f.write('<?xml version="1.0" encoding="UTF-8"?>\n')  
                f.write(f'<!-- Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} -->\n')  
                f.write(f'<!-- Total chunks: {len(results)} -->\n')  
                f.write('<reports>\n')  
                
                for chunk_id in sorted(results.keys()):  
                    xml_content = results[chunk_id]  
                    if xml_content:  
                        indented = '\n'.join('  ' + line if line.strip() else line  
                                           for line in xml_content.split('\n'))  
                        f.write(indented)  
                        f.write('\n\n')  
                
                f.write('</reports>\n')  
        
        self.log(f"Merged XML saved: {combined_path}")  
        
        # Save individual XML files  
        chunk_map = {c.id: c for c in chunks}  
        chunk_dir = os.path.join(self.output_dir, "xml_by_chunk")  
        
        for chunk_id, xml_content in results.items():  
            if xml_content and chunk_id in chunk_map:  
                chunk = chunk_map[chunk_id]  
                title = chunk.metadata.get('title', 'Unknown')  
                
                safe_name = self._sanitize_filename(f"{chunk_id}_{title}")  
                xml_path = os.path.join(chunk_dir, f"{safe_name}.xml")  
                
                with open(xml_path, 'w', encoding='utf-8') as f:  
                    f.write('<?xml version="1.0" encoding="UTF-8"?>\n')  
                    f.write(f'<!-- Chunk: {chunk_id} -->\n')  
                    f.write(f'<!-- Title: {title} -->\n')  
                    f.write('<reports>\n')  
                    f.write('  ' + xml_content.replace('\n', '\n  '))  
                    f.write('\n</reports>\n')  
    
    def _sanitize_filename(self, filename: str) -> str:  
        """Sanitize filename"""  
        unsafe_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|']  
        for char in unsafe_chars:  
            filename = filename.replace(char, '_')  
        
        return filename[:200] if len(filename) > 200 else filename  
