# Article Writer

An AI-powered article generation system for creating high-quality STEM educational content. This module leverages large language models (LLMs) to automatically generate comprehensive wiki articles based on problem sets, with support for multiple languages and education levels.

## Overview

The Article Writer system:
- 🤖 Generates educational articles using Google's Gemini models (2.5-flash and 2.5-pro)
- 📚 Retrieves and analyzes relevant STEM problems from OpenSearch
- 🌐 Supports multiple languages (English, Chinese)
- 🎯 Creates field-specific and keyword-based articles
- 📝 Outputs articles in multiple formats (XML, JSON, Markdown)
- ⚡ Processes articles in parallel using multi-threaded execution
- 🔗 Automatically inserts cross-references between related articles

## Project Structure

```
article_writer/
├── agents/              # AI agents for content generation
│   ├── retriever_agent.py    # Retrieves and selects relevant problems
│   ├── writer_agent.py       # Generates article content
│   ├── insert_link.py        # Inserts cross-references
│   ├── prompt.py             # Prompt templates and schemas
│   └── schema.py             # Data models
├── pipelines/           # End-to-end processing workflows
│   ├── article_pipeline.py                # Generate field/topic articles
│   ├── keyword_article_pipeline.py        # Generate keyword articles
│   ├── retrieve_pipeline.py               # Retrieve and select problems
│   ├── index_pipeline.py                  # Generate index structures
│   ├── keyword_translation_pipeline.py    # Translate keyword articles
│   ├── keyword_batch_translation_pipeline.py
│   ├── article_insert_link_pipeline.py    # Add cross-references
│   └── fix_article_*.py                   # Article fixing utilities
├── tools/               # External service integrations
│   ├── opensearch.py         # OpenSearch client for problem retrieval
│   ├── openapi.py            # External API client
│   └── db_manager.py         # Database management
├── utils/               # Utility functions
│   ├── xml_utils.py          # XML parsing and manipulation
│   ├── logging_config.py     # Logging configuration
│   └── index2html.py         # Index to HTML conversion
├── configs/             # Configuration files
│   ├── articles.json              # Field/topic article config
│   ├── keyword_articles.json      # Keyword article config
│   ├── retrieve.json              # Problem retrieval config
│   ├── index.json                 # Index generation config
│   └── article_insert_link.json   # Link insertion config
└── scheduler.py         # Multi-threaded job scheduler
```

## Key Components

### Agents

#### RetrieverAgent (`agents/retriever_agent.py`)
Responsible for finding and selecting relevant problems from the database:
- **Query Construction**: Generates query variations for better search coverage
- **Problem Retrieval**: Searches OpenSearch for relevant STEM problems
- **Problem Selection**: Uses LLM to select the most appropriate problems for articles
- **Problem Details**: Fetches complete problem information including solutions

#### WriterAgent (`agents/writer_agent.py`)
Generates article content using LLMs:
- **Article Generation**: Creates structured articles with multiple sections
  - Core concepts (introduction, principles, mechanisms)
  - Applications (real-world examples)
  - Hands-on practices (exercises with solutions)
- **Translation**: Translates articles and keywords between languages
- **Multi-format Output**: Generates XML, JSON, and Markdown formats
- **Problem Integration**: Embeds problem details into articles

#### InsertLink (`agents/insert_link.py`)
Adds cross-references between related articles to improve navigation and SEO.

### Pipelines

Pipelines orchestrate the complete article generation workflow:

1. **Retrieve Pipeline** (`retrieve_pipeline.py`)
   - Searches for relevant problems based on topics
   - Selects appropriate problems for different article sections
   - Generates problem summaries

2. **Article Pipeline** (`article_pipeline.py`)
   - Generates complete articles for field/topic combinations
   - Creates articles with core concepts, applications, and practice problems
   - Outputs in XML, JSON, and Markdown formats

3. **Keyword Article Pipeline** (`keyword_article_pipeline.py`)
   - Generates articles focused on specific keywords/concepts
   - Similar structure to topic articles but without hands-on practices

4. **Index Pipeline** (`index_pipeline.py`)
   - Generates hierarchical index structures
   - Creates navigation trees: Field → Category → Chapter → Topic

5. **Translation Pipelines**
   - `keyword_translation_pipeline.py`: Translates individual keyword articles
   - `keyword_batch_translation_pipeline.py`: Batch translation processing

