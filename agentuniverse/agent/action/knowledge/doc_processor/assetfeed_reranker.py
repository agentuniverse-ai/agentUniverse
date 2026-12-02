# !/usr/bin/env python3
# -*- coding:utf-8 -*-

# @FileName: assetfeed_reranker.py

import math
from typing import List, Optional

import requests

from agentuniverse.agent.action.knowledge.doc_processor.doc_processor import DocProcessor
from agentuniverse.agent.action.knowledge.store.document import Document
from agentuniverse.agent.action.knowledge.store.query import Query
from agentuniverse.base.config.component_configer.component_configer import ComponentConfiger
from agentuniverse.base.util.env_util import get_from_env

api_base = "https://api.assetfeed.com/api/v1/models/rerank"
# The API accepts at most 100 documents per request.
MAX_DOCUMENTS = 100


class AssetFeedReranker(DocProcessor):
    """Document reranker using the AssetFeed Rerank API.

    Documents are scored against the query by ``assetfeed/assetfeed-rerank-v1``.
    See https://assetfeed.com/models/reranker.

    Attributes:
        api_key: AssetFeed API key. Falls back to the ``ASSETFEED_API_KEY`` env var.
        model_name: Reranker model id.
        top_n: Maximum number of documents returned after reranking.
        request_timeout: Timeout in seconds for the rerank HTTP call.
    """
    api_key: Optional[str] = None
    model_name: str = "assetfeed/assetfeed-rerank-v1"
    top_n: int = 10
    request_timeout: int = 30

    def _process_docs(self, origin_docs: List[Document], query: Query = None) -> List[Document]:
        """Rerank documents based on their relevance to the query.

        Only the first 100 documents are scored (API limit); the rest are dropped.

        Args:
            origin_docs: List of documents to be reranked.
            query: Query object containing the search query string.

        Returns:
            List[Document]: Reranked documents sorted by relevance score.

        Raises:
            Exception: If the query is missing, the API key is not set, or the API call fails.
        """
        if not query or not query.query_str:
            raise Exception("AssetFeed reranker needs an origin string query.")
        if not self.api_key:
            raise Exception(
                "AssetFeed API key is not set. Please configure it in the component or the ASSETFEED_API_KEY environment variable.")
        if not origin_docs:
            return []

        origin_docs = origin_docs[:MAX_DOCUMENTS]
        payload = {
            "model": self.model_name,
            "query": query.query_str,
            "documents": [doc.text for doc in origin_docs],
            "top_n": max(1, min(self.top_n, len(origin_docs))),
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        try:
            response = requests.post(api_base, headers=headers, json=payload,
                                     timeout=self.request_timeout)
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            raise Exception(f"AssetFeed rerank API call error: {e}")
        try:
            body = response.json()
        except ValueError as e:
            raise Exception(f"AssetFeed rerank API returned a non-JSON response: {e}")

        if not isinstance(body, dict) or not isinstance(body.get("results", []), list):
            raise ValueError("AssetFeed rerank API results must be a list in a JSON object.")

        rerank_docs = []
        seen_indices = set()
        for result in body.get("results", []):
            if not isinstance(result, dict):
                continue
            index = result.get("index")
            score = result.get("relevance_score")
            if type(index) is not int or not 0 <= index < len(origin_docs) or index in seen_indices:
                continue
            if type(score) not in (int, float) or not math.isfinite(score):
                continue
            seen_indices.add(index)
            doc = origin_docs[index]
            if doc.metadata:
                doc.metadata["relevance_score"] = score
            else:
                doc.metadata = {"relevance_score": score}
            rerank_docs.append(doc)
        return rerank_docs

    def _initialize_by_component_configer(self, doc_processor_configer: ComponentConfiger) -> 'DocProcessor':
        """Initialize reranker parameters from component configuration."""
        super()._initialize_by_component_configer(doc_processor_configer)

        self.api_key = get_from_env("ASSETFEED_API_KEY")

        if hasattr(doc_processor_configer, "api_key"):
            self.api_key = doc_processor_configer.api_key
        if hasattr(doc_processor_configer, "model_name"):
            self.model_name = doc_processor_configer.model_name
        if hasattr(doc_processor_configer, "top_n"):
            self.top_n = doc_processor_configer.top_n
        if hasattr(doc_processor_configer, "request_timeout"):
            self.request_timeout = doc_processor_configer.request_timeout
        return self
