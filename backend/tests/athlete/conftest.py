# The athlete model is computed from what ingestion stored, so its tests bring
# activities and streams in the same way: through a stand-in for Intervals.icu.
from tests.ingestion.conftest import client, make_client, server

__all__ = ["client", "make_client", "server"]
