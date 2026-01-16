# Article Writer Pipeline 列表

本文档整理了 `article_writer` 模块中所有 pipeline 的详细信息，包括输入、输出和配置文件。

## 目录结构

```
article_writer/pipelines/
├── topic/                    # 主题文章相关 pipeline
│   ├── topic_article_pipeline.py
│   ├── topic_index_pipeline.py
│   ├── topic_retrieve_pipeline.py
│   └── topic_article_extract_keywords.py
├── keyword/                  # 关键词文章相关 pipeline
│   ├── keyword_article_pipeline.py
│   ├── keyword_retrieve_pipeline.py
│   ├── keyword_info_pipeline.py
│   └── keyword_eval_translation_pipeline.py
├── custom/                   # 自定义 pipeline
│   └── tokens_retrieve_pipeline.py
├── adhoc/                    # 临时/修复 pipeline
│   ├── fix_article_pipeline.py
│   ├── fix_article_xml_convert.py
│   └── test_pipeline.py
├── article_insert_link_pipeline.py
├── article_proofread_pipeline.py
├── article_translation_pipeline.py
├── pick_top5_related_articles.py
└── analyze.py
```

---

## 1. Topic 相关 Pipelines

### 1.1 topic_retrieve_pipeline.py
**功能**: 为主题文章检索和选择相关的问题

**输入**:
- `field_name`: 领域名称
- `topic_name`: 主题名称
- `education_level`: 教育级别 (undergraduate/graduate/high_school)
- `file_path`: 输出文件路径

**输出**:
- `selected_problems.json`: 包含以下部分的问题字典
  - `what_why`: 核心概念问题
  - `application`: 应用问题
  - `practice_problems`: 实践问题
  - `summary`: 一句话总结

**配置文件**: `configs/retrieve.json`
- `article_folder`: 文章输出文件夹
- `fields`: 字段列表（包含 field_name, education_level）
- `n_workers`: 并行工作线程数
- `report_model`: 报告模型
- `type`: 文章类型

**使用的 Agent**: `RetrieverAgent`

---

### 1.2 topic_article_pipeline.py
**功能**: 生成完整的主题文章（包含核心概念、应用和实践问题）

**输入**:
- `field_name`: 领域名称
- `topic_name`: 主题名称
- `education_level`: 教育级别
- `file_path`: 输出文件路径

**输出**:
- `{topic_name}_raw.xml`: 原始 XML 文章
- `{topic_name}_raw.json`: 原始 JSON 文章
- `{topic_name}.xml`: 校对后的 XML 文章
- `{topic_name}.json`: 校对后的 JSON 文章
- `{topic_name}.md`: Markdown 格式文章
- `topics.csv`: 主题列表 CSV 文件

**配置文件**: `configs/articles.json`
- `source_folder`: 源文件夹（包含 selected_problems.json）
- `article_folder`: 文章输出文件夹
- `language`: 语言
- `style`: 文章风格 (feynman/hardcore_science)
- `report_model`: 报告模型
- `type`: 文章类型
- `n_workers`: 并行工作线程数
- `jobs`: 任务列表（包含 source_folder, article_folder）

**使用的 Agent**: `WriterAgent`

**依赖**: 需要先运行 `topic_retrieve_pipeline.py` 生成 `selected_problems.json`

---

### 1.3 topic_index_pipeline.py
**功能**: 生成字段的索引结构（Field → Category → Chapter → Topic）

**输入**:
- `field_name`: 领域名称
- `file_path`: 输出文件路径

**输出**:
- `index.xml`: 索引 XML 文件
- `index.html`: 索引 HTML 文件
- `index.json`: 索引 JSON 文件

**配置文件**: `configs/index.json`
- `index_folder` 或 `index_folders`: 索引文件夹路径
- `language`: 语言
- `fields`: 字段列表（可选，为空则自动扫描文件夹）
- `n_workers`: 并行工作线程数
- `type`: 文章类型
- `audience_group`: 受众群体

**使用的 Agent**: `WriterAgent`

**依赖**: 需要数据库中的 topics 信息

---

### 1.4 topic_article_extract_keywords.py
**功能**: 从主题文章中提取关键词

**输入**:
- 从 `source_folder` 中扫描所有主题文章的 JSON 文件

**输出**:
- `new_keywords_file`: 新关键词 JSON 文件

**配置文件**: `configs/topic_article_extract_keywords.json`
- `source_folder`: 源文件夹（包含主题文章）
- `new_keywords_file`: 新关键词输出文件
- `existing_keywords_files`: 已有关键词文件列表

**使用的 Agent**: 无（直接处理文件）

---

## 2. Keyword 相关 Pipelines

### 2.1 keyword_retrieve_pipeline.py
**功能**: 为关键词文章检索和选择相关的问题

**输入**:
- `keyword`: 关键词对象（包含 keyword 字段）
- `file_path`: 输出文件路径

**输出**:
- `selected_problems.json`: 包含以下部分的问题字典
  - `what_why`: 核心概念问题
  - `application`: 应用问题
  - `summary`: 一句话总结

