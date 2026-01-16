import os
import re
import time
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Tuple, Optional, Any
from datetime import datetime
from collections import defaultdict

from .base_extractor import BaseExtractor
from ..utils.data_structure import DocumentChunk, ContentType, NodeExtractionStrategy
from ..utils.text_utils import truncate_by_words
from ..prompts.node_extraction import gen_global_content_type_system, gen_global_content_type_user
from ..prompts.node_extraction import _build_round_prompt_for_node_extraction, _build_user_prompt_for_node_extraction
from ..llm.base_client import BaseLLMClient
from json_repair import repair_json

class StrategySelector:
    """Strategy Selector"""
    
    def __init__(self, llm_client: BaseLLMClient):
        self.llm_client = llm_client
        self.logger = logging.getLogger("StrategySelector")
    
    def detect_book_strategy(self, chunks: List[DocumentChunk], 
                            sample_chunks: int = 3) -> ContentType:
        """
        Detect the content type of the entire book (using only the first few chunks)
        
        Args:
            chunks: All document chunks
            sample_chunks: Sample the first N chunks (default: 3)
            
        Returns:
            Detected content type
        """
        if not chunks:
            self.logger.warning("No chunks provided, using default type")
            return ContentType.MATH_PHYSICS
        
        # Sample the first N chunks
        sample = chunks[:min(sample_chunks, len(chunks))]
        combined_content = "\n\n".join([
            f"【{chunk.metadata.get('title', chunk.id)}】\n{chunk.content[:1000]}"
            for chunk in sample
        ])
        
        # Truncate to avoid exceeding token limit
        snippet, truncated = truncate_by_words(combined_content, max_words=3000)
        
        self.logger.info(f"Analyzing the first {len(sample)} chapters (out of {len(chunks)} total)...")
        
        system_prompt = gen_global_content_type_system()

        truncated_flag =truncated or len(chunks) > sample_chunks 
        user_prompt = gen_global_content_type_user(snippet, sample, truncated_flag)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        try:
            response = self.llm_client.chat_completion(
                messages,
            )
            
            response = response.strip().lower()
            
            # Match type
            type_mapping = {
                'math_physics': ContentType.MATH_PHYSICS,
                'engineering': ContentType.ENGINEERING,
                'theory': ContentType.THEORY,
                'practical': ContentType.PRACTICAL
            }
            
            for key, content_type in type_mapping.items():
                if key in response:
                    self.logger.info(f"Detection result: {content_type.value}")
                    return content_type
            
            self.logger.warning(f"Unable to recognize response: {response}, using default type")
            return ContentType.MATH_PHYSICS
            
        except Exception as e:
            self.logger.error(f"Detection failed: {e}, using default type")
            return ContentType.MATH_PHYSICS


