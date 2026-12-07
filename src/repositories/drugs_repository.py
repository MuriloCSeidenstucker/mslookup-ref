from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.models.drugs import Drug
from src.infra.db.entities.drug_entity import DrugEntity


class DrugsRepository:
    def __init__(self, session: Session):
        self.session = session

    def insert_drugs(self, drugs: Iterable[Drug]) -> None:
        try:
            entities = [
                DrugEntity(
                    registration_number=drug.registration_number,
                    product_name=drug.product_name,
                    product_name_normalized=drug.product_name_normalized,
                    active_ingredient=drug.active_ingredient,
                    active_ingredient_normalized=drug.active_ingredient_normalized,
                    regulatory_category=drug.regulatory_category,
                    regulatory_category_normalized=drug.regulatory_category_normalized,
                    registration_holder=drug.registration_holder,
                    registration_holder_normalized=drug.registration_holder_normalized,
                    registration_status=drug.registration_status,
                    registration_expiration_date=drug.registration_expiration_date,
                    is_registration_valid=drug.is_registration_valid,
                )
                for drug in drugs
            ]

            self.session.add_all(entities)
            self.session.commit()

        except Exception:
            self.session.rollback()
            raise

    def find_drugs(
        self,
        *,
        product_name_normalized: str,
        active_ingredient_normalized: str | None = None,
        registration_holder_normalized: str | None = None,
        regulatory_category_normalized: str | None = None,
        only_valid: bool = True,
        limit: int = 20,
    ) -> list[Drug]:
        stmt = select(DrugEntity).where(
            DrugEntity.product_name_normalized.like(f"%{product_name_normalized}%")
        )

        if active_ingredient_normalized:
            stmt = stmt.where(
                DrugEntity.active_ingredient_normalized.like(
                    f"%{active_ingredient_normalized}%"
                )
            )

        if registration_holder_normalized:
            stmt = stmt.where(
                DrugEntity.registration_holder_normalized.like(
                    f"%{registration_holder_normalized}%"
                )
            )

        if regulatory_category_normalized:
            stmt = stmt.where(
                DrugEntity.regulatory_category_normalized.like(
                    f"%{regulatory_category_normalized}%"
                )
            )

        if only_valid:
            stmt = stmt.where(DrugEntity.is_registration_valid.is_(True))

        stmt = stmt.limit(limit)

        results = self.session.execute(stmt).scalars().all()

        return [self._entity_to_model(entity) for entity in results]

    def find_drugs_for_grouping(
        self,
        *,
        product_name_normalized: str,
        active_ingredient_normalized: str | None = None,
        registration_holder_normalized: str | None = None,
        regulatory_category_normalized: str | None = None,
        only_valid: bool = True,
        max_rows: int = 500,
    ) -> list[Drug]:
        stmt = select(DrugEntity).where(
            DrugEntity.product_name_normalized.like(f"%{product_name_normalized}%")
        )

        if active_ingredient_normalized:
            stmt = stmt.where(
                DrugEntity.active_ingredient_normalized.like(
                    f"%{active_ingredient_normalized}%"
                )
            )

        if registration_holder_normalized:
            stmt = stmt.where(
                DrugEntity.registration_holder_normalized.like(
                    f"%{registration_holder_normalized}%"
                )
            )

        if regulatory_category_normalized:
            stmt = stmt.where(
                DrugEntity.regulatory_category_normalized.like(
                    f"%{regulatory_category_normalized}%"
                )
            )

        if only_valid:
            stmt = stmt.where(DrugEntity.is_registration_valid.is_(True))

        stmt = stmt.order_by(
            DrugEntity.product_name_normalized.asc(),
            DrugEntity.registration_number.asc(),
            DrugEntity.id.asc(),
        ).limit(max_rows)

        results = self.session.execute(stmt).scalars().all()
        return [self._entity_to_model(entity) for entity in results]

    def list_by_registration_number(self, registration_number: str) -> list[Drug]:
        digits = "".join(ch for ch in (registration_number or "") if ch.isdigit())
        if not digits:
            return []
        entities = (
            self.session.execute(
                select(DrugEntity)
                .where(DrugEntity.registration_number == digits)
                .order_by(DrugEntity.is_registration_valid.desc(), DrugEntity.id.asc())
            )
            .scalars()
            .all()
        )
        return [self._entity_to_model(entity) for entity in entities]

    def get_by_registration_number(self, registration_number: str) -> Optional[Drug]:
        matches = self.list_by_registration_number(registration_number)
        return matches[0] if matches else None

    @staticmethod
    def _entity_to_model(entity: DrugEntity) -> Drug:
        return Drug(
            registration_number=entity.registration_number,
            product_name=entity.product_name,
            product_name_normalized=entity.product_name_normalized,
            active_ingredient=entity.active_ingredient,
            active_ingredient_normalized=entity.active_ingredient_normalized,
            regulatory_category=entity.regulatory_category,
            regulatory_category_normalized=entity.regulatory_category_normalized,
            registration_holder=entity.registration_holder,
            registration_holder_normalized=entity.registration_holder_normalized,
            registration_status=entity.registration_status,
            registration_expiration_date=entity.registration_expiration_date,
            is_registration_valid=entity.is_registration_valid,
        )
