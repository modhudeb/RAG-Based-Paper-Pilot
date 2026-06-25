import json
import requests
import os
from groq import Groq


def stream_ollama_response(prompt: str, model: str):
    """
    Stream Ollama tokens.
    """

    response = requests.post(
        "http://localhost:11434/api/generate",
        json={"model": model, "prompt": prompt, "stream": True},
        stream=True,
        timeout=300
    )

    for line in response.iter_lines():
        if not line:
            continue

        data = json.loads(line.decode("utf-8"))
        token = data.get("response", "")

        if token:
            yield token

        if data.get("done", False):
            break


def stream_groq_response(prompt: str, model: str):
    """
    Stream Groq tokens.
    Yields "__GROQ_ERROR__: message" if the model request fails.
    """

    client = Groq(api_key=os.getenv("GROQ_API_KEY"))

    try:
        stream = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            stream=True
        )

        for chunk in stream:
            token = chunk.choices[0].delta.content
            if token:
                yield token

    except Exception as e:
        error_msg = str(e)
        if "terms" in error_msg.lower() or "model_terms_required" in error_msg:
            yield "__GROQ_ERROR__:MODEL_TERMS_REQUIRED"
        else:
            yield f"__GROQ_ERROR__:{error_msg}"
