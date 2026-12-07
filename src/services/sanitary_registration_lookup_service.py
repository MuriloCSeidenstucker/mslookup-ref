from dataclasses import asdict, dataclass, field
from typing import Optional

from sqlalchemy.orm import Session

from src.repositories.drug_presentations_repository import DrugPresentationsRepository
from src.repositories.drugs_repository import DrugsRepository
from src.repositories.medical_devices_repository import MedicalDevicesRepository
from src.utils.device_search_tokens import normalize_digits
from src.utils.normalizer import normalize_text


@dataclass
class SanitaryLookupCandidate:
    base: str
    base_match: str
    registration_number: str
    process_number: Optional[str]
    commercial_name: Optional[str]
    technical_name: Optional[str]
    risk_class: Optional[str]
    regulatory_category: Optional[str]
    holder_name: Optional[str]
    manufacturer_name: Optional[str]
    validity_raw: Optional[str]
    default_model: Optional[str] = None

    def to_metadata_dict(self) -> dict:
        return {
            "base": self.base,
            "registration_number": self.registration_number,
            "process_number": self.process_number,
            "commercial_name": self.commercial_name,
            "technical_name": self.technical_name,
            "risk_class": self.risk_class,
            "regulatory_category": self.regulatory_category,
            "holder_name": self.holder_name,
            "manufacturer_name": self.manufacturer_name,
            "validity_raw": self.validity_raw,
            "default_model": self.default_model,
            "ambiguous": False,
        }


@dataclass
class SanitaryRegistrationLookupResult:
    registration_number: Optional[str]
    found: bool
    is_ambiguous: bool
    manual_unverified: bool
    base_match: Optional[str]
    metadata: Optional[dict]
    candidates: list[SanitaryLookupCandidate] = field(default_factory=list)
    presentation_matched: bool = False
    matched_presentation_registration: Optional[str] = None
    matched_presentation_description: Optional[str] = None
    resolution_scope: Optional[str] = None


class SanitaryRegistrationLookupService:
    def __init__(self, session: Session):
        self.__devices_repo = MedicalDevicesRepository(session)
        self.__drugs_repo = DrugsRepository(session)
        self.__pres_repo = DrugPresentationsRepository(session)

    def lookup(
        self, registration_number: Optional[str]
    ) -> SanitaryRegistrationLookupResult:
        reg_digits = normalize_digits(registration_number)
        if not reg_digits:
            return SanitaryRegistrationLookupResult(
                registration_number=None,
                found=False,
                is_ambiguous=False,
                manual_unverified=True,
                base_match=None,
                metadata=None,
                candidates=[],
            )

        candidates: list[SanitaryLookupCandidate] = []

        device = self.__devices_repo.get_by_registration_number(reg_digits)
        if device is not None:
            first_mfg = (
                device.manufacturers[0].manufacturer_name
                if device.manufacturers
                else None
            )
            default_model = device.models[0] if device.models else None
            reg_cat = (
                f"Dispositivo Médico (Classe {device.risk_class})"
                if device.risk_class
                else "Dispositivo Médico"
            )
            candidates.append(
                SanitaryLookupCandidate(
                    base="medical_devices",
                    base_match="MEDICAL_DEVICES",
                    registration_number=device.registration_number,
                    process_number=device.process_number,
                    commercial_name=device.commercial_name,
                    technical_name=device.technical_name,
                    risk_class=device.risk_class,
                    regulatory_category=reg_cat,
                    holder_name=device.holder_name,
                    manufacturer_name=first_mfg,
                    validity_raw=device.validity_raw,
                    default_model=default_model,
                )
            )

        pres_matched = False
        pres_reg_found: Optional[str] = None
        pres_desc_found: Optional[str] = None
        if len(reg_digits) == 13 and self.__pres_repo.tables_available():
            pres_hits = self.__pres_repo.list_by_presentation_registration(reg_digits)
            if pres_hits:
                pres_matched = True
                pres_reg_found = pres_hits[0].presentation_registration_number
                pres_desc_found = pres_hits[0].original_description

        seen_drugs: set[tuple[str, str, str]] = set()
        drugs_rows = self.__drugs_repo.list_by_registration_number(reg_digits)
        if not drugs_rows and len(reg_digits) == 13:
            drugs_rows = self.__drugs_repo.list_by_registration_number(reg_digits[:9])
        for drug in drugs_rows:
            key = (
                normalize_text(drug.product_name) or "",
                normalize_text(drug.registration_holder) or "",
                normalize_text(drug.regulatory_category) or "",
            )
            if key in seen_drugs:
                continue
            seen_drugs.add(key)
            candidates.append(
                SanitaryLookupCandidate(
                    base="drugs",
                    base_match="DRUGS",
                    registration_number=drug.registration_number,
                    process_number=None,
                    commercial_name=drug.product_name,
                    technical_name=drug.active_ingredient or drug.regulatory_category,
                    risk_class=None,
                    regulatory_category=drug.regulatory_category,
                    holder_name=drug.registration_holder,
                    manufacturer_name=None,
                    validity_raw=drug.registration_status,
                    default_model=None,
                )
            )

        if not candidates:
            return SanitaryRegistrationLookupResult(
                registration_number=reg_digits,
                found=False,
                is_ambiguous=False,
                manual_unverified=True,
                base_match="ABSENT",
                metadata=None,
                candidates=[],
                presentation_matched=pres_matched,
                matched_presentation_registration=pres_reg_found,
                matched_presentation_description=pres_desc_found,
                resolution_scope="ABSENT",
            )

        scope = "BASE_REGISTRATION_9_DIGITS"
        if len(reg_digits) == 13:
            scope = (
                "EXACT_PRESENTATION_13_DIGITS"
                if pres_matched
                else "BASE_REGISTRATION_ONLY_13_DIGITS"
            )
        elif any(c.base == "medical_devices" for c in candidates):
            scope = "MEDICAL_DEVICE_REGISTRATION"

        if len(candidates) == 1:
            unique = candidates[0]
            return SanitaryRegistrationLookupResult(
                registration_number=reg_digits,
                found=True,
                is_ambiguous=False,
                manual_unverified=False,
                base_match=unique.base_match,
                metadata=unique.to_metadata_dict(),
                candidates=candidates,
                presentation_matched=pres_matched,
                matched_presentation_registration=pres_reg_found,
                matched_presentation_description=pres_desc_found,
                resolution_scope=scope,
            )

        return SanitaryRegistrationLookupResult(
            registration_number=reg_digits,
            found=True,
            is_ambiguous=True,
            manual_unverified=False,
            base_match="AMBIGUOUS",
            metadata={
                "base": "ambiguous",
                "registration_number": reg_digits,
                "ambiguous": True,
                "regulatory_category": None,
                "matches": [asdict(c) for c in candidates],
            },
            candidates=candidates,
            presentation_matched=pres_matched,
            matched_presentation_registration=pres_reg_found,
            matched_presentation_description=pres_desc_found,
            resolution_scope=scope,
        )
