from fastapi import FastAPI

app = FastAPI(title="VeriHire AI Engine", version="0.1.0")


@app.get("/health")
def health() -> dict[str, object]:
    return {"success": True, "data": {"status": "ok"}}
