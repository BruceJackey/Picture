import os  
import json  
from typing import List, Dict  
from datetime import datetime  

from .base_extractor import BaseExtractor  
from ..utils.data_structure import DocumentChunk  
from ..llm.base_client import BaseLLMClient  
from ..prompts import topic_generation  
from ..utils.text_utils import truncate_by_words  


class TopicExtractor(BaseExtractor):  
    """Topic extractor"""  
    
    def __init__(self, llm_client: BaseLLMClient, output_dir: str = "output"):  
        super().__init__("TopicExtractor")  
        self.llm_client = llm_client  
        self.output_dir = output_dir  
        
        os.makedirs(os.path.join(output_dir, "topics_by_chunk"), exist_ok=True)  
    
    def extract(self, chunks: List[DocumentChunk], max_topics: int = 2, **kwargs) -> Dict[str, List[str]]:  
        """  
        Extract topics  
        
        Args:  
            chunks: Document chunk list  
            max_topics: Maximum number of topics to generate per chunk  
            
        Returns:  
            Dictionary mapping chunk_id to topics list  
        """  
        self.log(f"Starting topic extraction, maximum {max_topics} topics per chunk")  
        
        all_topics = {}  
        
        for i, chunk in enumerate(chunks, 1):  
            self.log(f"[{i}/{len(chunks)}] Extracting topics: {chunk.metadata.get('title', chunk.id)}")  
            
            topics = self._extract_topics_for_chunk(chunk, max_topics)  
            all_topics[chunk.id] = topics  
        
        self.log(f"Topic extraction completed, generated {sum(len(t) for t in all_topics.values())} topics in total")  
        
        # Save results  
        self._save_results(all_topics, chunks)  
        
        return all_topics  
    
    def _extract_topics_for_chunk(self, chunk: DocumentChunk, max_topics: int) -> List[str]:  
        """Extract topics for a single chunk"""  
        chunk_title = chunk.metadata.get('title', 'Unknown')  
        
        # Truncate content  
        snippet, truncated = truncate_by_words(chunk.content, max_words=30000)  
        
        chunk_info = f"**Section Title**: {chunk_title}\n**Section Content**: {snippet}{'...' if truncated else ''}\n"  
        
        system_prompt = topic_generation.gen_topic_from_chunk_system_prompt(max_topics)  
        user_prompt = topic_generation.gen_topic_from_chunk_user_prompt(max_topics, chunk_info)  
        
        messages = [  
            {"role": "system", "content": system_prompt},  
            {"role": "user", "content": user_prompt}  
        ]  
        
        try:  
            response = self.llm_client.chat_completion(messages, temperature=0.6)  
            
            # Parse topic list  
            topics = []  
            for line in response.strip().split('\n'):  
                line = line.strip()  
                if line.startswith('-') or line.startswith('*'):  
                    topic = line[1:].strip()  
                    if topic:  
                        topics.append(topic)  
                elif line and not line.startswith('#'):  
                    topics.append(line)  
            
            return topics[:max_topics]  
        
        except Exception as e:  
            self.log(f"Failed to generate topics: {e}", level="error")  
            return []  
    
    def _save_results(self, topics_dict: Dict[str, List[str]], chunks: List[DocumentChunk]):  
        """Save topic results"""  
        # Save merged JSON  
        all_topics_path = os.path.join(self.output_dir, "all_topics.json")  
        with open(all_topics_path, 'w', encoding='utf-8') as f:  
            json.dump(topics_dict, f, ensure_ascii=False, indent=2)  
        
        self.log(f"Merged topics saved: {all_topics_path}")  
        
        # Save individual files  
        chunk_map = {c.id: c for c in chunks}  
        topics_dir = os.path.join(self.output_dir, "topics_by_chunk")  
        
        for chunk_id, topics in topics_dict.items():  
            if topics and chunk_id in chunk_map:  
                chunk = chunk_map[chunk_id]  
                title = chunk.metadata.get('title', 'Unknown')  
                
                safe_name = self._sanitize_filename(f"{chunk_id}_{title}")  
                topic_path = os.path.join(topics_dir, f"{safe_name}_topics.txt")  
                
                with open(topic_path, 'w', encoding='utf-8') as f:  
                    f.write(f"Chunk ID: {chunk_id}\n")  
                    f.write(f"Title: {title}\n")  
                    f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")  
                    f.write("="*60 + "\n\n")  
                    f.write("Topics:\n")  
                    for i, topic in enumerate(topics, 1):  
                        f.write(f"{i}. {topic}\n")  
    
    def _sanitize_filename(self, filename: str) -> str:  
        """Sanitize filename"""  
        unsafe_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|']  
        for char in unsafe_chars:  
            filename = filename.replace(char, '_')  
        return filename[:200]