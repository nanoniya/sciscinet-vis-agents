"""Serve the production build and API on one loopback origin."""
import os
for key in "OPENROUTER_API_KEY ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL OPENAI_API_KEY".split():
    os.environ.pop(key, None)
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.main import app, ROOT
import uvicorn

app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

@app.middleware("http")
async def same_origin(request, call_next):
    if request.method == "POST":
        if request.headers.get("origin", str(request.base_url).rstrip("/")) != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail":"Use the local app origin"}, status_code=403)
        if request.headers.get("content-type","").split(";")[0] != "application/json":
            return JSONResponse({"detail":"Expected JSON"}, status_code=415)
    return await call_next(request)

app.mount("/", StaticFiles(directory=ROOT/"frontend/dist",html=True),name="workbench")
if __name__=="__main__":
    uvicorn.run(app, host="127.0.0.1",port=8765)
