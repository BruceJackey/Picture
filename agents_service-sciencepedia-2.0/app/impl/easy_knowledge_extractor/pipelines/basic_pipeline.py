import os
import re
import sys
import yaml
import math
import argparse
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

from pathlib import Path

_p = Path(__file__).resolve()
for _dir in [_p.parent, *_p.parents]:
    if (_dir / "src").exists() and str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))
        break

from dotenv import load_dotenv
load_dotenv()

from src import (
    AzureOpenAIClient,
    OpenAIClient,
    MathpixParser,
    SimpleChunker,
    LLMChunker,
    XMLExtractor,
    TopicExtractor,
    NodeExtractor,
    setup_logger,
    save_to_json,
    load_from_json
)


class Basic_Pipeline:
    """Knowledge processing pipeline"""
    
    def __init__(self, config: Dict[str, Any], pdf_parser=None):
        """
        Initialize pipeline
        
        Args:
            config: Configuration dictionary
            pdf_parser: PDF parser instance
        """
        self.config = config
        self.pdf_parser = pdf_parser
        self.logger = setup_logger(
            'Basic_Pipeline',
            log_file=self.config.get('log_file', 'output/pipeline.log')
        )
        
        # initial llm client
        self.llm_client = self._init_llm_client()
        
        # 统计信息
        self.stats = {
            'start_time': datetime.now(),
            'processed_docs': 0,
            'failed_docs': 0,
            'total_chunks': 0,
            'total_topics': 0,
            'pdf_parsed': 0,
            'markdown_processed': 0
        }
    
    def _init_llm_client(self):
        """Initialize LLM client"""
        llm_config = self.config['llm']
        
        if llm_config['provider'] == 'openai':
            return OpenAIClient(
                api_key=llm_config['api_key'],
                base_url=llm_config['base_url'],
                model_name=llm_config['model_name'],
                temperature=llm_config.get('temperature', 0.6)
            )
        elif llm_config['provider'] == 'azure_openai':
            return AzureOpenAIClient(
                api_key=llm_config['api_key'],
                base_url=llm_config['base_url'],
                api_version=llm_config.get("api_version", "2024-12-01-preview"),
                model_name=llm_config['model_name'],
                temperature=llm_config.get('temperature', 0.6)
            )
        else:
            raise ValueError(f"Unsupported LLM provider: {llm_config['provider']}")
    
    def process_document(self, file_path: str, doc_name: str = '') -> Dict[str, Any]:
        """
        Process single document
        
        Args:
            file_path: Document path
            
        Returns:
            Processing result dictionary
        """
        if not doc_name:
            doc_name = Path(file_path).stem
        file_ext = Path(file_path).suffix.lower()
        
        self.logger.info(f"Start processing document: {doc_name} ({file_ext})")
        print(f"\n{'='*70}")
        print(f"Processing document: {doc_name}")
        print(f"{'='*70}")
        
        try:
            # 1. Read/parse document
            print(f"[1/4] Reading document ({file_ext})...")
            content = self._load_document(file_path, file_ext)
            print(f"  ✓ Document length: {len(content):,} characters")
            
            # 2. Chunking
            print(f"[2/4] Chunking document...")
            chunks = self._chunk_document(content)
            self.stats['total_chunks'] += len(chunks)
            print(f"  ✓ Generated {len(chunks)} chunks")
            
            # 3. Create document-specific output directory
            doc_output_dir = os.path.join(self.config['output_dir'], doc_name)
            os.makedirs(doc_output_dir, exist_ok=True)
            
            # Save chunks
            chunks_data = [chunk.to_dict() for chunk in chunks]
            save_to_json(chunks_data, os.path.join(doc_output_dir, "chunks.json"))
            
            # Save markdown (if converted from PDF)
            if file_ext == '.pdf':
                md_path = os.path.join(doc_output_dir, f"{doc_name}.md")
                with open(md_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f"  ✓ Markdown saved: {md_path}")
            
            # 4. Knowledge extraction
            print(f"[3/4] Knowledge extraction...")
            results = {}
            extraction_doc_output_dir = os.path.join(doc_output_dir, 'extraction_result')
            if self.config['extractor']['extract_xml']:
                print(f"  → Extracting XML knowledge...")
                xml_extractor = XMLExtractor(self.llm_client, output_dir=extraction_doc_output_dir)
                results['xml'] = xml_extractor.extract(
                    chunks,
                    max_workers=self.config['extractor']['max_workers']
                )
                successful = sum(1 for v in results['xml'].values() if v)
                print(f"  ✓ XML extraction complete: {successful}/{len(chunks)} successful")
            
            if self.config['extractor']['extract_topics']:
                print(f"  → Extracting topics...")
                topic_extractor = TopicExtractor(self.llm_client, output_dir=extraction_doc_output_dir)
                results['topics'] = topic_extractor.extract(
                    chunks,
                    max_topics=self.config['extractor']['max_topics']
                )
                
                total_topics = sum(len(topics) for topics in results['topics'].values())
                self.stats['total_topics'] += total_topics
                print(f"  ✓ Topic extraction complete: generated {total_topics} topics")
            
            if self.config['extractor']['extract_node']:
                print(f"  → Extracting nodes...")
                node_extractor = NodeExtractor(
                    llm_client=self.llm_client,
                    output_dir=extraction_doc_output_dir
                )
                results['node'] = node_extractor.extract(
                    chunks,
                    max_workers=self.config['extractor']['max_workers']
                )
                successful = sum(1 for v in results['node'].values() if v)
                print(f"  ✓ node extraction complete: {successful}/{len(chunks)} successful")
                           

            # 5. Complete
            print(f"[4/4] Saving results...")
            self.stats['processed_docs'] += 1
            
            if file_ext == '.pdf':
                self.stats['pdf_parsed'] += 1
            else:
                self.stats['markdown_processed'] += 1
            
            self.logger.info(f"Document processing complete: {doc_name}")
            print(f"  ✓ Output directory: {doc_output_dir}")
            
            return {
                'status': 'success',
                'doc_name': doc_name,
                'file_type': file_ext[1:],
                'chunks_count': len(chunks),
                'output_dir': doc_output_dir,
                'results': results
            }
        
        except Exception as e:
            self.stats['failed_docs'] += 1
            self.logger.error(f"Failed to process document {doc_name}: {e}")
            print(f"  ✗ Error: {e}")
            
            import traceback
            traceback.print_exc()
            
            return {
                'status': 'failed',
                'doc_name': doc_name,
                'error': str(e)
            }
    
    def _load_document(self, file_path: str, file_ext: str) -> str:
        """
        Load document content
        
        Args:
            file_path: File path
            file_ext: File extension
            
        Returns:
            Markdown text content of the document
        """
        if file_ext == '.pdf':
            # Use PDF parser
            if self.pdf_parser is None:
                raise ValueError(
                    "PDF parser not configured, cannot process PDF files.\n"
                    "Please pass pdf_parser parameter when initializing Pipeline, or manually convert PDF to Markdown first."
                )
            
            # Create temporary output directory
            temp_dir = os.path.join(self.config['output_dir'], '_temp_pdf')
            os.makedirs(temp_dir, exist_ok=True)
            
            # Parse PDF to Markdown
            markdown_content = self.pdf_parser.parse(
                file_path=file_path,
                output_path=temp_dir,
                convert_to_md=True
            )
            
            return markdown_content
        
        elif file_ext in ['.md', '.markdown', '.txt']:
            # Read text file directly
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        
        else:
            raise ValueError(
                f"Unsupported file format: {file_ext}\n"
                f"Supported formats: .pdf (requires parser configuration), .md, .markdown, .txt"
            )
    
    def _chunk_document(self, content: str) -> List:
        """Chunk document"""
        chunker_config = self.config['chunker']
        
        if chunker_config['type'] == 'llm':
            print(f"  Using LLM smart chunker...")
            chunker = LLMChunker(self.llm_client)
            return chunker.chunk(content)
        else:
            print(f"  Using simple chunker (size={chunker_config['chunk_size']}, overlap={chunker_config['overlap']})")
            chunker = SimpleChunker(
                chunk_size=chunker_config['chunk_size'],
                overlap=chunker_config['overlap']
            )
            return chunker.chunk(content)
    
    def process_batch(self, file_paths: List[str]) -> Dict[str, Any]:
        """
        Batch process multiple documents
        
        Args:
            file_paths: List of document paths
            
        Returns:
            Batch processing results
        """
        self.logger.info(f"Start batch processing {len(file_paths)} documents")
        print(f"\n{'='*70}")
        print(f"Batch processing: {len(file_paths)} documents")
        print(f"{'='*70}")
        
        results = []
        
        for i, file_path in enumerate(file_paths, 1):
            print(f"\n[{i}/{len(file_paths)}] {Path(file_path).name}")
            result = self.process_document(file_path)
            results.append(result)
        
        # Generate summary report
        print(f"\n{'='*70}")
        print("Generating processing report...")
        print(f"{'='*70}")
        report = self._generate_report(results)
        
        # Save report
        report_path = os.path.join(self.config['output_dir'], 'batch_report.json')
        save_to_json(report, report_path)
        print(f"\n✓ Report saved: {report_path}")
        
        return report

    def process_charge_photon(self) -> dict:
        input_tokens = int(getattr(self.llm_client, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(self.llm_client, "completion_tokens", 0) or 0)

        pricing = {
            "input_per_mtok": 1.1,
            "output_per_mtok": 4.4,
            "rmb_ratio": 7.2,
            "photon_ratio": 100.0,
            "benefit_ratio": 2.0
        }
        MTOK = 1_000_000
        bucket_size = 100 

        factor = pricing["rmb_ratio"] * pricing["photon_ratio"] * pricing["benefit_ratio"] / MTOK

        in_photon  = input_tokens  * pricing["input_per_mtok"]  * factor
        out_photon = output_tokens * pricing["output_per_mtok"] * factor
        total_photon = in_photon + out_photon

        billed_photons = int(math.ceil(total_photon / bucket_size) * bucket_size) if total_photon > 0 else 0
        rounding_delta = billed_photons - total_photon  

        return {
            "photons": billed_photons, 
            "breakdown": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "input_photons": round(in_photon, 6),
                "output_photons": round(out_photon, 6),
                "subtotal_photons": round(total_photon, 6),
                "rounding_bucket": bucket_size,
                "rounding_delta": round(rounding_delta, 6),
                "pricing": pricing,
                "unit": {
                    "price_unit": "$/MTok",
                    "exchange": "USD->RMB",
                    "photon_ratio": "RMB->photon",
                }
            }
        }
    
    def _generate_report(self, results: List[Dict]) -> Dict[str, Any]:
        """Generate processing report"""
        self.stats['end_time'] = datetime.now()
        self.stats['duration'] = (
            self.stats['end_time'] - self.stats['start_time']
        ).total_seconds()
        self.stats['end_time'] = self.stats['end_time'].isoformat() 
        self.stats['start_time'] = self.stats['start_time'].isoformat()               
        report = {
            'timestamp': datetime.now().isoformat(),
            'statistics': self.stats,
            'llm_usage': self.llm_client.get_usage_stats(),
            'summary': {
                'total_documents': len(results),
                'successful': self.stats['processed_docs'],
                'failed': self.stats['failed_docs'],
                'pdf_parsed': self.stats['pdf_parsed'],
                'markdown_processed': self.stats['markdown_processed'],
                'total_chunks': self.stats['total_chunks'],
                'total_topics': self.stats['total_topics']
            }
        }
        
        return report


