from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
from enum import Enum

class ContentType(Enum):  
    """Content type enumeration"""  
    MATH_PHYSICS = "math_physics"  
    ENGINEERING = "engineering"   
    THEORY = "theory"  
    PRACTICAL = "practical"  
    AUTO = "auto"  


class NodeExtractionStrategy:
    """Node extraction strategy configuration"""
    
    # Mathematics and physics strategy
    MATH_PHYSICS_STRATEGY = {
        "name": "5-round node extraction for mathematics and physics",
        "node_types": ["Concept", "Statement", "Method", "Model", "Phenomenon", "Principle"],
        "rounds": [
            {
                "round": 1,
                "name": "Core entity extraction",
                "focus": "Theorems, formulas, models, core concepts",
                "description": "Extract the most core and important mathematical and physical entities"
            },
            {
                "round": 2, 
                "name": "Method and technique extraction",
                "focus": "Solution methods, proof techniques, calculation methods, approximation methods",
                "description": "Extract method and technique type entities"
            },
            {
                "round": 3,
                "name": "Phenomenon and principle extraction", 
                "focus": "Physical phenomena, fundamental principles, symmetries, conservation laws",
                "description": "Extract phenomenon and principle type entities"
            },
            {
                "round": 4,
                "name": "Supplementary concept extraction",
                "focus": "Mathematical structures, physical quantities, auxiliary concepts, specialized terminology", 
                "description": "Supplement auxiliary concepts and terminology that may have been missed in the first three rounds"
            },
            {
                "round": 5,
                "name": "Attribute refinement and normalization",
                "focus": "Attribute completion, merging synonymous entities, disambiguation, quality optimization",
                "description": "Refine attributes and normalize extracted nodes"
            }
        ]
    }
    
    # Engineering and technology strategy
    ENGINEERING_STRATEGY = {
        "name": "5-round node extraction for engineering and technology",
        "node_types": ["Concept", "Component", "Method", "Pattern", "Issue", "Practice"],
        "rounds": [
            {
                "round": 1,
                "name": "Concepts and architecture",
                "focus": "Core concepts, system architecture, key components",
                "description": "Extract the most core technical concepts and architectural designs"
            },
            {
                "round": 2,
                "name": "Implementation and methods",
                "focus": "Implementation technologies, design patterns, algorithmic methods",
                "description": "Extract technical implementations and methodologies"
            },
            {
                "round": 3,
                "name": "Issues and optimization",
                "focus": "Common issues, performance optimization, best practices",
                "description": "Extract problem solutions and optimization strategies"
            },
            {
                "round": 4,
                "name": "Supplements and details",
                "focus": "Technical details, configuration parameters, considerations",
                "description": "Supplement important technical details"
            },
            {
                "round": 5,
                "name": "Normalization",
                "focus": "Attribute completion, relationship organization, quality improvement",
                "description": "Normalization and quality optimization"
            }
        ]
    }
    
    # Theoretical research strategy
    THEORY_STRATEGY = {
        "name": "5-round node extraction for theoretical research",
        "node_types": ["Concept", "Theory", "Viewpoint", "School", "Argument", "Framework"],
        "rounds": [
            {
                "round": 1,
                "name": "Core theories and concepts",
                "focus": "Fundamental theories, core concepts, theoretical frameworks",
                "description": "Extract core theoretical systems and concepts"
            },
            {
                "round": 2,
                "name": "Argumentation and analysis",
                "focus": "Argumentation logic, theoretical analysis, reasoning process",
                "description": "Extract argumentation methods and analytical frameworks"
            },
            {
                "round": 3,
                "name": "Schools and viewpoints",
                "focus": "School perspectives, theoretical controversies, critical analysis",
                "description": "Extract viewpoints of different schools and theoretical controversies"
            },
            {
                "round": 4,
                "name": "Applications and implications",
                "focus": "Theoretical applications, practical implications, development directions",
                "description": "Supplement theoretical applications and development directions"
            },
            {
                "round": 5,
                "name": "Normalization",
                "focus": "Theoretical relationships, viewpoint integration, quality improvement",
                "description": "Normalize theoretical systems"
            }
        ]
    }
    
    # Practical operations strategy
    PRACTICAL_STRATEGY = {
        "name": "5-round node extraction for practical operations",
        "node_types": ["Concept", "Tool", "Operation", "Case", "Skill", "Trick"],
        "rounds": [
            {
                "round": 1,
                "name": "Tools and concepts",
                "focus": "Basic tools, core concepts, environment configuration",
                "description": "Extract basic tools and concepts"
            },
            {
                "round": 2,
                "name": "Operations and skills",
                "focus": "Operation steps, practical skills, usage methods",
                "description": "Extract specific operations and skills"
            },
            {
                "round": 3,
                "name": "Cases and tricks",
                "focus": "Typical cases, practical tricks, common problems",
                "description": "Extract cases and practical tricks"
            },
            {
                "round": 4,
                "name": "Optimization and experience",
                "focus": "Performance optimization, best practices, experience summary",
                "description": "Supplement optimization methods and experience"
            },
            {
                "round": 5,
                "name": "Normalization",
                "focus": "Process integration, resource recommendations, quality improvement",
                "description": "Normalize practical workflows"
            }
        ]
    }
    
    @classmethod
    def get_strategy(cls, content_type: ContentType) -> Dict:
        """Get strategy for specified content type"""
        strategies = {
            ContentType.MATH_PHYSICS: cls.MATH_PHYSICS_STRATEGY,
            ContentType.ENGINEERING: cls.ENGINEERING_STRATEGY,
            ContentType.THEORY: cls.THEORY_STRATEGY,
            ContentType.PRACTICAL: cls.PRACTICAL_STRATEGY,
        }
        return strategies.get(content_type, cls.MATH_PHYSICS_STRATEGY)
    
    @classmethod
    def list_strategies(cls) -> List[Tuple[ContentType, str]]:
        """List all available strategies"""
        return [
            (ContentType.MATH_PHYSICS, cls.MATH_PHYSICS_STRATEGY['name']),
            (ContentType.ENGINEERING, cls.ENGINEERING_STRATEGY['name']),
            (ContentType.THEORY, cls.THEORY_STRATEGY['name']),
            (ContentType.PRACTICAL, cls.PRACTICAL_STRATEGY['name']),
        ]

