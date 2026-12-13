import asyncio
from typing import Any

import httpx


async def fetch_product(
    client: httpx.AsyncClient,
    base_url: str,
    product_id: int,
    semaphore: asyncio.Semaphore,
    *,
    attempts: int = 3,
) -> dict[str, Any]:
    async with semaphore:
        for attempt in range(attempts):
            try:
                response = await client.get(f"{base_url}/products/{product_id}")
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as error:
                if error.response.status_code < 500 or attempt == attempts - 1:
                    raise
            except httpx.RequestError:
                if attempt == attempts - 1:
                    raise
            await asyncio.sleep(0.1 * (2**attempt))
    raise RuntimeError("Product request exhausted retries")


async def fetch_products(
    client: httpx.AsyncClient, base_url: str, product_ids: list[int]
) -> list[dict[str, Any]]:
    semaphore = asyncio.Semaphore(5)
    tasks = [
        asyncio.create_task(fetch_product(client, base_url, product_id, semaphore))
        for product_id in product_ids
    ]
    return list(await asyncio.gather(*tasks))
