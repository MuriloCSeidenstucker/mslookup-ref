# pylint: disable=E1102:not-callable

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infra.db.settings.base import Base


class ConferenceEntity(Base):
    __tablename__ = "conferences"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    source_filename: Mapped[str] = mapped_column(String, nullable=False)
    source_system: Mapped[str] = mapped_column(String, nullable=False)
    source_sheet_name: Mapped[str | None] = mapped_column(String, nullable=True)
    header_row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    import_warnings_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    conference_domain: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quoted_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    incomplete_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    search_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    search_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    search_running: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_base_updated_at: Mapped[str | None] = mapped_column(String, nullable=True)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ConferenceItemEntity(Base):
    __tablename__ = "conference_items"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    conference_id: Mapped[str] = mapped_column(
        String, ForeignKey("conferences.id", ondelete="CASCADE"), nullable=False
    )
    row_order: Mapped[int] = mapped_column(Integer, nullable=False)
    source_sheet_name: Mapped[str | None] = mapped_column(String, nullable=True)
    source_row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_number: Mapped[str] = mapped_column(String, nullable=False)
    item_number_generated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(String, nullable=True)
    quantity: Mapped[str | None] = mapped_column(String, nullable=True)
    offered_brand: Mapped[str | None] = mapped_column(String, nullable=True)
    original_offered_brand: Mapped[str | None] = mapped_column(String, nullable=True)
    brand_divergence_status: Mapped[str | None] = mapped_column(String, nullable=True)
    candidates_brand_warning: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit_price: Mapped[str | None] = mapped_column(String, nullable=True)
    extra_manufacturer: Mapped[str | None] = mapped_column(String, nullable=True)
    extra_model: Mapped[str | None] = mapped_column(String, nullable=True)
    extra_commercial_code: Mapped[str | None] = mapped_column(String, nullable=True)
    is_quoted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_incomplete_data: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    selected_for_search: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    item_domain: Mapped[str | None] = mapped_column(String, nullable=True)
    suggested_domain: Mapped[str | None] = mapped_column(String, nullable=True)
    domain_manually_set: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    search_status: Mapped[str] = mapped_column(String, nullable=False)
    search_terms_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    search_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    candidate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_searched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_status: Mapped[str] = mapped_column(String, nullable=False)
    decision_type: Mapped[str] = mapped_column(String, nullable=False)
    decision_source: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_registration_number: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    selected_process_number: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_candidate_id: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_commercial_name: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_technical_name: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_holder_name: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_manufacturer_name: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    selected_model: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_validity: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_presentation_registration_number: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    selected_presentation_id: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_presentation_description: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    selected_snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    manual_unverified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    normative_act: Mapped[str | None] = mapped_column(String, nullable=True)
    normative_article: Mapped[str | None] = mapped_column(String, nullable=True)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_link: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_export_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    official_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    base_change_alert: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_search_event_id: Mapped[str | None] = mapped_column(String, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ConferenceItemCandidateEntity(Base):
    __tablename__ = "conference_item_candidates"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    item_id: Mapped[str] = mapped_column(
        String, ForeignKey("conference_items.id", ondelete="CASCADE"), nullable=False
    )
    rank_order: Mapped[int] = mapped_column(Integer, nullable=False)
    registration_number: Mapped[str] = mapped_column(String, nullable=False)
    process_number: Mapped[str] = mapped_column(String, nullable=False)
    commercial_name: Mapped[str] = mapped_column(String, nullable=False)
    technical_name: Mapped[str] = mapped_column(String, nullable=False)
    risk_class: Mapped[str] = mapped_column(String, nullable=False)
    holder_cnpj: Mapped[str] = mapped_column(String, nullable=False)
    holder_name: Mapped[str] = mapped_column(String, nullable=False)
    manufacturers_json: Mapped[str] = mapped_column(Text, nullable=False)
    models_json: Mapped[str] = mapped_column(Text, nullable=False)
    publication_date: Mapped[str | None] = mapped_column(String, nullable=True)
    validity_raw: Mapped[str] = mapped_column(String, nullable=False)
    validity_date: Mapped[str | None] = mapped_column(String, nullable=True)
    is_indeterminate_validity: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_updated_at: Mapped[str] = mapped_column(String, nullable=False)
    match_evidences_json: Mapped[str] = mapped_column(Text, nullable=False)
    official_portal_url: Mapped[str] = mapped_column(String, nullable=False)
    official_detail_url: Mapped[str | None] = mapped_column(String, nullable=True)
    official_url_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    candidate_domain: Mapped[str | None] = mapped_column(String, nullable=True)
    extra_details_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class ConferenceSearchEventEntity(Base):
    __tablename__ = "conference_search_events"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    conference_id: Mapped[str] = mapped_column(
        String, ForeignKey("conferences.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[str] = mapped_column(
        String, ForeignKey("conference_items.id", ondelete="CASCADE"), nullable=False
    )
    search_origin: Mapped[str] = mapped_column(String, nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String, nullable=False)
    search_status: Mapped[str] = mapped_column(String, nullable=False)
    item_description_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    item_brand_snapshot: Mapped[str | None] = mapped_column(String, nullable=True)
    item_manufacturer_snapshot: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    item_model_snapshot: Mapped[str | None] = mapped_column(String, nullable=True)
    original_criteria_json: Mapped[str] = mapped_column(Text, nullable=False)
    complementary_criteria_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    search_terms_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_dataset_key: Mapped[str | None] = mapped_column(String, nullable=True)
    base_source_updated_at: Mapped[str | None] = mapped_column(String, nullable=True)
    base_last_ingested_at: Mapped[str | None] = mapped_column(String, nullable=True)
    total_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stored_candidates_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    results_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    search_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    searched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ConferenceDecisionEventEntity(Base):
    __tablename__ = "conference_decision_events"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    conference_id: Mapped[str] = mapped_column(
        String, ForeignKey("conferences.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[str] = mapped_column(
        String, ForeignKey("conference_items.id", ondelete="CASCADE"), nullable=False
    )
    event_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    action_type: Mapped[str] = mapped_column(String, nullable=False)
    supersedes_event_id: Mapped[str | None] = mapped_column(String, nullable=True)
    is_correction: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    item_description_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    item_brand_snapshot: Mapped[str | None] = mapped_column(String, nullable=True)
    item_model_snapshot: Mapped[str | None] = mapped_column(String, nullable=True)
    search_event_id: Mapped[str | None] = mapped_column(String, nullable=True)
    search_origin: Mapped[str | None] = mapped_column(String, nullable=True)
    decision_origin: Mapped[str] = mapped_column(String, nullable=False)
    candidate_found: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    candidate_chosen: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    manual_registration: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    non_numbered_framing: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    decision_type: Mapped[str] = mapped_column(String, nullable=False)
    decision_source: Mapped[str | None] = mapped_column(String, nullable=True)
    review_status: Mapped[str] = mapped_column(String, nullable=False)
    selected_candidate_id: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_candidate_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    selected_registration_number: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    selected_process_number: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_commercial_name: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_technical_name: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_holder_name: Mapped[str | None] = mapped_column(String, nullable=True)
    selected_manufacturer_name: Mapped[str | None] = mapped_column(
        String, nullable=True
    )
    selected_model: Mapped[str | None] = mapped_column(String, nullable=True)
    match_evidences_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    manual_unverified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    normative_act: Mapped[str | None] = mapped_column(String, nullable=True)
    normative_article: Mapped[str | None] = mapped_column(String, nullable=True)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_link: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_export_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    official_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    base_source_updated_at: Mapped[str | None] = mapped_column(String, nullable=True)
    external_import_id: Mapped[str | None] = mapped_column(String, nullable=True)
    external_raw_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_normalized_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ConferenceExternalImportEntity(Base):
    __tablename__ = "conference_external_imports"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    conference_id: Mapped[str] = mapped_column(
        String, ForeignKey("conferences.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String, nullable=False)
    applied_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


Index("ix_ci_conference_id", ConferenceItemEntity.conference_id)
Index("ix_ci_search_status", ConferenceItemEntity.search_status)
Index("ix_ci_review_status", ConferenceItemEntity.review_status)
Index("ix_ci_decision_type", ConferenceItemEntity.decision_type)
Index("ix_ci_selected_reg", ConferenceItemEntity.selected_registration_number)
Index("ix_cic_item_id", ConferenceItemCandidateEntity.item_id)
Index(
    "ix_cic_rank",
    ConferenceItemCandidateEntity.item_id,
    ConferenceItemCandidateEntity.rank_order,
)
Index(
    "ix_cse_conf_item",
    ConferenceSearchEventEntity.conference_id,
    ConferenceSearchEventEntity.item_id,
)
Index(
    "ix_cse_item_searched_at",
    ConferenceSearchEventEntity.item_id,
    ConferenceSearchEventEntity.searched_at,
)
Index(
    "ix_cde_conf_item",
    ConferenceDecisionEventEntity.conference_id,
    ConferenceDecisionEventEntity.item_id,
)
Index(
    "ix_cde_item_seq",
    ConferenceDecisionEventEntity.item_id,
    ConferenceDecisionEventEntity.event_sequence,
)
Index(
    "ix_cei_conf_imported_at",
    ConferenceExternalImportEntity.conference_id,
    ConferenceExternalImportEntity.imported_at,
)
