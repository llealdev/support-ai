from pydantic import BaseModel
from typing import Literal, Optional
from config.prompts import IntentCategory


class SupportRequest(BaseModel):
    message: str
    order_id: str
    customer_id: str


class SupportResponse(BaseModel):
    order_id: str
    customer_id: str
    intent: IntentCategory
    resolved_autmoatically: bool
    message_to_customer: str
    action_taken: Optional[str] = None
    escalation_sumary: Optional[str] = None
    needs_human_approval: bool = False
