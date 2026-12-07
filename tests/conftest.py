# pylint: disable=W0611:unused-import

import os

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

# pylint: disable=wrong-import-position
from src.infra.db.entities.commercial_knowledge_entity import (
    BrandBusinessAssociationEntity,
    BusinessAliasEntity,
    BusinessIdentityEntity,
    BusinessNameEntity,
    BusinessRelationshipEntity,
    CommercialBrandEntity,
    CommercialCurationEventEntity,
    KnowledgeImportBatchEntity,
)
from src.infra.db.entities.conference_entity import (
    ConferenceEntity,
    ConferenceItemCandidateEntity,
    ConferenceItemEntity,
)
from src.infra.db.entities.drug_entity import DrugEntity
from src.infra.db.entities.medical_device_entity import (
    IngestionMetadataEntity,
    MedicalDeviceEntity,
    MedicalDeviceModelEntity,
)
from src.infra.db.entities.operational_memory_entity import (
    OperationalMemoryEventEntity,
    OperationalProductEntity,
    OperationalProductObservationEntity,
    OperationalSanitaryAssociationEntity,
)
from src.infra.db.settings.base import Base
from src.infra.db.settings.connection import get_engine
from src.infra.db.settings.create_tables import ensure_fts_index

# pylint: enable=wrong-import-position


@pytest.fixture(scope="session", autouse=True)
def db_setup():
    engine = get_engine()
    Base.metadata.create_all(engine)
    ensure_fts_index(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(scope="function")
def db():
    engine = get_engine()
    with Session(engine) as session:
        yield session
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(table.delete())
        session.execute(
            text(
                "INSERT INTO medical_devices_fts(medical_devices_fts) VALUES('rebuild')"
            )
        )
        session.commit()
