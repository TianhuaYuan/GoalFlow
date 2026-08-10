async def test_seed_demo_is_idempotent_and_clearable(client):
    from scripts.seed_demo import clear_demo, seed_demo

    first = await seed_demo()
    assert first["targets"] == 1
    assert first["tasks"] == 10
    second = await seed_demo()
    assert second["created"] == 0
    cleared = await clear_demo()
    assert cleared["cleared"] == 1
    assert (await client.get("/api/targets")).json()["targets"] == []
