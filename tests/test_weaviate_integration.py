import pytest

pytest.importorskip("weaviate")

from weaviate.collections.data.sync import _DataCollection
from weaviate.collections.query import _QueryCollection

from strelton.ai.vector_stores import install_vector_store_instrumentation


def test_weaviate_collection_managers_are_patchable():
    install_vector_store_instrumentation()
    assert getattr(_QueryCollection.near_vector, "__strelton_vector__", False)
    assert getattr(_DataCollection.insert, "__strelton_vector__", False)