6. **Link Insertion Pipeline** (`article_insert_link_pipeline.py`)
   - Analyzes articles for cross-reference opportunities
   - Inserts links to related articles

### Tools

- **OpenSearch Client** (`tools/opensearch.py`): Interface for searching and retrieving problems from OpenSearch database
- **OpenAPI Client** (`tools/openapi.py`): Wrapper for external API services
- **DB Manager** (`tools/db_manager.py`): Database connection and query management

### Utilities

- **XML Utils** (`utils/xml_utils.py`): Parse and manipulate XML article content
- **Logging Config** (`utils/logging_config.py`): Centralized logging setup
- **Index2HTML** (`utils/index2html.py`): Convert index structures to HTML

## Configuration

Configuration files are stored in `configs/` directory in JSON format.

### Example: Article Generation Config (`articles.json`)

```json
{
    "report_model": "gemini-2.5-pro",
    "extra_information": "Generated by AI; model: gemini-2.5-pro",
    "audience_group": "general",
    "type": "Feynman_gemini-2.5-pro",
    "language": "English",
    "article_folder": "article_writer/prod_articles/English",
    "source_folder": "article_writer/retrieved_problems",
    "n_workers": 50,
    "fields": [
        {
            "field_name": "Heat and Thermodynamics Undergraduate",
            "education_level": "undergraduate",
            "topic_name": "Carnot Cycle"
        }
    ]
}
```

### Configuration Parameters

- `report_model`: LLM model to use (gemini-2.5-flash or gemini-2.5-pro)
- `language`: Target language (English, Chinese)
- `audience_group`: Target audience (general, student, researcher)
- `type`: Article type identifier
- `article_folder`: Output directory for generated articles
- `source_folder`: Source directory for retrieved problems
- `n_workers`: Number of parallel worker threads
- `fields`: List of field/topic combinations to process

## Usage

### Prerequisites

1. Set up environment variables (create `.env` file):
```bash
LITELLM_PROXY_URL=your_litellm_proxy_url
OPENSEARCH_HOST=your_opensearch_host
OPENSEARCH_USERNAME=your_username
OPENSEARCH_PASSWORD=your_password
```

2. Install dependencies:
```bash
# Install using uv or pip
uv sync
# or
pip install -r requirements.txt
```

### Running Pipelines

#### 1. Retrieve Problems

First, retrieve and select relevant problems for your topics:

```bash
python -m article_writer.pipelines.retrieve_pipeline
```

This will:
- Search OpenSearch for relevant problems
- Use LLM to select appropriate problems
- Save selected problems to JSON files

#### 2. Generate Articles

Generate articles from selected problems:

```bash
python -m article_writer.pipelines.article_pipeline
```

This will:
- Load selected problems
- Generate article sections (core concepts, applications, practices)
- Output XML, JSON, and Markdown files

#### 3. Generate Keyword Articles

For keyword-focused articles:

```bash
python -m article_writer.pipelines.keyword_article_pipeline
```

#### 4. Generate Index

Create hierarchical index structures:

```bash
python -m article_writer.pipelines.index_pipeline
```

#### 5. Translate Articles

Translate articles to another language:

```bash
python -m article_writer.pipelines.keyword_translation_pipeline
```

#### 6. Insert Cross-References

Add links between related articles:

```bash
python -m article_writer.pipelines.article_insert_link_pipeline
```

### Custom Configuration

Modify the configuration files in `configs/` to customize:
- Target fields and topics
- Language settings
- LLM model selection
- Output directories
- Number of parallel workers

## Article Structure

Generated articles follow a standardized structure:

### XML Structure
```xml
<article_name>Topic Name</article_name>
<seo_title>Topic_Name</seo_title>
<related_disciplines>Related fields...</related_disciplines>
<scope>Scope description...</scope>
<key_points>
  <point>Key point 1</point>
  <point>Key point 2</point>
  ...
</key_points>
<introduction>...</introduction>
<principles_and_mechanisms>
  <section_title>Section Title</section_title>
  <content>Section content...</content>
  <subsection>...</subsection>
</principles_and_mechanisms>
<applications>...</applications>
<hands_on_practices>
  <problem>
    <id>problem_id</id>
    <introduction>Problem context...</introduction>
  </problem>
</hands_on_practices>
```

