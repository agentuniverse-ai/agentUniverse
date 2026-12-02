# !/usr/bin/env python3
# -*- coding:utf-8 -*-

# @FileName: test_assetfeed_reranker.py

import unittest
from unittest.mock import patch, MagicMock

from agentuniverse.agent.action.knowledge.doc_processor.assetfeed_reranker import AssetFeedReranker
from agentuniverse.agent.action.knowledge.store.document import Document
from agentuniverse.agent.action.knowledge.store.query import Query


class TestAssetFeedReranker(unittest.TestCase):

    def setUp(self):
        self.reranker = AssetFeedReranker()
        self.reranker.api_key = 'test_api_key'
        self.query = Query(query_str='test query')

    @patch('requests.post')
    def test_process_docs(self, mock_post):
        docs = [Document(text=f'Document {i}', metadata={'id': i}) for i in range(3)]
        mock_post.return_value = MagicMock(json=lambda: {'results': [
            {'index': 2, 'relevance_score': 0.9},
            {'index': 0, 'relevance_score': 0.4},
            {'index': 7, 'relevance_score': 0.3},  # out of range, skipped
        ]})

        result = self.reranker._process_docs(docs, self.query)

        mock_post.assert_called_once_with(
            'https://api.assetfeed.com/api/v1/models/rerank',
            headers={'Content-Type': 'application/json',
                     'Authorization': 'Bearer test_api_key'},
            json={'model': 'assetfeed/assetfeed-rerank-v1', 'query': 'test query',
                  'documents': ['Document 0', 'Document 1', 'Document 2'], 'top_n': 3},
            timeout=30)
        self.assertEqual([d.metadata['id'] for d in result], [2, 0])
        self.assertEqual(result[0].metadata['relevance_score'], 0.9)

    @patch('requests.post')
    def test_documents_limited_to_100(self, mock_post):
        docs = [Document(text=str(i)) for i in range(150)]
        mock_post.return_value = MagicMock(json=lambda: {'results': []})
        self.reranker.top_n = 500

        self.reranker._process_docs(docs, self.query)

        sent = mock_post.call_args.kwargs['json']
        self.assertEqual(len(sent['documents']), 100)
        self.assertEqual(sent['top_n'], 100)

    def test_missing_api_key(self):
        self.reranker.api_key = None
        with self.assertRaises(Exception):
            self.reranker._process_docs([Document(text='a')], self.query)

    def test_no_docs(self):
        self.assertEqual(self.reranker._process_docs([], self.query), [])


if __name__ == '__main__':
    unittest.main()