def load_config(config_path: str = None) -> Dict[str, Any]:
    """
    Load configuration
    
    Args:
        config_path: Configuration file path, use default config if None
        
    Returns:
        Configuration dictionary
    """
    if config_path and os.path.exists(config_path):
        with open(config_path, 'r', encoding='utf-8') as f:
            content = f.read()
        pattern = re.compile(r'\$\{([^}]+)\}')
        content = pattern.sub(lambda m: os.environ.get(m.group(1), m.group(0)), content)
    return yaml.safe_load(content) 



def parse_args():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description='Easy Knowledge Extractor - Knowledge Extraction Tool',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s input.md
  %(prog)s doc1.md doc2.md doc3.md
  %(prog)s input.md -c config.yaml
  %(prog)s input.md -o my_output/

Configuration:
  Edit config.yaml file for detailed configuration
  Environment variables: OPENAI_API_KEY, OPENAI_BASE_URL
        """
    )
    
    parser.add_argument(
        'files',
        nargs='+',
        help='Document files to process'
    )
    
    parser.add_argument(
        '-c', '--config',
        default=None,
        help='Configuration file path (default: use built-in config)'
    )
    
    parser.add_argument(
        '-o', '--output',
        default=None,
        help='Output directory (default: output)'
    )
    
    return parser.parse_args()


def main():
    """Main function"""
    # Parse command line arguments
    args = parse_args()
    
    # Load configuration
    config = load_config(args.config)
    # Command line arguments override config
    if args.output:
        config['output_dir'] = args.output
    
    # Validate API key
    if not config['llm']['api_key']:
        print("\nError: OpenAI API key not provided")
        print("Please set it using one of the following methods:")
        print("  1. Environment variable: export OPENAI_API_KEY=YOUR_KEY")
        print("  2. Configuration file: set in config.yaml")
        return
    
    # 验证输入文件
    valid_files = []
    md_files = []
    pdf_files = []
    pdf_parser_flag = False
    for file_path in args.files:
        if not os.path.isfile(file_path):
            print(f"Warning: Not a file, skipping: {file_path}")
        else:
            ext = Path(file_path).suffix.lower()
            if ext == '.pdf':
                pdf_files.append(file_path)
            elif ext in ['.md', '.markdown', '.txt']:
                md_files.append(file_path)
            else:
                print(f"Warning: Unsupported file format, skipping: {file_path}")
    
    # Check PDF files
    if pdf_files:
        pdf_parser_flag = True
        if config['parser']['type'] == 'mathpix':
            mathpix_api_id = config['parser']['mathpix_api_id']
            mathpix_api_key = config['parser']['mathpix_api_key']
        else:
            print("\nError: No valid pdf parser")
            return           
        print(f"\nFound {len(pdf_files)} PDF files, need to configure pdf_parser first")
    
    if not md_files and not pdf_files:
        print("\nError: No valid input files")
        return
    valid_files = md_files + pdf_files
    # Display configuration summary
    print("\nConfiguration Summary:")
    print(f"  LLM model:      {config['llm']['model_name']}")
    print(f"  Chunker:        {config['chunker']['type']}")
    print(f"  Output dir:     {config['output_dir']}")
    print(f"  Extract XML:    {'Yes' if config['extractor']['extract_xml'] else 'No'}")
    print(f"  Extract topics: {'Yes' if config['extractor']['extract_topics'] else 'No'}")
    print(f"  Document count: {len(valid_files)}")
    
    # Initialize pipeline
    try:
        if pdf_parser_flag:
            mathpix_pdf_parser = MathpixParser(api_id = mathpix_api_id, api_key = mathpix_api_key)
        else:
            mathpix_pdf_parser = None
        pipeline = Basic_Pipeline(config, pdf_parser=mathpix_pdf_parser)
    except Exception as e:
        print(f"\nPipeline initialization failed: {e}")
        return
    
    report = pipeline.process_batch(valid_files)
    
    print("\n" + "=" * 70)
    print("Processing Complete!")
    print("=" * 70)
    print(f"Total documents: {report['summary']['total_documents']}")
    print(f"Successful:      {report['summary']['successful']}")
    print(f"Failed:          {report['summary']['failed']}")
    print(f"Total chunks:    {report['summary']['total_chunks']}")
    print(f"Total topics:    {report['summary']['total_topics']}")
    print(f"Duration:        {report['statistics']['duration']:.1f}s")
    print(f"\nLLM Token Usage:")
    print(f"  Total:         {report['llm_usage']['total_tokens']:,}")
    print(f"  Prompt:        {report['llm_usage']['prompt_tokens']:,}")
    print(f"  Completion:    {report['llm_usage']['completion_tokens']:,}")
    
    print(f"\n All outputs saved to: {config['output_dir']}/")
    print(f" Detailed report: {config['output_dir']}/batch_report.json")


if __name__ == "__main__":
    main()