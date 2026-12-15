"""Run the authenticated RevenueGuard AI v3 FastAPI backend locally on 127.0.0.1:8000."""
from revenueguard.api.app import create_app

app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
