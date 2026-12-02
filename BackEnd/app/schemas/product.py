from typing import List, Optional
from pydantic import BaseModel, Field

class StoreProductCreate(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=100)
    sell_price: int = Field(..., ge=0)
    categories: List[str] = Field(default_factory=list)
    is_available: bool = True

class StoreProductUpdate(BaseModel):
    sell_price: Optional[int] = Field(None, ge=0)
    is_available: Optional[bool] = None

class RatingRequest(BaseModel):
    score: int = Field(..., ge=1, le=10)
    comment: Optional[str] = Field(None, max_length=500)