**配置文件**: `configs/keyword_retrieve.json`
- `article_folder`: 文章输出文件夹
- `keywords_files`: 关键词文件列表
- `n_workers`: 并行工作线程数

**使用的 Agent**: `RetrieverAgent`

---

### 2.2 tokens_retrieve_pipeline.py
**功能**: 为关键词文章检索问题（使用 tokens 子关键词生成查询变体）

**输入**:
- `keyword`: 关键词对象（包含 keyword 和 tokens 字段）
- `file_path`: 输出文件路径

**输出**:
- `selected_problems.json`: 包含以下部分的问题字典
  - `what_why`: 核心概念问题
  - `application`: 应用问题
  - `summary`: 一句话总结

**配置文件**: `configs/keyword_retrieve.json`
- `article_folder`: 文章输出文件夹
- `keywords_files`: 关键词文件列表
- `n_workers`: 并行工作线程数

**使用的 Agent**: `RetrieverAgent`

**特点**: 与 `keyword_retrieve_pipeline.py` 类似，但使用 tokens 子关键词生成查询变体

---

### 2.3 keyword_article_pipeline.py
**功能**: 生成关键词文章（包含核心概念和应用，不包含实践问题）

**输入**:
- `keyword`: 关键词
- `file_path`: 输出文件路径

**输出**:
- `{keyword}_raw.xml`: 原始 XML 文章
- `{keyword}_raw.json`: 原始 JSON 文章
- `{keyword}.xml`: 校对后的 XML 文章
- `{keyword}.json`: 校对后的 JSON 文章
- `{keyword}.md`: Markdown 格式文章
- `keywords.csv`: 关键词列表 CSV 文件

**配置文件**: `configs/keyword_articles.json`
- `source_folder`: 源文件夹（包含 selected_problems.json）
- `article_folder`: 文章输出文件夹
- `keywords_file`: 关键词文件
- `language`: 语言
- `style`: 文章风格
- `report_model`: 报告模型
- `type`: 文章类型
- `n_workers`: 并行工作线程数

**使用的 Agent**: `WriterAgent`

**依赖**: 需要先运行 `keyword_retrieve_pipeline.py` 生成 `selected_problems.json`

---

### 2.4 keyword_info_pipeline.py
**功能**: 提取关键词信息（定义、相关文章等）

**输入**:
- `batch_id`: 批次 ID
- `keywords`: 关键词列表（包含 keyword_title, seo_description, related_articles）

**输出**:
- `{batch_id}.xml`: 关键词信息 XML 文件
- `{batch_id}_keyword_info.json`: 关键词信息 JSON 文件
- `{batch_id}.json`: 合并后的关键词信息 JSON 文件
- `keywords_batch.csv`: 批次 CSV 文件
- `output_file`: 合并所有批次后的最终输出文件

**配置文件**: `configs/keyword_info.json`
- `article_folder`: 文章输出文件夹
- `keywords_file`: 关键词文件
- `output_file`: 最终输出文件
- `batch_size`: 批次大小
- `language`: 语言
- `n_workers`: 并行工作线程数

**使用的 Agent**: `WriterAgent`

---

### 2.5 keyword_eval_translation_pipeline.py
**功能**: 评估和翻译关键词

**输入**:
- `batch_id`: 批次 ID
- `keywords`: 关键词列表（包含 article_id, keyword_id, entry_id, keyword）

**输出**:
- `{batch_id}.xml`: 翻译后的 XML 文件
- `{batch_id}.json`: 翻译后的 JSON 文件（包含 suitability_score, translations）
- `keywords_batch.csv`: 批次 CSV 文件
- `output_file`: 合并所有批次后的最终输出文件

**配置文件**: `configs/keyword_evaluate_translate.json`
- `article_folder`: 文章输出文件夹
- `keywords_file`: 关键词文件
- `output_file`: 最终输出文件
- `exisiting_all_keywords_file`: 已有关键词文件（用于合并）
- `merged_output_file`: 合并后的输出文件
- `batch_size`: 批次大小
- `language`: 语言
- `n_workers`: 并行工作线程数

**使用的 Agent**: `WriterAgent`

---

## 3. 文章处理 Pipelines

### 3.1 article_proofread_pipeline.py
**功能**: 校对文章（使用 LLM 优化文章质量）,已经整合到article_pipeline中，不再需要单独使用

**输入**:
- `file_name`: 文件名
- `source_folder`: 源文件夹（包含原始 JSON 文章）
- `target_folder`: 目标文件夹

**输出**:
- `{file_name}.xml`: 校对后的 XML 文件
- `{file_name}.json`: 校对后的 JSON 文件（包含 quality_score）
- `{file_name}.md`: Markdown 文件
- `valid_articles.csv`: 有效文章列表
- `invalid.csv`: 无效文章列表

