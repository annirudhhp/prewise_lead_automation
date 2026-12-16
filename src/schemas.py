from pydantic import BaseModel, EmailStr, Field
from typing import Dict, Any, Optional


class Lead(BaseModel):
    id: str = Field(..., description="Unique lead ID")
    name: Optional[str] = Field(None, description="Lead full name")
    email: Optional[EmailStr] = None
    source: str = Field(..., description="Lead source (e.g., 'instagram', 'website'")
    payload: Dict[str, Any] = Field(..., description="Raw payload data")
    status: Optional[str] = Field("new", description="Lead processing status")