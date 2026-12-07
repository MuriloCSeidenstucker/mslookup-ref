from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.infra.db.entities.operational_memory_entity import (
    OperationalMemoryEventEntity,
    OperationalProductEntity,
    OperationalProductObservationEntity,
    OperationalSanitaryAssociationEntity,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OperationalMemoryRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_product_by_id(self, product_id: str) -> Optional[OperationalProductEntity]:
        return self.session.get(OperationalProductEntity, product_id)

    def get_active_product_by_identity_key(
        self, identity_key: str
    ) -> Optional[OperationalProductEntity]:
        stmt = select(OperationalProductEntity).where(
            OperationalProductEntity.identity_key == identity_key,
            OperationalProductEntity.is_active.is_(True),
        )
        return self.session.scalars(stmt).first()

    def list_active_products_by_canonical_tuple(
        self,
        *,
        normalized_description: str,
        normalized_brand: Optional[str],
        technical_fingerprint: str,
        normalization_version: Optional[str] = None,
    ) -> list[OperationalProductEntity]:
        stmt = select(OperationalProductEntity).where(
            OperationalProductEntity.normalized_description == normalized_description,
            OperationalProductEntity.technical_fingerprint == technical_fingerprint,
            OperationalProductEntity.is_active.is_(True),
        )
        if normalized_brand is None:
            stmt = stmt.where(OperationalProductEntity.normalized_brand.is_(None))
        else:
            stmt = stmt.where(
                OperationalProductEntity.normalized_brand == normalized_brand
            )
        if normalization_version is not None:
            stmt = stmt.where(
                OperationalProductEntity.normalization_version == normalization_version
            )
        stmt = stmt.order_by(OperationalProductEntity.created_at.asc())
        return list(self.session.scalars(stmt).all())

    def list_products(
        self,
        *,
        domain: Optional[str] = None,
        normalized_description: Optional[str] = None,
        normalized_brand: Optional[str] = None,
        include_inactive: bool = False,
    ) -> list[OperationalProductEntity]:
        stmt = select(OperationalProductEntity)
        if not include_inactive:
            stmt = stmt.where(OperationalProductEntity.is_active.is_(True))
        if domain:
            stmt = stmt.where(OperationalProductEntity.domain == domain)
        if normalized_description:
            stmt = stmt.where(
                OperationalProductEntity.normalized_description
                == normalized_description
            )
        if normalized_brand:
            stmt = stmt.where(
                OperationalProductEntity.normalized_brand == normalized_brand
            )
        stmt = stmt.order_by(OperationalProductEntity.created_at.asc())
        return list(self.session.scalars(stmt).all())

    def add_product(self, entity: OperationalProductEntity) -> OperationalProductEntity:
        self.session.add(entity)
        self.session.flush()
        return entity

    def get_observation_by_idempotency_key(
        self, idempotency_key: str
    ) -> Optional[OperationalProductObservationEntity]:
        stmt = select(OperationalProductObservationEntity).where(
            OperationalProductObservationEntity.idempotency_key == idempotency_key
        )
        return self.session.scalars(stmt).first()

    def get_observation_by_id(
        self, observation_id: str
    ) -> Optional[OperationalProductObservationEntity]:
        return self.session.get(OperationalProductObservationEntity, observation_id)

    def list_observations_for_product(
        self, product_id: str
    ) -> list[OperationalProductObservationEntity]:
        stmt = (
            select(OperationalProductObservationEntity)
            .where(OperationalProductObservationEntity.product_id == product_id)
            .order_by(OperationalProductObservationEntity.observed_at.asc())
        )
        return list(self.session.scalars(stmt).all())

    def add_observation(
        self, entity: OperationalProductObservationEntity
    ) -> OperationalProductObservationEntity:
        self.session.add(entity)
        self.session.flush()
        return entity

    def get_association_by_id(
        self, association_id: str
    ) -> Optional[OperationalSanitaryAssociationEntity]:
        return self.session.get(OperationalSanitaryAssociationEntity, association_id)

    def get_association_by_idempotency_key(
        self, idempotency_key: str
    ) -> Optional[OperationalSanitaryAssociationEntity]:
        stmt = select(OperationalSanitaryAssociationEntity).where(
            OperationalSanitaryAssociationEntity.idempotency_key == idempotency_key
        )
        return self.session.scalars(stmt).first()

    def find_matching_association(
        self,
        *,
        product_id: str,
        registration_number: str,
        sanitary_category: str,
        origin: str,
        conference_item_id: Optional[str],
    ) -> Optional[OperationalSanitaryAssociationEntity]:
        stmt = select(OperationalSanitaryAssociationEntity).where(
            OperationalSanitaryAssociationEntity.product_id == product_id,
            OperationalSanitaryAssociationEntity.registration_number
            == registration_number,
            OperationalSanitaryAssociationEntity.sanitary_category == sanitary_category,
            OperationalSanitaryAssociationEntity.origin == origin,
            (
                OperationalSanitaryAssociationEntity.conference_item_id.is_(None)
                if conference_item_id is None
                else OperationalSanitaryAssociationEntity.conference_item_id
                == conference_item_id
            ),
            OperationalSanitaryAssociationEntity.is_active.is_(True),
        )
        return self.session.scalars(stmt).first()

    def list_associations(
        self,
        *,
        product_id: Optional[str] = None,
        registration_number: Optional[str] = None,
        review_status: Optional[str] = None,
        origin: Optional[str] = None,
        include_inactive: bool = False,
    ) -> list[OperationalSanitaryAssociationEntity]:
        stmt = select(OperationalSanitaryAssociationEntity)
        if not include_inactive:
            stmt = stmt.where(OperationalSanitaryAssociationEntity.is_active.is_(True))
        if product_id:
            stmt = stmt.where(
                OperationalSanitaryAssociationEntity.product_id == product_id
            )
        if registration_number:
            stmt = stmt.where(
                OperationalSanitaryAssociationEntity.registration_number
                == registration_number
            )
        if review_status:
            stmt = stmt.where(
                OperationalSanitaryAssociationEntity.review_status == review_status
            )
        if origin:
            stmt = stmt.where(OperationalSanitaryAssociationEntity.origin == origin)
        stmt = stmt.order_by(OperationalSanitaryAssociationEntity.created_at.asc())
        return list(self.session.scalars(stmt).all())

    def add_association(
        self, entity: OperationalSanitaryAssociationEntity
    ) -> OperationalSanitaryAssociationEntity:
        self.session.add(entity)
        self.session.flush()
        return entity

    def add_event(
        self, event: OperationalMemoryEventEntity
    ) -> OperationalMemoryEventEntity:
        self.session.add(event)
        self.session.flush()
        return event

    def list_events(
        self,
        *,
        product_id: Optional[str] = None,
        entity_id: Optional[str] = None,
        entity_type: Optional[str] = None,
    ) -> list[OperationalMemoryEventEntity]:
        stmt = select(OperationalMemoryEventEntity)
        if product_id:
            stmt = stmt.where(OperationalMemoryEventEntity.product_id == product_id)
        if entity_id:
            stmt = stmt.where(OperationalMemoryEventEntity.entity_id == entity_id)
        if entity_type:
            stmt = stmt.where(OperationalMemoryEventEntity.entity_type == entity_type)
        stmt = stmt.order_by(OperationalMemoryEventEntity.created_at.asc())
        return list(self.session.scalars(stmt).all())

    def touch_product_updated_at(self, product: OperationalProductEntity) -> None:
        product.updated_at = _utc_now()
        self.session.flush()
