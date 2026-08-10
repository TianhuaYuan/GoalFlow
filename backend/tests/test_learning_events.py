async def test_quiz_event_creates_linked_evidence_and_proposal(client):
    response = await client.post(
        "/api/learning/events",
        json={
            "event_type": "quiz.completed",
            "aggregate_type": "quiz_attempt",
            "aggregate_id": "42",
            "subject": "asyncio",
            "payload": {"topic": "asyncio", "score": 0.4},
        },
    )
    assert response.status_code == 201
    event = response.json()["event"]
    evidence = await client.get(f"/api/learning/events/{event['id']}/evidence")
    assert evidence.status_code == 200
    assert evidence.json()["items"][0]["kind"] == "assessment_result"
    assert response.json()["proposal"]["status"] == "draft"


async def test_intervention_requires_explicit_user_decision(client):
    response = await client.post(
        "/api/learning/events",
        json={"event_type": "quiz.completed", "subject": "python", "payload": {"score": 0.2}},
    )
    proposal_id = response.json()["proposal"]["id"]
    approved = await client.post(f"/api/learning/interventions/{proposal_id}/approve", json={"approved": True})
    assert approved.status_code == 200
    assert approved.json()["intervention"]["status"] == "approved"
