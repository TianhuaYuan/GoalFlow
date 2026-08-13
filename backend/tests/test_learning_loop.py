async def test_focus_recorded_and_visible_in_stats(client):
    response = await client.post("/api/stats/focus", params={"seconds": 120})
    assert response.status_code == 200

    stats = (await client.get("/api/stats")).json()
    assert stats["focus_total_seconds"] >= 120
