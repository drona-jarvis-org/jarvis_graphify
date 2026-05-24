from setuptools import setup, find_packages
from pathlib import Path

readme = Path(__file__).parent / "README.md"
long_description = readme.read_text() if readme.exists() else ""

setup(
    name="jarvis-graphify",
    version="1.0.0",
    author="Jarvis Team",
    description="Enriched code knowledge graph — working summaries per node + library vulnerability analysis",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/dronaprod/jarvis_graphify",
    packages=find_packages(exclude=["tests", "test"]),
    python_requires=">=3.9",
    install_requires=["requests>=2.31.0"],
    entry_points={
        "console_scripts": [
            "jarvis-graphify=jarvis_graphify.__main__:main",
        ],
    },
    package_data={"jarvis_graphify": ["skill.md"]},
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: Software Development :: Documentation",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Operating System :: MacOS",
        "Operating System :: POSIX :: Linux",
    ],
    include_package_data=True,
    zip_safe=False,
)
