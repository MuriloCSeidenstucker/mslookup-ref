from pydantic import BaseModel, ConfigDict, Field, field_validator


class DrugAttributesSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    registration_number: str = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Número de registro oficial do medicamento na ANVISA",
        examples=["123456789"],
    )
    product_name: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Nome comercial do produto",
        examples=["AMOXICILINA"],
    )
    active_ingredient: str | None = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Princípio ativo do medicamento (null quando ausente na base oficial)",
        examples=["AMOXICILINA TRI-hIDRATADA"],
    )

    @field_validator("active_ingredient", mode="before")
    @classmethod
    def _normalize_empty_active_ingredient(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    registration_holder: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Empresa detentora do registro na ANVISA",
        examples=["PRATI DONADUZZI & CIA LTDA"],
    )
    regulatory_category: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Categoria regulatória do medicamento",
        examples=["Genérico"],
    )
    expiration_date: str | None = Field(
        ...,
        description="Data de validade do registro em formato ISO (AAAA-MM-DD)",
        examples=["2030-12-31"],
    )


class DrugResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    count: int = Field(..., description="Quantidade total de registros retornados")
    data: list[DrugAttributesSchema] = Field(
        ..., description="Lista contendo os medicamentos localizados"
    )


class DrugQuerySchema(BaseModel):
    product_name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Nome comercial ou parte dele para busca por aproximação",
        examples=["AMOXICILINA"],
    )
    active_ingredient: str | None = Field(
        None,
        min_length=1,
        max_length=100,
        description="Filtro opcional por princípio ativo",
        examples=["AMOXICILINA TRI-hIDRATADA"],
    )
    registration_holder: str | None = Field(
        None,
        min_length=1,
        max_length=100,
        description="Filtro opcional pela empresa detentora do registro",
        examples=["PRATI DONADUZZI & CIA LTDA"],
    )
    regulatory_category: str | None = Field(
        None,
        min_length=1,
        max_length=100,
        description="Filtro opcional por categoria regulatória",
        examples=["Genérico"],
    )


class DrugGroupedItemSchema(BaseModel):
    registration_number: str
    product_name: str
    product_names: list[str]
    active_ingredient: str | None = None
    active_ingredients: list[str]
    registration_holder: str
    registration_holders: list[str]
    regulatory_category: str
    regulatory_categories: list[str]
    registration_statuses: list[str]
    registration_status_label: str
    has_status_divergence: bool
    has_data_divergence: bool
    data_divergences: list[str]
    expiration_date: str | None = None
    expiration_dates: list[str]
    occurrence_count: int


class DrugGroupedResponseSchema(BaseModel):
    distinct_registrations_count: int
    raw_rows_count: int
    returned_count: int
    truncated_by_limit: bool
    data: list[DrugGroupedItemSchema]


class PharmaceuticalSpecializedQuerySchema(BaseModel):
    description: str = Field(..., min_length=1, max_length=500)
    brand: str | None = Field(None, max_length=200)
    complementary_info: str | None = Field(None, max_length=300)
    limit: int = Field(20, ge=1, le=100)


class PharmaceuticalSpecializedCandidateSchema(BaseModel):
    registration_number: str
    product_name: str
    active_ingredient: str | None = None
    regulatory_category: str
    registration_holder: str
    holder_cnpj: str | None = None
    registration_status: str
    match_evidences: list[str]
    official_portal_url: str
    official_detail_url: str | None = None
    official_url_verified: bool = False
    extra_details: dict


class PharmaceuticalSpecializedResponseSchema(BaseModel):
    query_description: str
    brand_or_lab: str | None = None
    total_candidates_evaluated: int
    count: int
    presentations_table_available: bool
    warnings: list[str]
    query_extracted: dict
    candidates: list[PharmaceuticalSpecializedCandidateSchema]
