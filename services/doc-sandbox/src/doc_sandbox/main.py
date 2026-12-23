from fastapi import FastAPI

app = FastAPI(title="VeriHire Document Sandbox Worker", version="0.1.0")


@app.get("/health")
def health() -> dict[str, object]:
    return {"success": True, "data": {"status": "ok"}}
