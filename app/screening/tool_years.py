"""First public release year of tools a resume might claim years of experience with.

Only tools listed here are checked. Broad skills (python, sql, communication) and umbrella
terms (llm, cloud, rest api) are left out on purpose: a wrong flag here can reject someone.
Keys match parser.SKILL_ALIASES where a canonical name exists.
"""
TOOL_RELEASE_YEAR = {
    "kubernetes": 2014,
    "docker": 2013,
    "react": 2013,
    "typescript": 2012,
    "node": 2009,
    "aws": 2006,
    "azure": 2010,
    "gcp": 2008,
    "terraform": 2014,
    "git": 2005,
    "figma": 2016,
    "c#": 2000,
    "rag": 2020,
    "langchain": 2022,
    "fastapi": 2018,
    "langgraph": 2024,
    "crewai": 2023,
    "pinecone": 2019,
    "llamaindex": 2022,
    "pytorch": 2016,
    "tensorflow": 2015,
    "github actions": 2018,
}
EXTRA_ALIASES = {
    "fastapi": ["fastapi"], "langgraph": ["langgraph"], "crewai": ["crewai"], "pinecone": ["pinecone"],
    "llamaindex": ["llamaindex", "llama index"], "pytorch": ["pytorch"], "tensorflow": ["tensorflow"],
    "github actions": ["github actions"],
}
