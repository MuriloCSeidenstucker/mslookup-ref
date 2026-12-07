from src.core.errors.domain_errors import DrugNotFoundError
from src.core.models.drugs import Drug
from src.repositories.drugs_repository import DrugsRepository
from src.utils.normalizer import normalize_text


class DrugFinderService:
    def __init__(self, repository: DrugsRepository):
        self.__repository = repository

    def find(
        self,
        product_name: str,
        active_ingredient: str | None = None,
        registration_holder: str | None = None,
        regulatory_category: str | None = None,
    ) -> dict:
        product_name_normalized = normalize_text(product_name)
        active_ingredient_normalized = normalize_text(active_ingredient)
        registration_holder_normalized = normalize_text(registration_holder)
        regulatory_category_normalized = normalize_text(regulatory_category)

        drugs = self.__repository.find_drugs(
            product_name_normalized=product_name_normalized,
            active_ingredient_normalized=active_ingredient_normalized,
            registration_holder_normalized=registration_holder_normalized,
            regulatory_category_normalized=regulatory_category_normalized,
            only_valid=True,
        )

        if not drugs:
            raise DrugNotFoundError("Nenhum registro ANVISA encontrado.")

        return self.__format_response(drugs)

    def find_grouped(
        self,
        product_name: str,
        active_ingredient: str | None = None,
        registration_holder: str | None = None,
        regulatory_category: str | None = None,
        limit: int = 20,
    ) -> dict:
        drugs = self.__repository.find_drugs_for_grouping(
            product_name_normalized=normalize_text(product_name),
            active_ingredient_normalized=normalize_text(active_ingredient),
            registration_holder_normalized=normalize_text(registration_holder),
            regulatory_category_normalized=normalize_text(regulatory_category),
            only_valid=True,
            max_rows=500,
        )

        if not drugs:
            raise DrugNotFoundError("Nenhum registro ANVISA encontrado.")

        grouped: dict[str, list[Drug]] = {}
        for drug in drugs:
            grouped.setdefault(drug.registration_number, []).append(drug)

        items = []
        all_regs = list(grouped.keys())
        for reg in all_regs[:limit]:
            rows = grouped[reg]
            product_names = list(
                dict.fromkeys(r.product_name.strip() for r in rows if r.product_name)
            )
            active_ingredients = list(
                dict.fromkeys(
                    (r.active_ingredient or "").strip()
                    for r in rows
                    if (r.active_ingredient or "").strip()
                )
            )
            holders = list(
                dict.fromkeys(
                    r.registration_holder.strip() for r in rows if r.registration_holder
                )
            )
            categories = list(
                dict.fromkeys(
                    r.regulatory_category.strip() for r in rows if r.regulatory_category
                )
            )
            statuses = list(
                dict.fromkeys(
                    (r.registration_status or "").strip()
                    for r in rows
                    if (r.registration_status or "").strip()
                )
            )
            exp_dates = list(
                dict.fromkeys(
                    r.registration_expiration_date.isoformat()
                    for r in rows
                    if r.registration_expiration_date
                )
            )
            has_status_div = len({s.lower() for s in statuses}) > 1
            divergences: list[str] = []
            if has_status_div:
                divergences.append(
                    f"Situação divergente entre linhas da base oficial: {' / '.join(statuses)}."
                )
            if len(product_names) > 1:
                divergences.append(
                    f"Nomes comerciais divergentes na base: {' | '.join(product_names)}."
                )
            if len(active_ingredients) > 1:
                divergences.append(
                    f"Princípios ativos divergentes na base: {' | '.join(active_ingredients)}."
                )
            if len(holders) > 1:
                divergences.append(
                    f"Detentores divergentes na base: {' | '.join(holders)}."
                )

            if has_status_div:
                status_label = f"Divergente na base ({' / '.join(statuses)})"
            elif statuses:
                status_label = statuses[0]
            else:
                status_label = "Não informada"

            preferred = next(
                (
                    r
                    for r in rows
                    if (r.registration_status or "").strip().lower() == "ativo"
                ),
                rows[0],
            )
            items.append(
                {
                    "registration_number": reg,
                    "product_name": preferred.product_name,
                    "product_names": product_names,
                    "active_ingredient": (
                        (preferred.active_ingredient or "").strip() or None
                    ),
                    "active_ingredients": active_ingredients,
                    "registration_holder": preferred.registration_holder,
                    "registration_holders": holders,
                    "regulatory_category": preferred.regulatory_category,
                    "regulatory_categories": categories,
                    "registration_statuses": statuses,
                    "registration_status_label": status_label,
                    "has_status_divergence": has_status_div,
                    "has_data_divergence": bool(divergences),
                    "data_divergences": divergences,
                    "expiration_date": (
                        preferred.registration_expiration_date.isoformat()
                        if preferred.registration_expiration_date
                        else None
                    ),
                    "expiration_dates": exp_dates,
                    "occurrence_count": len(rows),
                }
            )

        return {
            "distinct_registrations_count": len(all_regs),
            "raw_rows_count": len(drugs),
            "returned_count": len(items),
            "truncated_by_limit": len(all_regs) > limit,
            "data": items,
        }

    @classmethod
    def __format_response(cls, drugs: list[Drug]) -> dict:
        return {
            "count": len(drugs),
            "data": [
                {
                    "registration_number": drug.registration_number,
                    "product_name": drug.product_name,
                    "active_ingredient": (
                        (drug.active_ingredient or "").strip() or None
                    ),
                    "registration_holder": drug.registration_holder,
                    "regulatory_category": drug.regulatory_category,
                    "expiration_date": (
                        drug.registration_expiration_date.isoformat()
                        if drug.registration_expiration_date
                        else None
                    ),
                }
                for drug in drugs
            ],
        }
