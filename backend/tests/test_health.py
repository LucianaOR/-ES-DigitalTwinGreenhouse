from backend.app import create_app


def test_health_endpoint_returns_service_status() -> None:
    app = create_app({"MQTT_AUTOSTART": False})
    response = app.test_client().get("/api/v1/health")

    assert response.status_code == 200
    assert response.get_json() == {
        "service": "greentwin-backend",
        "status": "ok",
    }
