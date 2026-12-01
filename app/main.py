from fastapi import FastAPI

app = FastAPI(title="Welcount account")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