@dataclass
class DocumentChunk:
    """Document chunk data structure"""
    id: str
    content: str
    start_pos: int
    end_pos: int
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary"""
        return {
            "id": self.id,
            "content": self.content,
            "start_pos": self.start_pos,
            "end_pos": self.end_pos,
            "metadata": self.metadata
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DocumentChunk':
        """Deserialize from dictionary"""
        return cls(**data)


@dataclass
class HierarchicalSection:
    """Hierarchical section structure"""
    html_section: Dict[str, Any]
    md_section: Optional[Dict[str, Any]] = None
    children: List['HierarchicalSection'] = field(default_factory=list)
    parent: Optional['HierarchicalSection'] = None
    match_confidence: float = 0.0
    search_range: Dict[str, int] = field(default_factory=dict)
    markdown_content: str = ""
    section_boundaries: Dict[str, int] = field(default_factory=dict)


@dataclass
class KnowledgePoint:
    """Knowledge point data structure"""
    id: str
    title: str
    content: str
    category: str
    importance: float
    chunk_id: str
    formulas: List[str] = field(default_factory=list)
    difficulty_level: str = "Medium"
    meta_info: str = ""


@dataclass
class TokenUsage:
    """Token usage statistics"""
    total_tokens: int = 0
    completion_tokens: int = 0
    prompt_tokens: int = 0
    
    def add(self, usage_dict: dict):
        """Accumulate token usage"""
        self.total_tokens += usage_dict.get('total_tokens', 0)
        self.completion_tokens += usage_dict.get('completion_tokens', 0)
        self.prompt_tokens += usage_dict.get('prompt_tokens', 0)
    
    def to_dict(self) -> Dict[str, int]:
        """Convert to dictionary"""
        return {
            "total_tokens": self.total_tokens,
            "completion_tokens": self.completion_tokens,
            "prompt_tokens": self.prompt_tokens
        }


@dataclass
class ExtractionResult:
    """Extraction result data structure"""
    chunk_id: str
    chunk_title: str
    xml_content: str = ""
    topics: List[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary"""
        return {
            "chunk_id": self.chunk_id,
            "chunk_title": self.chunk_title,
            "xml_content": self.xml_content,
            "topics": self.topics,
            "timestamp": self.timestamp,
            "metadata": self.metadata
        }