**配置文件**: `configs/keyword_proofread.json` 或 `configs/topic_article_proofread.json`
- `files`: 文件列表（包含 source_folder, target_folder）
- `article_type`: 文章类型 (keyword/topic)
- `n_workers`: 并行工作线程数

**使用的 Agent**: `WriterAgent`

---

### 3.2 article_translation_pipeline.py
**功能**: 翻译文章到目标语言(现仅对keyword artice使用)

**输入**:
- `file_name`: 文件名
- `source_folder`: 源文件夹（包含 XML 文章）
- `target_folder`: 目标文件夹

**输出**:
- `{file_name}.xml`: 翻译后的 XML 文件
- `{file_name}.json`: 翻译后的 JSON 文件
- `{file_name}.md`: Markdown 文件
- `articles.csv`: 文章列表 CSV 文件

**配置文件**: `configs/keyword_article_translate.json`
- `files`: 文件列表（包含 keywords_file, source_folder, article_folder）
- `language`: 目标语言
- `report_model`: 报告模型
- `type`: 文章类型
- `n_workers`: 并行工作线程数

**使用的 Agent**: `WriterAgent`

---

### 3.3 article_insert_link_pipeline.py
**功能**: 在文章中插入交叉引用链接

**输入**:
- `file_name`: 文件名
- `relative_path`: 相对路径
- `source_folder`: 源文件夹（包含 JSON 文章）
- `target_folder`: 目标文件夹

**输出**:
- `{relative_path}`: 更新后的 JSON 文件（包含插入的链接）
- `articles.csv`: 文章列表 CSV 文件

**配置文件**: `configs/article_insert_link.json`
- `keywords_file`: 关键词文件（用于匹配链接）
- `files`: 文件列表（包含 source_folder, target_folder）
- `topic_files`: 主题文件列表
- `keyword_files`: 关键词文件列表
- `topic_output_file`: 主题关键词频率输出文件
- `keyword_output_file`: 关键词频率输出文件
- `language`: 语言
- `n_workers`: 并行工作线程数

**使用的 Agent**: `InsertLink`

**辅助功能**:
- `collect_statistics_pipeline`: 收集关键词统计信息
- `merge_statistics`: 合并统计信息

---

### 3.4 pick_top5_related_articles.py
**功能**: 选择每个条目的前 5 个相关文章

**输入**:
- `batch_id`: 批次 ID
- `entry_info_list`: 条目信息列表（包含 id, name, description, related_entry_ids）

**输出**:
- `{batch_id}/entry_nodes.xml`: 条目信息 XML 文件
- `{batch_id}/entry_nodes.json`: 条目信息 JSON 文件（包含 top_5_related_keyword_articles）
- `{batch_id}/entry_nodes_fallback.json`: 回退版本（如果 LLM 失败）

**配置文件**: `configs/pick_related_articles.json`
- `input_folder`: 输入文件夹
- `output_folder`: 输出文件夹
- `batch_size`: 批次大小
- `language`: 语言
- `n_workers`: 并行工作线程数

**使用的 Agent**: `WriterAgent`

**依赖**: 需要数据库中的 articles 和 revisions 表

---

## Pipeline 执行流程

### 主题文章生成流程
1. `topic_retrieve_pipeline.py` → 检索和选择问题
2. `topic_article_pipeline.py` → 生成文章 (每个语言+风格各执行一次)
3. `topic_article_extract_keywords.py`→ 提取关键词

### 关键词文章生成流程
4. `keyword_retrieve_pipeline.py` → 检索和选择问题
5. `keyword_article_pipeline.py` → 生成文章（英文+科普）
6. `article_translation_pipeline.py` → 翻译文章 (中文+科普)

### 关键词提取/分析/插入
(v1需要在这一步上传到数据库，拿到keyword_id / entry_id)
7. `keyword_eval_translation_pipeline.py` → 评估和翻译关键词
8. `article_insert_link_pipeline.py` → 统计关键词词频，筛选，插入链接

### 课程index生成
9. `topic_index_pipeline.py` → 生成索引

### 相关知识点优化
10. `keyword_info_pipeline.py` → 为keyword article选取最相关的top 5知识点，优化一句话描述
11. `pick_top5_article_pipeline.py` → 为topic article选取最相关的5个相关知识点

---

## 通用配置参数

大多数 pipeline 都支持以下通用配置参数：

- `n_workers`: 并行工作线程数
- `language`: 语言（English/Chinese）
- `report_model`: 使用的 LLM 模型（如 gemini-2.5-pro）
- `type`: 文章类型标识
- `audience_group`: 受众群体
- `extra_information`: 额外信息

---

## 注意事项

1. **依赖关系**: 某些 pipeline 需要先运行其他 pipeline 生成输入文件
2. **文件格式**: 输入输出文件通常使用 JSON、XML 和 Markdown 格式
3. **并行处理**: 大多数 pipeline 支持多线程并行处理
4. **错误处理**: Pipeline 会记录错误日志，失败的文章会被标记为无效
5. **CSV 索引**: 大多数 pipeline 会生成 CSV 文件来索引生成的文章

