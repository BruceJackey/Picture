from setuptools import setup, find_packages

setup(
    name="easy-knowledge-extractor",
    version="0.1.0",
    packages=find_packages(),
    python_requires=">=3.8",
    install_requires=[
        "openai>=1.0.0",
        "pyyaml>=6.0",
        "python-dotenv>=1.0.0"
    ],
    extras_require={
        "pdf": ["mpxpy>=0.0.12"],
    },
)