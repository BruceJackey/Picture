
# Easy Knowledge Extractor

📚 A powerful document knowledge extraction tool for extracting structured knowledge from PDF and Markdown documents.

## ✨ Features

- 🔍 **Intelligent Document Parsing**: Supports multiple formats including PDF, Markdown, and more
- ✂️ **Smart Slicing**: Provides both simple slicing and LLM-powered intelligent slicing
- 📊 **Structured Extraction**: Automatically extracts structured knowledge in XML format
- 🏷️ **Topic Extraction**: Automatically extracts topic information
- ⚡ **Parallel Processing**: Supports multi-threaded parallel processing for improved efficiency
- 🎛️ **Flexible Configuration**: YAML-based configuration system, easy to customize
- 📝 **Detailed Logging**: Complete processing logs and statistical reports

## 📦 Installation

### Basic Installation

```bash  
# Clone the project  
git clone https://github.com/yourusername/Easy-Knowledge-Extractor.git  
cd easy-knowledge-extractor  

# Install dependencies  
pip install -r requirements.txt  

# PDF Processing Support
# If you need to process PDF files, install Mathpix:

pip install mpxpy
```

## Quick Start
1. Set up API keys
```bash
# OpenAI API (required)
export OPENAI_API_KEY="your-openai-api-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"  # Optional

# Mathpix API (required for PDF processing)
export MATHPIX_APP_ID="your-mathpix-app-id"
export MATHPIX_APP_KEY="your-mathpix-app-key"
```
