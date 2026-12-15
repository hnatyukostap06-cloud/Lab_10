import asyncio
from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from store_api.analytics import (
    decimal_inventory_value,
    generate_product_columns,
    product_columns,
)
from store_api.api import create_app, get_http_client
from store_api.models import Product


async def test_health_endpoint(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_analytics_uses_the_store_api_product_model() -> None:
    products = [
        Product(
            name="Mouse",
            description=None,
            price=Decimal("25.50"),
            stock=3,
            category_id=1,
        ),
        Product(
            name="Cable",
            description=None,
            price=Decimal("5.00"),
            stock=4,
            category_id=1,
        ),
    ]
    assert product_columns(products) == ([25.5, 5.0], [3, 4])
    assert decimal_inventory_value(products) == Decimal("96.50")
    assert generate_product_columns(3) == ([1.0, 1.37, 1.74], [0, 17, 34])


@pytest.fixture
async def client(tmp_path) -> AsyncIterator[AsyncClient]:
    app = create_app(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as internal_client,
    ):
        app.dependency_overrides[get_http_client] = lambda: internal_client
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as test_client:
            yield test_client
        app.dependency_overrides.clear()


async def create_product(
    client: AsyncClient,
    *,
    name: str = "Wireless Mouse",
    price: str = "25.50",
    stock: int = 10,
    category_id: int = 1,
) -> dict:
    response = await client.post(
        "/products",
        json={
            "name": name,
            "description": "A test product",
            "price": price,
            "stock": stock,
            "category_id": category_id,
        },
    )
    assert response.status_code == 201
    return response.json()


async def test_product_crud_and_validation(client: AsyncClient) -> None:
    product = await create_product(client)
    product_id = product["id"]

    fetched = await client.get(f"/products/{product_id}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Wireless Mouse"

    updated = await client.patch(
        f"/products/{product_id}", json={"price": "22.00", "stock": 7}
    )
    assert updated.status_code == 200
    assert updated.json()["price"] == "22.00"
    assert updated.json()["stock"] == 7

    invalid = await client.post(
        "/products",
        json={"name": "X", "price": "-1", "stock": -2, "category_id": 1},
    )
    assert invalid.status_code == 422
    null_price = await client.patch(f"/products/{product_id}", json={"price": None})
    assert null_price.status_code == 422

    deleted = await client.delete(f"/products/{product_id}")
    assert deleted.status_code == 204
    assert (await client.get(f"/products/{product_id}")).status_code == 404


async def test_product_accepts_zero_price_and_rejects_blank_name(
    client: AsyncClient,
) -> None:
    free_product = await client.post(
        "/products",
        json={"name": "X", "price": "0", "stock": 0, "category_id": 1},
    )
    assert free_product.status_code == 201
    assert Decimal(free_product.json()["price"]) == Decimal(0)

    blank_name = await client.post(
        "/products",
        json={"name": "   ", "price": "1.00", "stock": 1, "category_id": 1},
    )
    assert blank_name.status_code == 422


async def test_low_stock_filter_uses_threshold_and_pagination(
    client: AsyncClient,
) -> None:
    await create_product(client, name="Almost sold out", stock=2)
    await create_product(client, name="Low stock", stock=5)
    await create_product(client, name="In stock", stock=6)

    response = await client.get(
        "/products/low-stock", params={"threshold": 5, "page_size": 1}
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["items"][0]["name"] == "Almost sold out"

    second_page = await client.get(
        "/products/low-stock",
        params={"threshold": 5, "page": 2, "page_size": 1},
    )
    assert second_page.json()["items"][0]["name"] == "Low stock"


async def test_filter_category_pagination_and_statistics(
    client: AsyncClient,
) -> None:
    await create_product(client, name="Book: Python", price="30.00", category_id=3)
    await create_product(client, name="Python Cable", price="5.00", category_id=1)

    filtered = await client.get(
        "/products",
        params={"search": "Python", "min_price": "10", "page": 1, "page_size": 1},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["name"] == "Book: Python"

    by_id = await client.get("/products", params={"search": "1"})
    assert by_id.status_code == 200
    assert by_id.json()["total"] == 1
    assert by_id.json()["items"][0]["name"] == "Book: Python"

    category = await client.get("/categories/3/products")
    assert category.status_code == 200
    assert [item["name"] for item in category.json()] == ["Book: Python"]

    statistics = await client.get("/products/statistics")
    assert statistics.status_code == 200
    assert statistics.json()["product_count"] == 2
    assert statistics.json()["inventory_value"] == "350.00"
    assert statistics.json()["most_expensive"]["name"] == "Book: Python"


async def test_purchase_is_atomic_and_rejects_insufficient_stock(
    client: AsyncClient,
) -> None:
    product = await create_product(client, stock=3)
    purchased = await client.post(
        f"/products/{product['id']}/purchase", json={"quantity": 2}
    )
    assert purchased.status_code == 200
    assert purchased.json()["total"] == "51.00"
    assert purchased.json()["remaining_stock"] == 1

    rejected = await client.post(
        f"/products/{product['id']}/purchase", json={"quantity": 2}
    )
    assert rejected.status_code == 409
    unchanged = await client.get(f"/products/{product['id']}")
    assert unchanged.json()["stock"] == 1


async def test_concurrent_purchases_do_not_oversell(client: AsyncClient) -> None:
    product = await create_product(client, stock=1)
    responses = await asyncio.gather(
        client.post(f"/products/{product['id']}/purchase", json={"quantity": 1}),
        client.post(f"/products/{product['id']}/purchase", json={"quantity": 1}),
    )

    assert sorted(response.status_code for response in responses) == [200, 409]
    remaining = await client.get(f"/products/{product['id']}")
    assert remaining.json()["stock"] == 0


async def test_batch_fetch_uses_async_http_client(client: AsyncClient) -> None:
    first = await create_product(client, name="First Product")
    second = await create_product(client, name="Second Product")

    response = await client.post(
        "/products/batch",
        json={"product_ids": [first["id"], second["id"]]},
    )
    assert response.status_code == 200
    assert [product["name"] for product in response.json()] == [
        "First Product",
        "Second Product",
    ]

    duplicate_ids = await client.post(
        "/products/batch",
        json={"product_ids": [first["id"], first["id"]]},
    )
    assert duplicate_ids.status_code == 422


async def test_missing_category_and_invalid_price_range(client: AsyncClient) -> None:
    missing_category = await client.post(
        "/products",
        json={
            "name": "Orphan product",
            "price": "1.00",
            "stock": 1,
            "category_id": 999,
        },
    )
    assert missing_category.status_code == 404

    invalid_range = await client.get(
        "/products", params={"min_price": "20", "max_price": "10"}
    )
    assert invalid_range.status_code == 422


async def test_category_statistics_cache_is_invalidated_by_product_changes(
    client: AsyncClient,
) -> None:
    product = await create_product(client, price="25.50", stock=10, category_id=1)

    initial = await client.get("/categories/1/statistics")
    repeated = await client.get("/categories/1/statistics")
    assert initial.status_code == repeated.status_code == 200
    assert initial.json() == repeated.json()
    assert initial.json() == {
        "category_id": 1,
        "product_count": 1,
        "stock_units": 10,
        "inventory_value": "255.00",
        "average_price": "25.50",
    }

    updated = await client.patch(
        f"/products/{product['id']}", json={"price": "22.00", "stock": 7}
    )
    assert updated.status_code == 200
    after_update = await client.get("/categories/1/statistics")
    assert after_update.json()["stock_units"] == 7
    assert after_update.json()["inventory_value"] == "154.00"

    purchased = await client.post(
        f"/products/{product['id']}/purchase", json={"quantity": 2}
    )
    assert purchased.status_code == 200
    after_purchase = await client.get("/categories/1/statistics")
    assert after_purchase.json()["stock_units"] == 5
    assert after_purchase.json()["inventory_value"] == "110.00"

    deleted = await client.delete(f"/products/{product['id']}")
    assert deleted.status_code == 204
    after_delete = await client.get("/categories/1/statistics")
    assert after_delete.json()["product_count"] == 0
    assert after_delete.json()["inventory_value"] == "0.00"


async def test_category_statistics_rejects_unknown_category(
    client: AsyncClient,
) -> None:
    response = await client.get("/categories/999/statistics")
    assert response.status_code == 404
