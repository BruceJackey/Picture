import hashlib
from typing import List

from .base_chunker import BaseChunker
from ..utils.data_structure import DocumentChunk


class SimpleChunker(BaseChunker):
    """Simple size-based document chunker"""
    
    def __init__(self, chunk_size: int = 3000, overlap: int = 300):
        super().__init__("SimpleChunker")
        self.chunk_size = chunk_size
        self.overlap = overlap
    
    def chunk(self, content: str, **kwargs) -> List[DocumentChunk]:
        """
        Split document by fixed size
        
        Args:
            content: Document content
            
        Returns:
            List of DocumentChunks
        """
        self.log(f"Starting chunking, document length: {len(content)}, chunk_size: {self.chunk_size}")
        
        chunks = []
        text = content.strip()
        
        start_pos = 0
        chunk_index = 0
        
        while start_pos < len(text):
            # Calculate end position
            end_pos = min(start_pos + self.chunk_size, len(text))
            
            # Smart boundary adjustment
            if end_pos < len(text):
                end_pos = self._find_smart_boundary(text, start_pos, end_pos)
            
            # Extract content
            chunk_content = text[start_pos:end_pos].strip()
            
            if chunk_content:
                chunk_id = self._generate_chunk_id(chunk_index, chunk_content)
                
                chunk = DocumentChunk(
                    id=chunk_id,
                    content=chunk_content,
                    start_pos=start_pos,
                    end_pos=end_pos,
                    metadata={
                        "chunk_index": chunk_index,
                        "char_count": len(chunk_content),
                        "is_last": end_pos >= len(text),
                        "method": "simple"
                    }
                )
                
                chunks.append(chunk)
                chunk_index += 1
            
            # Calculate next start position (with overlap)
            next_start = end_pos - self.overlap
            if next_start <= start_pos:
                next_start = start_pos + max(1, self.chunk_size // 2)
            
            start_pos = next_start
            
            if end_pos >= len(text):
                break
        
        self.log(f"Chunking completed, generated {len(chunks)} chunks in total")
        return chunks
    
    def _find_smart_boundary(self, text: str, start: int, end: int) -> int:
        """
        Intelligently find split boundary
        
        Priority: paragraph > period > newline
        """
        min_pos = start + int(self.chunk_size * 0.7)
        
        # 1. Try to split at paragraph boundary
        last_paragraph = text.rfind('\n\n', min_pos, end)
        if last_paragraph != -1:
            return last_paragraph + 2
        
        # 2. Try to split after period
        for punct in ['。', '.']:
            last_sentence = text.rfind(punct, min_pos, end)
            if last_sentence != -1:
                return last_sentence + 1
        
        # 3. Try to split at newline
        last_line = text.rfind('\n', min_pos, end)
        if last_line != -1:
            return last_line + 1
        
        return end
    
    def _generate_chunk_id(self, index: int, content: str) -> str:
        """Generate chunk ID"""
        hash_input = f"{index}_{content[:100]}"
        return hashlib.md5(hash_input.encode()).hexdigest()[:12]