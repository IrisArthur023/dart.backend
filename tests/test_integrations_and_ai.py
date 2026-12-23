def test_mcp_catalog_and_recommended_stack(client):
    res = client.get("/api/v1/integrations/mcp/catalog")
    assert res.status_code == 200
    catalog = res.json()
    assert len(catalog) >= 40

    rec_res = client.get("/api/v1/integrations/mcp/catalog?recommended_only=true")
    assert rec_res.status_code == 200
    recommended = rec_res.json()
    assert len(recommended) == 15
    assert recommended[0]["key"] == "github"


def test_mcp_connection_lifecycle_and_export(client, auth_headers):
    conn_res = client.post(
        "/api/v1/integrations/mcp/connections",
        headers=auth_headers,
        json={"server_key": "linear", "credentials": "lin_api_secret", "read_only": True},
    )
    assert conn_res.status_code == 201
    conn = conn_res.json()
    assert conn["has_credentials"] is True
    assert "lin_api_secret" not in str(conn)

    local_res = client.post(
        "/api/v1/integrations/mcp/connections",
        headers=auth_headers,
        json={"server_key": "brave-search", "read_only": True},
    )
    assert local_res.status_code == 201

    export_res = client.get("/api/v1/integrations/mcp/export", headers=auth_headers)
    assert export_res.status_code == 200
    servers = export_res.json()["mcpServers"]
    assert servers["linear"]["url"] == "https://mcp.linear.app/mcp"
    assert servers["brave-search"]["command"] == "npx"


def test_gmail_send_requires_explicit_confirmation(client, auth_headers):
    res = client.post(
        "/api/v1/integrations/google/gmail/send",
        headers=auth_headers,
        json={
            "to": "prof@example.com",
            "subject": "Question",
            "body": "Hello Professor",
            "confirmed": False,
        },
    )
    assert res.status_code == 400
    assert "confirmation" in res.json()["detail"].lower()


def test_ai_profiles_chat_and_study_plan(client, auth_headers):
    profiles = client.get("/api/v1/ai/profiles")
    assert profiles.status_code == 200
    assert len(profiles.json()) == 5

    chat_res = client.post(
        "/api/v1/ai/chat",
        headers=auth_headers,
        json={"message": "Plan my week", "assistant_profile": "personal"},
    )
    assert chat_res.status_code == 200
    body = chat_res.json()
    assert body["conversation_id"]
    assert body["provider"] == "mock"

    plan_res = client.post(
        "/api/v1/ai/study-plan",
        headers=auth_headers,
        json={"days_ahead": 5, "daily_hours": 2.5},
    )
    assert plan_res.status_code == 200
    assert "plan" in plan_res.json()