### JSON Structure
The JSON output includes additional metadata:
- `subject`: Field name
- `difficulty`: Education level
- `audience`: Target audience
- `language`: Language code (en-US, zh-CN)
- `type`: Article type
- `appendices`: Includes full problem details with solutions

### Markdown Structure
Human-readable format with:
- Table of contents
- Structured sections
- Problem exercises with links

## Multi-threaded Processing

The scheduler (`scheduler.py`) enables parallel article generation:

```python
from article_writer.scheduler import run_jobs
from article_writer.agents.writer_agent import WriterAgent

agent = WriterAgent()
config = {...}  # Your configuration
inputs = [...]  # List of inputs (topics, keywords, etc.)

# Process with 10 workers
run_jobs(agent, config, inputs, write_article_pipeline, n_workers=10, root_folder="output")
```

Benefits:
- ⚡ Faster processing of large batches
- 🔄 Automatic load balancing across workers
- 📊 Progress tracking and logging per worker
- 🛡️ Error isolation (one failure doesn't stop others)

## Output Examples

### Directory Structure After Generation

```
output/
├── Heat_and_Thermodynamics_Undergraduate/
│   ├── Carnot_Cycle/
│   │   ├── Carnot_Cycle.xml          # Raw article content
│   │   ├── Carnot_Cycle.json         # Structured data
│   │   ├── Carnot_Cycle.md           # Human-readable
│   │   └── selected_problems.json    # Source problems
│   └── topics.csv                     # Index of all topics
├── index.json                         # Hierarchical index
└── logs/                              # Processing logs
```

## Logging

Comprehensive logging is configured automatically:
- Console output for real-time monitoring
- File output for debugging and audit trails
- Per-worker thread identification
- Timestamp-based log files

Log files are saved with format: `article_YYYY-MM-DD_HH-MM-SS.log`

## Language Support

The system supports multiple languages through:

1. **Language Codes**:
   - English: `en-US`
   - Chinese: `zh-CN`

2. **Translation Features**:
   - Full article translation
   - Keyword translation
   - Problem/solution translation
   - Preserves XML structure during translation

3. **Configuration**:
   - Set `language` parameter in config files
   - LLM automatically generates content in target language
   - Translation pipelines for post-generation translation

## Advanced Features

### Problem Analysis
The system can analyze problems before generating articles:
- Extracts key concepts
- Identifies difficulty levels
- Generates problem summaries
- Creates contextual reports

### Article Types
Different article types for different purposes:
- **Feynman**: Explains concepts from first principles
- **Russian**: Problem-solving focused approach
- **Keyword**: Concept-specific deep dives

### Error Handling
Robust error handling throughout:
- Automatic retry logic for API calls
- Malformed response detection and fixing
- Comprehensive error logging
- Graceful degradation

## Troubleshooting

### Common Issues

1. **LLM API Errors**
   - Check LITELLM_PROXY_URL environment variable
   - Verify API credentials
   - Check rate limits

2. **OpenSearch Connection Errors**
   - Verify OPENSEARCH_HOST, USERNAME, PASSWORD
   - Check network connectivity
   - Ensure index exists

3. **Missing Problems**
   - Verify problem IDs exist in OpenSearch
   - Check source_folder configuration
   - Review retrieve pipeline logs

4. **Translation Issues**
   - Ensure language code is correct
   - Check LLM model supports target language
   - Review malformed translation logs

## Development

### Adding New Article Types

1. Create new prompt template in `agents/prompt.py`
2. Add generation method in `agents/writer_agent.py`
3. Create pipeline in `pipelines/`
4. Add configuration file in `configs/`

### Extending Agents

Agents are extensible - you can:
- Add new LLM models by updating model configuration
- Implement new retrieval strategies in `RetrieverAgent`
- Add new output formats in `WriterAgent`
- Create custom processing pipelines

## Performance Considerations

- **Worker Count**: Adjust `n_workers` based on your system and API rate limits
- **Model Selection**: Use `gemini-2.5-flash` for faster generation, `gemini-2.5-pro` for higher quality
- **Batch Size**: Process articles in batches to manage memory usage
- **Caching**: Reuses existing files to avoid regeneration

## Support

For issues and questions:
- Check logs in the `logs/` directory
- Review configuration files
- Examine generated articles for quality issues
- Enable debug logging for detailed troubleshooting

