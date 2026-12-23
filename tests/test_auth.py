def test_google_login_url_includes_calendar_and_gmail_scopes(client):
    res = client.get("/api/v1/auth/google/login")
    assert res.status_code == 200
    data = res.json()
    assert "accounts.google.com/o/oauth2/v2/auth" in data["authorization_url"]
    scopes = data["scopes"]
    assert any("calendar" in s for s in scopes)
    assert any("gmail" in s for s in scopes)
    assert data["state"]


def test_me_requires_authentication(client):
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401


def test_me_and_google_status(client, auth_headers):
    res = client.get("/api/v1/auth/me", headers=auth_headers)
    assert res.status_code == 200
    user = res.json()
    assert user["email"] == "student@example.com"
    assert user["google_connection"]["connected"] is True
    assert user["google_connection"]["calendar_enabled"] is True
    assert user["google_connection"]["gmail_enabled"] is True

    status_res = client.get("/api/v1/auth/google/status", headers=auth_headers)
    assert status_res.status_code == 200
    assert status_res.json()["has_refresh_token"] is True
