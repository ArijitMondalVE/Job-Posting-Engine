from pydantic import BaseModel, Field


class CompaniesHouseAddress(BaseModel):
    address_line_1: str | None = None
    address_line_2: str | None = None
    locality: str | None = None
    region: str | None = None
    postal_code: str | None = None
    country: str | None = None


class CompaniesHouseSearchItem(BaseModel):
    company_number: str
    title: str
    company_status: str = "unknown"
    company_type: str | None = None
    date_of_creation: str | None = None
    date_of_cessation: str | None = None
    address_snippet: str | None = None
    address: CompaniesHouseAddress | None = None


class CompaniesHouseSearchResponse(BaseModel):
    items: list[CompaniesHouseSearchItem] = Field(default_factory=list)
    total_results: int = 0


class CompaniesHouseProfileResponse(BaseModel):
    company_number: str
    company_name: str
    company_status: str = "unknown"
    type: str | None = None
    date_of_creation: str | None = None
    date_of_cessation: str | None = None
    registered_office_address: CompaniesHouseAddress | None = None
    sic_codes: list[str] = Field(default_factory=list)
    last_full_members_list_date: str | None = None
