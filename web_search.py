import os

from tavily import TavilyClient
from dotenv import load_dotenv

load_dotenv()

client = TavilyClient(
    api_key=os.getenv("TAVILY_API_KEY")
)


def web_search(
    query: str,
    max_results: int = 5
):
    """
    Production-grade web search.

    Returns:
        list[dict]
    """

    response = client.search(
        query=query,
        max_results=max_results
    )

    return response.get(
        "results",
        []
    )


def format_search_results(results):
    """
    Convert Tavily results into LLM-friendly context.
    """

    if not results:
        return "No web results found."

    contexts = []

    for idx, item in enumerate(results, start=1):

        contexts.append(
            f"""
Result {idx}

Title:
{item.get("title", "")}

URL:
{item.get("url", "")}

Content:
{item.get("content", "")}
"""
        )

    return "\n\n".join(contexts)