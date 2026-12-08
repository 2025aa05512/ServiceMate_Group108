"""
llm_handler.py
--------------
Thin wrapper around the Gemini client.
Keeps model name, temperature and token limits in one place.
"""

import os
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()


class LLMHandler:
    def __init__(self, model_name: str = "gemini-2.0-flash", temperature: float = 0.2):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables.")

        self.client = genai.Client(api_key=api_key)
        self.model_name = model_name
        self.temperature = temperature

    def create_chat(self, system_instruction: str, tools: list = None):
        """
        Create a new chat session with the given system prompt and tools.
        """
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=self.temperature,
            max_output_tokens=400,          # reserve space for reply (V01)
        )
        if tools:
            config.tools = tools

        return self.client.chats.create(
            model=self.model_name,
            config=config
        )

    def generate(self, prompt: str, system_instruction: str = None) -> str:
        """
        One-shot generation (useful for experiments / evaluation).
        """
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=self.temperature,
            max_output_tokens=400,
        )
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=config
        )
        return response.text or ""