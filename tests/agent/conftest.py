from datetime import date

import pytest

from dispute_agent.connector import CrmConnector
from dispute_agent.graph import Deps, InboundMessage
from dispute_agent.model import StubModel
from dispute_agent.source import SyntheticSource
from tests.api.conftest import AGENT, TODAY, make_client  # noqa: F401


def msg(customer="CUST-1001", text="I was billed on an estimate and my meter read is lower", mid="MSG-1"):
    return InboundMessage(message_id=mid, customer_ref=customer, channel="email", text=text)


@pytest.fixture
def api():
    return make_client()


@pytest.fixture
def deps(api):
    return Deps(connector=CrmConnector(api, "t-agent"), source=SyntheticSource(), model=StubModel(), today=lambda: TODAY)
