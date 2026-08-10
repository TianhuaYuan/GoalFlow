async def test_focus_event_is_visible_in_learning_loop(client):
    response = await client.post("/api/stats/focus", params={"seconds": 120})
    assert response.status_code == 200

    events = (await client.get("/api/learning-loop/events")).json()["events"]
    assert events[0]["type"] == "focus.recorded"
    assert events[0]["payload"]["duration_seconds"] == 120
