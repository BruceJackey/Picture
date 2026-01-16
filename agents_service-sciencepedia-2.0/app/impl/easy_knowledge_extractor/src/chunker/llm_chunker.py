import re
import json
from typing import List, Dict, Optional

from .base_chunker import BaseChunker
from ..utils.data_structure import DocumentChunk
from ..llm.base_client import BaseLLMClient
from ..prompts import toc_extraction, chapter_extraction


class LLMChunker(BaseChunker):
    """LLM-based intelligent chapter chunker"""
    
    def __init__(self, llm_client: BaseLLMClient):
        super().__init__("LLMChunker")
        self.llm_client = llm_client
    
    def chunk(self, content: str, **kwargs) -> List[DocumentChunk]:
        """
        Use LLM to intelligently identify and split chapters
        
        Args:
            content: Document content
            
        Returns:
            List of DocumentChunks
        """
        self.log("Starting LLM intelligent chunking")
        
        # 1. Extract table of contents (optional)
        table_of_contents = self._extract_table_of_contents(content)
        
        # 2. Extract chapters
        chapters = self._extract_chapters(content, table_of_contents)
        
        # 3. Convert to DocumentChunk
        chunks = self._convert_to_chunks(chapters)
        
        self.log(f"LLM chunking completed, generated {len(chunks)} chunks in total")
        return chunks
    
    def _extract_table_of_contents(self, content: str, first_num: int = 1000) -> Optional[str]:
        """Extract document table of contents"""
        self.log("Attempting to extract document table of contents...")
        
        lines = content.split('\n')
        first_lines = '\n'.join(lines[:first_num])
        
        # Rule-based extraction of candidate TOC
        candidate_toc = self._extract_toc_candidate(content)
        
        # LLM confirms actual TOC
        if candidate_toc or first_lines:
            toc = self._extract_toc_by_llm(first_lines, candidate_toc)
            if toc:
                self.log("Successfully extracted table of contents")
                return toc
        
        self.log("No table of contents found, will directly analyze titles")
        return None
    
    def _extract_toc_candidate(self, content: str) -> Optional[str]:
        """Rule-based extraction of candidate TOC"""
        lines = content.split('\n')
        
        toc_indicators = [
            r'目\s*录',
            r'Table\s+of\s+Contents?',
            r'CONTENTS?',
            r'TOC',
        ]
        
        toc_start = -1
        for i, line in enumerate(lines[:500]):
            for pattern in toc_indicators:
                if re.search(pattern, line.strip(), re.IGNORECASE):
                    toc_start = i
                    break
            if toc_start >= 0:
                break
        
        if toc_start < 0:
            return None
        
        toc_end = min(toc_start + 300, len(lines))
        candidate = '\n'.join(lines[toc_start:toc_end])
        
        return candidate.strip() if candidate.strip() else None
    
    def _extract_toc_by_llm(self, first_lines: str, candidate_toc: Optional[str]) -> Optional[str]:
        """Use LLM to extract actual table of contents"""
        try:
            prompt = toc_extraction.get_toc_extraction_prompt(candidate_toc, first_lines)
            
            response = self.llm_client.chat_completion(
                messages=[{"role": "user", "content": prompt}]
            )
            
            if not response or "NO_TOC_FOUND" in response:
                return None
            
            lines = [l for l in response.split('\n') if l.strip()]
            if len(lines) < 3:
                return None
            
            return response
        
        except Exception as e:
            self.log(f"LLM TOC extraction failed: {e}", level="warning")
            return None
    
    def _extract_chapters(self, content: str, toc: Optional[str]) -> List[Dict]:
        """Extract chapter information"""
        self.log("Starting chapter extraction...")
        
        # 1. Extract title candidates
        candidates = self._extract_title_candidates(content)
        
        # 2. LLM analysis and selection
        selected = self._llm_analyze_candidates(candidates, toc)
        
        # 3. Calculate content ranges
        chapters = self._calculate_chapter_ranges(selected, candidates, content)
        
        self.log(f"Extracted {len(chapters)} chapters")
        return chapters
    
    def _extract_title_candidates(self, content: str) -> List[Dict]:
        """Extract title candidates"""
        candidates = []
        lines = content.split('\n')
        pos = 0
        
        for i, line in enumerate(lines):
            line_start = pos
            pos += len(line) + 1
            
            # Match Markdown headings
            if match := re.match(r'^(#{1,6})\s+(.+)', line.strip()):
                level = len(match.group(1))
                title = match.group(2).strip()
                
                # Extract context
                context_end = min(len(content), pos + 200)
                after_context = content[pos:context_end].strip()
                
                candidate = {
                    'id': len(candidates),
                    'level': level,
                    'title': title,
                    'line_num': i,
                    'start_pos': line_start,
                    'end_pos': pos - 1,
                    'after_context': after_context[:51],
                    'has_content': len(after_context.strip()) > 50,
                }
                
                candidates.append(candidate)
        
        # Merge and filter
        candidates = self._merge_consecutive_titles(candidates, content)
        candidates = self._filter_empty_candidates(candidates, content)
        
        return candidates
    
    def _merge_consecutive_titles(self, candidates: List[Dict], content: str) -> List[Dict]:
        """Merge consecutive titles"""
        merged = []
        i = 0
        
        while i < len(candidates):
            current = candidates[i]
            titles_to_merge = [current['title']]
            last_idx = i
            
            j = i + 1
            while j < len(candidates):
                if self._should_merge(candidates[last_idx], candidates[j], content):
                    titles_to_merge.append(candidates[j]['title'])
                    last_idx = j
                    j += 1
                else:
                    break
            
            if len(titles_to_merge) > 1:
                current['title'] = ': '.join(titles_to_merge)
                current['end_pos'] = candidates[last_idx]['end_pos']
            
            merged.append(current)
            i = last_idx + 1
        
        return merged
    
    def _should_merge(self, current: Dict, next_title: Dict, content: str) -> bool:
        """Determine whether to merge"""
        if current['level'] < next_title['level']:
            return False
        
        between_content = content[current['end_pos']:next_title['start_pos']].strip()
        
        if len(between_content) < 100 and next_title['has_content']:
            return True
        
        return False
    
    def _filter_empty_candidates(self, candidates: List[Dict], content: str, 
                                 min_chars: int = 50) -> List[Dict]:
        """Filter empty candidates"""
        filtered = []
        
        for i, candidate in enumerate(candidates):
            start = candidate['end_pos']
            end = candidates[i + 1]['start_pos'] if i + 1 < len(candidates) else len(content)
            
            section_content = content[start:end].strip()
            
            # Dynamic threshold
            is_chinese = any('\u4e00' <= c <= '\u9fff' for c in section_content[:100])
            threshold = min_chars if is_chinese else min_chars * 4
            
            if len(section_content) >= threshold:
                filtered.append(candidate)
        
        # Renumber
        for idx, candidate in enumerate(filtered):
            candidate['id'] = idx
        
        return filtered
    
    def _llm_analyze_candidates(self, candidates: List[Dict], toc: Optional[str]) -> List[Dict]:
        """LLM analyze candidates"""
        MAX_BATCH_SIZE = 300
        
        if len(candidates) > MAX_BATCH_SIZE:
            return self._llm_analyze_batched(candidates, toc, MAX_BATCH_SIZE)
        
        return self._llm_analyze_single_batch(candidates, toc)
    
    def _llm_analyze_single_batch(self, candidates: List[Dict], toc: Optional[str], 
                                batch_num: int = None, total_batches: int = None) -> List[Dict]:
        """Single batch LLM analysis"""
        candidate_data = [
            {
                'id': c['id'],
                'level': c['level'],
                'title': c['title'],
                'has_substantial_content': c['has_content'],
                'preview': c['after_context']
            }
            for c in candidates
        ]
        
        prompt = chapter_extraction.get_chapter_extraction_prompt(toc, batch_num, total_batches, candidate_data)
        
        try:
            response = self.llm_client.chat_completion(
                messages=[{"role": "user", "content": prompt}]
            )
            
            # Parse JSON
            json_match = re.search(r'```json\s*\n(.*?)\n```', response, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group(1))
            else:
                result = json.loads(response.strip())
            
            return result.get('selected', [])
        
        except Exception as e:
            self.log(f"LLM analysis failed: {e}", level="warning")
            # Fallback strategy
            return [
                {'candidate_id': c['id'], 'confidence': 0.7, 'reason': 'fallback'}
                for c in candidates if c['has_content']
            ]
    
    def _llm_analyze_batched(self, candidates: List[Dict], toc: Optional[str], 
                            batch_size: int) -> List[Dict]:
        """Batched LLM analysis"""
        all_selected = []
        total_batches = (len(candidates) + batch_size - 1) // batch_size
        
        for i in range(0, len(candidates), batch_size):
            batch = candidates[i:i + batch_size]
            batch_num = i // batch_size + 1
            
            self.log(f"Processing batch {batch_num}/{total_batches}")
            
            try:
                selected = self._llm_analyze_single_batch(batch, toc, batch_num, total_batches)
                all_selected.extend(selected)
            except Exception as e:
                self.log(f"Batch {batch_num} processing failed: {e}", level="warning")
                # Use fallback on failure
                fallback = [{'candidate_id': c['id'], 'confidence': 0.5, 'reason': 'batch_fallback'} 
                        for c in batch if c['has_content']]
                all_selected.extend(fallback) 
        
        # Deduplicate and sort
        all_selected = self._deduplicate_selections(all_selected)
        
        return all_selected

    def _deduplicate_selections(self, selections: List[Dict]) -> List[Dict]:
        """Deduplicate and sort by candidate ID"""
        
        # Use dictionary for deduplication, keep higher confidence
        unique_selections = {}
        
        for sel in selections:
            cid = sel['candidate_id']
            if cid not in unique_selections:
                unique_selections[cid] = sel
            else:
                # If exists, keep the one with higher confidence
                if sel.get('confidence', 0) > unique_selections[cid].get('confidence', 0):
                    unique_selections[cid] = sel
        
        # Sort by candidate ID
        result = sorted(unique_selections.values(), key=lambda x: x['candidate_id'])
        
        return result

    def _calculate_chapter_ranges(self, selected: List[Dict], 
                                  candidates: List[Dict], content: str) -> List[Dict]:
        """Calculate chapter content ranges"""
        chapters = []
        
        for sel in selected:
            cid = sel['candidate_id']
            if cid >= len(candidates):
                continue
            
            candidate = candidates[cid]
            
            chapter = {
                'title': candidate['title'],
                'level': candidate['level'],
                'line_num': candidate['line_num'],
                'start_pos': candidate['start_pos'],
                'confidence': sel.get('confidence', 0.5),
                'reason': sel.get('reason', '')
            }
            
            chapters.append(chapter)
        
        # Sort and calculate end positions
        chapters.sort(key=lambda x: x['start_pos'])
        
        for i, chapter in enumerate(chapters):
            if i < len(chapters) - 1:
                chapter['end_pos'] = chapters[i + 1]['start_pos']
            else:
                chapter['end_pos'] = len(content)
            
            chapter['content'] = content[chapter['start_pos']:chapter['end_pos']].strip()
        
        return chapters
    
    def _convert_to_chunks(self, chapters: List[Dict]) -> List[DocumentChunk]:
        """Convert to DocumentChunk"""
        chunks = []
        
        for i, chapter in enumerate(chapters):
            chunk = DocumentChunk(
                id=str(i),
                content=chapter['content'],
                start_pos=chapter['start_pos'],
                end_pos=chapter['end_pos'],
                metadata={
                    'title': chapter['title'],
                    'level': chapter['level'],
                    'confidence': chapter['confidence'],
                    'reason': chapter.get('reason', ''),
                    'method': 'llm'
                }
            )
            chunks.append(chunk)
        
        return chunks