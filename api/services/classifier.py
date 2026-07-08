import instructor
from openai import OpenAI
from pydantic import BaseModel
from config.prompts import CLASSIFIER_PROMPT, IntentCategory, AUTOMATED_CATEGORIES
from config.settings import settings


class IntentResult(BaseModel):
    intent: IntentCategory


class ClassifierService:
    def __init__(self):
        client = OpenAI(
            base_url="https://api.groq.com/openai/v1", api_key=settings.api_key
        )
        self.client = instructor.from_openai(client=client, mode=instructor.Mode.JSON)

    def classify(self, message: str) -> tuple[IntentCategory, bool]:

        human_triggers = [
            "falar com humano",
            "atendente",
            "falar com alguém",
            "quero humano",
        ]
        if any(trigger in message.lower() for trigger in human_triggers):
            return IntentCategory.OTHER, True

        prompt = CLASSIFIER_PROMPT.format(message=message)

        result = self.client.chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            response_model=IntentResult,
        )

        intent = result.intent
        requires_human = intent not in AUTOMATED_CATEGORIES
        return intent, requires_human
