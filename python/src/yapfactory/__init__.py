"""Yap Factory for Python: the UGC marketplace as an API client, plus LangChain and CrewAI tools.

- ``YapFactory`` / ``AsyncYapFactory``: call any API operation, ``yf.call("search_creators", niches=["skincare"])``.
- ``yapfactory.langchain``: LangChain tools (``pip install "yapfactory[langchain]"``).
- ``yapfactory.crewai``: CrewAI tools (``pip install "yapfactory[crewai]"``).

Docs: https://yapfactory.com/developers/python
"""

from ._version import __version__
from .client import DEFAULT_BASE_URL, AsyncYapFactory, YapFactory
from .errors import MissingApiKeyError, YapFactoryError
from .operations import API_VERSION, OPERATIONS, Operation, find_operation, select_operations

__all__ = [
    "API_VERSION",
    "DEFAULT_BASE_URL",
    "OPERATIONS",
    "AsyncYapFactory",
    "MissingApiKeyError",
    "Operation",
    "YapFactory",
    "YapFactoryError",
    "__version__",
    "find_operation",
    "select_operations",
]
