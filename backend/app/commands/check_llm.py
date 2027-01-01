import asyncio

from app.services.llm import Ollama, Settings


async def check():
    llm = Ollama(Settings(streaming=True))
    print(await llm.info())
    if not (await llm.info())["ready"]:
        raise SystemExit("Start local Ollama and install the configured model.")
    metrics = {}
    print(
        await llm.generate(
            [dict(role="user", content="In one sentence describe a rainbow.")],
            metrics,
            None,
        ),
        metrics,
    )
    assert "first_token_ms" in metrics


if __name__ == "__main__":
    asyncio.run(check())
