from datetime import datetime, timedelta, timezone


def test_projects_courses_tasks_sessions_reminders_crud(client, auth_headers):
    # Project
    p_res = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Dart Launch", "description": "Ship v1 backend"},
    )
    assert p_res.status_code == 201
    project_id = p_res.json()["id"]

    # Course
    c_res = client.post(
        "/api/v1/courses",
        headers=auth_headers,
        json={"code": "CS101", "title": "Intro to AI", "credits": 4},
    )
    assert c_res.status_code == 201
    course_id = c_res.json()["id"]

    # Task linked to project & course
    t_res = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={
            "title": "Read attention paper",
            "priority": "high",
            "project_id": project_id,
            "course_id": course_id,
        },
    )
    assert t_res.status_code == 201
    task_id = t_res.json()["id"]

    # Mark task done and verify completed_at
    done_res = client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=auth_headers,
        json={"status": "done"},
    )
    assert done_res.status_code == 200
    assert done_res.json()["completed_at"] is not None

    # Study session + stats
    s_res = client.post(
        "/api/v1/study-sessions",
        headers=auth_headers,
        json={
            "title": "Deep work on CS101",
            "planned_minutes": 50,
            "actual_minutes": 45,
            "focus_rating": 4,
            "course_id": course_id,
            "task_id": task_id,
        },
    )
    assert s_res.status_code == 201

    stats_res = client.get("/api/v1/study-sessions/stats", headers=auth_headers)
    assert stats_res.status_code == 200
    assert stats_res.json()["total_sessions"] == 1
    assert stats_res.json()["total_minutes"] == 45
    assert stats_res.json()["average_focus_rating"] == 4.0

    # Reminder
    remind_at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    r_res = client.post(
        "/api/v1/reminders",
        headers=auth_headers,
        json={"title": "Review flashcards", "remind_at": remind_at, "task_id": task_id},
    )
    assert r_res.status_code == 201
    assert len(client.get("/api/v1/reminders", headers=auth_headers).json()) == 1
