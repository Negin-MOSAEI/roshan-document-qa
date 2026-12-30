import os

from documents.qa import ollama_client_options
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Check local Ollama with a synthetic Persian document."

    def handle(self, *args, **options):
        from langchain_ollama import ChatOllama

        llm = ChatOllama(
            base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            model=os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b"),
            temperature=0,
            num_ctx=2048,
            num_predict=64,
            client_kwargs=ollama_client_options(),
        )
        try:
            answer = llm.invoke([
                ("system", "فقط بر اساس متن، پاسخ را با یک عدد بنویس."),
                ("human", "کارکنان شرکت فرضی آفتاب سالانه ۳۷ روز مرخصی دارند. مرخصی سالانه چند روز است؟"),
            ])
        except Exception as exc:
            raise CommandError(f"Local Ollama request failed: {exc}") from exc
        self.stdout.write(answer.content)
        if "37" not in answer.content and "۳۷" not in answer.content:
            raise CommandError("Expected 37 in the answer.")
