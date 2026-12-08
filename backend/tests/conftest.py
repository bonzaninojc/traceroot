import pytest
from sqlalchemy import create_engine
from app.db import Session
from app.models import Base

@pytest.fixture(autouse=True)
def database(tmp_path):
    engine = create_engine('sqlite:///'+str(tmp_path/'test.db'), connect_args={'check_same_thread': False, 'timeout': 15})
    Session.configure(bind=engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()
