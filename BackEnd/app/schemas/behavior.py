from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class ClickEventCreate(BaseModel):
    target_type: Literal["store", "product", "banner", "other"]
    target_id: str = Field(..., min_length=1, max_length=100)
    store_id: Optional[int] = None
    product_id: Optional[int] = None
    source_page: Optional[str] = Field(None, max_length=100)
    session_id: Optional[str] = Field(None, max_length=100)
    metadata: Optional[dict[str, Any]] = None


class SearchEventCreate(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=200)
    filters: Optional[dict[str, Any]] = None
    result_count: Optional[int] = Field(None, ge=0)
    session_id: Optional[str] = Field(None, max_length=100)