class NodeExtractor(BaseExtractor):
    """Knowledge Graph Node Extractor"""
    
    def __init__(self, 
                 llm_client: BaseLLMClient,
                 output_dir: str = "output",
                 content_type: Optional[ContentType] = None,
                 auto_detect: bool = True,
                 detect_sample_size: int = 3,):
        """
        Args:
            llm_client: LLM client
            output_dir: Output directory
            content_type: Content type (if specified, auto-detection is disabled)
            auto_detect: Whether to auto-detect (when content_type is None)
            detect_sample_size: Number of chunks to sample during auto-detection
        """
        super().__init__("NodeExtractor")
        self.llm_client = llm_client
        self.output_dir = output_dir
        self.auto_detect = auto_detect
        self.detect_sample_size = detect_sample_size
        self._file_lock = threading.Lock()
        
        # If type is specified, initialize strategy directly
        if content_type and content_type != ContentType.AUTO:
            self.content_type = content_type
            self.strategy = NodeExtractionStrategy.get_strategy(content_type)
            self.logger.info(f"Using specified strategy: {self.strategy['name']}")
        else:
            # Delayed initialization (detect during extract)
            self.content_type = None
            self.strategy = None
            if auto_detect:
                self.logger.info(f"Auto-detection mode (will analyze the first {detect_sample_size} chapters)")

        # Create output directory
        self._setup_directories()
    
    def _setup_directories(self):
        """Create output directory structure"""
        dirs = [
            self.output_dir,
            os.path.join(self.output_dir, "nodes_by_chunk"),
        ]
        for d in dirs:
            os.makedirs(d, exist_ok=True)
    
    def extract(self, chunks: List[DocumentChunk], max_workers: int = 4, **kwargs) -> Dict[str, List[Dict]]:
        """
        Extract knowledge graph nodes
        
        Args:
            chunks: List of document chunks
            max_workers: Number of parallel threads
            
        Returns:
            Dictionary mapping chunk_id to extracted nodes
        """
        # If no strategy yet, detect first
        if self.strategy is None:
            if self.auto_detect:               
                selector = StrategySelector(self.llm_client)
                self.content_type = selector.detect_book_strategy(
                    chunks, 
                    sample_chunks=self.detect_sample_size
                )
                self.strategy = NodeExtractionStrategy.get_strategy(self.content_type)
                
                self.logger.info(f"Detection complete, using strategy: {self.strategy['name']}")
            else:
                # Use default strategy
                self.content_type = ContentType.MATH_PHYSICS
                self.strategy = NodeExtractionStrategy.get_strategy(self.content_type)
                self.logger.info(f"Using default strategy: {self.strategy['name']}")
        
        self.logger.info(f"Starting node extraction - {len(chunks)} chunks, {max_workers} threads")
        self.logger.info(f"Strategy: {self.strategy['name']}")
        self.logger.info(f"Node types: {', '.join(self.strategy['node_types'])}")
        
        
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
                    result_id, nodes = future.result()
                    results[result_id] = nodes
                    completed += 1
                    
                    progress = (completed / len(chunks)) * 100
                    self.logger.info(f"Progress: {completed}/{len(chunks)} ({progress:.1f}%)")
                
                except Exception as e:
                    self.logger.error(f"Failed to process chunk {chunk_id}: {e}")
                    results[chunk_id] = []
        
        total_time = time.time() - start_time
        total_nodes = sum(len(nodes) for nodes in results.values())
        
        self.logger.info(f"Completed! Time: {total_time:.1f}s, Nodes: {total_nodes}")
        
        # Save results
        self._save_results(results, chunks)
        
        return results
    
    def _extract_single_chunk(self, index: int, chunk: DocumentChunk) -> Tuple[str, List[Dict]]:
        """Extract nodes from a single chunk"""
        chunk_id = chunk.id
        chunk_title = chunk.metadata.get('title', f'Chunk {chunk_id}')
        
        self.logger.info(f"[{index}] Processing: {chunk_title}")
        
        try:
            # Use unified strategy
            nodes = self._multi_round_extraction(chunk)
            return chunk_id, nodes
        
        except Exception as e:
            self.logger.error(f"[{index}] Failed: {e}")
            return chunk_id, []
    
    def _multi_round_extraction(self, chunk: DocumentChunk) -> List[Dict]:
        """Multi-round node extraction"""
        all_nodes = []
        
        for round_config in self.strategy['rounds']:
            round_num = round_config['round']
            round_name = round_config['name']
            
            round_results = self._execute_round(
                chunk, round_config, all_nodes
            )
            
            # Add round and strategy information
            for node in round_results:
                node['extraction_round'] = round_num
                node['round_name'] = round_name
                node['chunk_id'] = chunk.id
                node['strategy_name'] = self.strategy['name']
                if round_num >= 4:
                    node['is_supplementary'] = True
            
            all_nodes.extend(round_results)
        
        return all_nodes
    
    def _execute_round(self, chunk: DocumentChunk,
                      round_config: Dict, previous_nodes: List[Dict]) -> List[Dict]:
        """Execute single round extraction"""
        system_prompt = _build_round_prompt_for_node_extraction(round_config, previous_nodes, self.strategy)
        user_prompt = _build_user_prompt_for_node_extraction(chunk, round_config)
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        try:
            response = self.llm_client.chat_completion(messages)
            results = self._parse_node_response(response, chunk.id, round_config['round'])
            return results
        
        except Exception as e:
            self.logger.error(f"_execute_round failed: {e}")
            return []
    
    def _parse_node_response(self, response: str, chunk_id: str, round_num: int) -> List[Dict]:
        """Parse node data returned by LLM"""
        try:
            response = response.strip()
            
            # Extract JSON content
            json_match = re.search(r'```json\s*\n(.*?)\n```', response, re.DOTALL)
            if json_match:
                result = json_match.group(1)
            else:
                result = response.strip()
            
            try:
                items = json.loads(result)
            except json.JSONDecodeError as e:
                try:
                    repaired_json = repair_json(result)
                    items = json.loads(repaired_json)
                except Exception as repair_error:
                    return []
            
            if not isinstance(items, list):
                items = [items]
            
            # Special handling for Round 5
            if round_num == 5:
                return self._process_round5_actions(items, chunk_id)
            
            # Ensure chunk_id
            nodes = []
            for item in items:
                if 'chunk_id' not in item:
                    item['chunk_id'] = chunk_id
                nodes.append(item)
            
            return nodes
                    
        except Exception as e:
            self.logger.error(f"Unexpected error while processing response: {e}")
            return []
    
    def _process_round5_actions(self, actions: List[Dict], chunk_id: str) -> List[Dict]:
        """Process various actions from Round 5"""
        nodes = []
        
        for action_item in actions:
            action = action_item.get('action', '')
            
            if action == 'add_node':
                # Supplementary node
                if 'chunk_id' not in action_item:
                    action_item['chunk_id'] = chunk_id
                nodes.append(action_item)
                
            elif action in ['update_attributes', 'merge_nodes', 'disambiguation']:
                # Other actions recorded as metadata
                action_item['item_type'] = action
                action_item['chunk_id'] = chunk_id
                nodes.append(action_item)
        
        return nodes
    
    def _save_results(self, results: Dict[str, List[Dict]], chunks: List[DocumentChunk]):
        """Save extraction results"""
        # Merge all nodes
        all_nodes = []
        for chunk_id, nodes in results.items():
            all_nodes.extend(nodes)
        
        # Separate nodes and operations
        regular_nodes = []
        attribute_updates = []
        merge_suggestions = []
        disambiguation_suggestions = []
        
        for item in all_nodes:
            item_type = item.get('item_type', 'node')
            action = item.get('action', '')
            
            if action == 'add_node' or item_type == 'node':
                regular_nodes.append(item)
            elif action == 'update_attributes' or item_type == 'update_attributes':
                attribute_updates.append(item)
            elif action == 'merge_nodes' or item_type == 'merge_nodes':
                merge_suggestions.append(item)
            elif action == 'disambiguation' or item_type == 'disambiguation':
                disambiguation_suggestions.append(item)
        
        with self._file_lock:
            # 1. JSONL format (regular nodes only)
            nodes_path = os.path.join(self.output_dir, "extracted_nodes.jsonl")
            with open(nodes_path, 'w', encoding='utf-8') as f:
                for node in regular_nodes:
                    f.write(json.dumps(node, ensure_ascii=False) + '\n')
            
            self.logger.info(f"Nodes saved: {nodes_path} ({len(regular_nodes)} nodes)")
            
            # 2. Attribute update suggestions
            if attribute_updates:
                updates_path = os.path.join(self.output_dir, "attribute_updates.jsonl")
                with open(updates_path, 'w', encoding='utf-8') as f:
                    for update in attribute_updates:
                        f.write(json.dumps(update, ensure_ascii=False) + '\n')
                self.logger.info(f"Attribute update suggestions: {updates_path} ({len(attribute_updates)} items)")
            
            # 3. Merge suggestions
            if merge_suggestions:
                merge_path = os.path.join(self.output_dir, "merge_suggestions.jsonl")
                with open(merge_path, 'w', encoding='utf-8') as f:
                    for merge in merge_suggestions:
                        f.write(json.dumps(merge, ensure_ascii=False) + '\n')
                self.logger.info(f"Merge suggestions: {merge_path} ({len(merge_suggestions)} items)")
            
            # 4. Disambiguation suggestions
            if disambiguation_suggestions:
                disamb_path = os.path.join(self.output_dir, "disambiguation_suggestions.jsonl")
                with open(disamb_path, 'w', encoding='utf-8') as f:
                    for disamb in disambiguation_suggestions:
                        f.write(json.dumps(disamb, ensure_ascii=False) + '\n')
                self.logger.info(f"Disambiguation suggestions: {disamb_path} ({len(disambiguation_suggestions)} items)")
            
            # 5. Complete JSON format
            complete_path = os.path.join(self.output_dir, "nodes_complete.json")
            with open(complete_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "nodes": regular_nodes,
                    "attribute_updates": attribute_updates,
                    "merge_suggestions": merge_suggestions,
                    "disambiguation_suggestions": disambiguation_suggestions,
                    "metadata": {
                        "created_at": datetime.now().isoformat(),
                        "strategy": self.strategy['name'],
                        "content_type": self.content_type.value if self.content_type else "unknown",
                        "detection_method": "auto" if self.auto_detect else "manual",
                        "sample_size": self.detect_sample_size if self.auto_detect else None,
                        "total_chunks": len(results),
                        "total_nodes": len(regular_nodes),
                        "total_updates": len(attribute_updates),
                        "total_merges": len(merge_suggestions),
                        "total_disambiguations": len(disambiguation_suggestions)
                    }
                }, f, ensure_ascii=False, indent=2)
            
            self.logger.info(f"Complete data: {complete_path}")
            
            # 6. Readable Markdown report
            self._generate_readable_report(regular_nodes)
            
            # 7. Save by chunk
            self._save_by_chunk(results, chunks)
            
            # 8. Statistics
            self._generate_statistics(regular_nodes)
    
    def _generate_readable_report(self, nodes: List[Dict]):
        """Generate readable Markdown report"""
        md_path = os.path.join(self.output_dir, "extraction_report.md")
        
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(f"# Knowledge Graph Node Extraction Report\n\n")
            f.write(f"Generated At: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"Extraction Strategy: **{self.strategy['name']}**\n\n")
            f.write(f"Content Type: **{self.content_type.value if self.content_type else 'unknown'}**\n\n")
            f.write(f"Total Nodes: **{len(nodes)}**\n\n")
            f.write("---\n\n")
            
            # Group by type
            type_groups = defaultdict(list)
            for node in nodes:
                node_type = node.get('node_type', 'Unknown')
                type_groups[node_type].append(node)
            
            for node_type in sorted(type_groups.keys()):
                node_list = type_groups[node_type]
                f.write(f"## {node_type} ({len(node_list)} nodes)\n\n")
                
                for i, node in enumerate(node_list, 1):
                    name = node.get('name', 'N/A')
                    description = node.get('description', '')
                    confidence = node.get('confidence', 0.0)
                    round_num = node.get('extraction_round', 'N/A')
                    
                    f.write(f"### {i}. {name}\n\n")
                    f.write(f"- **ID**: `{node.get('id', 'N/A')}`\n")
                    f.write(f"- **Confidence**: {confidence:.2f}\n")
                    f.write(f"- **Extraction Round**: Round {round_num}\n")
                    
                    if node.get('aliases'):
                        f.write(f"- **Aliases**: {', '.join(node['aliases'])}\n")
                    
                    if description:
                        f.write(f"- **Description**: {description}\n")
                    
                    if node.get('latex'):
                        f.write(f"- **Formula**: `{node['latex']}`\n")
                    
                    if node.get('assumptions'):
                        f.write(f"- **Assumptions**: {node['assumptions']}\n")
                    
                    if node.get('conclusions'):
                        f.write(f"- **Conclusions**: {node['conclusions']}\n")
                    
                    evidence = node.get('evidence', '')
                    if evidence:
                        f.write(f"- **Evidence**: \"{evidence}\"\n")
                    
                    if node.get('is_supplementary'):
                        f.write(f"- **Supplementary**: Added in Round {round_num}\n")
                    
                    f.write(f"- **Source**: {node.get('chunk_id', 'N/A')}\n\n")
        
        self.logger.info(f"Readable report: {md_path}")
    
    def _save_by_chunk(self, results: Dict[str, List[Dict]], chunks: List[DocumentChunk]):
        """Save nodes by chunk"""
        chunk_dir = os.path.join(self.output_dir, "nodes_by_chunk")
        chunk_map = {c.id: c for c in chunks}
        
        for chunk_id, nodes in results.items():
            if not nodes or chunk_id not in chunk_map:
                continue
                
            chunk = chunk_map[chunk_id]
            title = chunk.metadata.get('title', 'Unknown')
            safe_name = self._sanitize_filename(f"{chunk_id}_{title}")
            
            chunk_path = os.path.join(chunk_dir, f"{safe_name}.json")
            with open(chunk_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "chunk_id": chunk_id,
                    "title": title, 
                    "nodes": nodes,
                    "node_count": len(nodes)
                }, f, ensure_ascii=False, indent=2)
    
    def _generate_statistics(self, nodes: List[Dict]):
        """Generate statistics"""
        # Node type distribution
        type_counts = defaultdict(int)
        round_counts = defaultdict(int)
        confidences = []
        
        for node in nodes:
            node_type = node.get('node_type', 'Unknown')
            round_num = node.get('extraction_round', 0)
            confidence = node.get('confidence', 0.0)
            
            type_counts[node_type] += 1
            round_counts[round_num] += 1
            confidences.append(confidence)
        
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        
        stats = {
            "summary": {
                "total_nodes": len(nodes),
                "avg_confidence": round(avg_confidence, 3),
                "strategy": self.strategy['name'],
                "content_type": self.content_type.value if self.content_type else "unknown"
            },
            "type_distribution": dict(type_counts),
            "round_distribution": dict(sorted(round_counts.items())),
            "confidence_ranges": {
                "high (>=0.8)": sum(1 for c in confidences if c >= 0.8),
                "medium (0.5-0.8)": sum(1 for c in confidences if 0.5 <= c < 0.8),
                "low (<0.5)": sum(1 for c in confidences if c < 0.5)
            }
        }
        
        stats_path = os.path.join(self.output_dir, "extraction_statistics.json")
        with open(stats_path, 'w', encoding='utf-8') as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Statistics: {stats_path}")
        
        # Print summary
        self.logger.info("=" * 60)
        self.logger.info("Node Extraction Statistics Summary:")
        self.logger.info(f"  Total nodes: {stats['summary']['total_nodes']}")
        self.logger.info(f"  Average confidence: {stats['summary']['avg_confidence']:.3f}")
        self.logger.info("  Type distribution:")
        for node_type, count in sorted(type_counts.items(), key=lambda x: x[1], reverse=True):
            self.logger.info(f"    {node_type}: {count}")
        self.logger.info("  Round distribution:")
        for round_num, count in sorted(round_counts.items()):
            self.logger.info(f"    Round {round_num}: {count}")
        self.logger.info("=" * 60)
    
    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize filename"""
        unsafe_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|']
        for char in unsafe_chars:
            filename = filename.replace(char, '_')
        return filename[:200] if len(filename) > 200 else filename