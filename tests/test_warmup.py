import gc

import pytest

from stations.index import is_index_loaded
from stations.warmup import warm_up


@pytest.mark.django_db
def test_warm_up_builds_indexes(gazetteer):
    warm_up()
    gc.unfreeze()
    assert is_index_loaded()
