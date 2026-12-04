"""
lambda_handler.py
Entry point used when the API is deployed to AWS Lambda behind API Gateway
(see infra/template.yaml). Mangum adapts the FastAPI ASGI app to the
Lambda request/response format -- no changes needed to main.py.

Local development still uses `uvicorn main:app --reload` directly.
"""

from mangum import Mangum
from main import app

# api_gateway_base_path tells Mangum (and, through it, FastAPI) about the
# "/Prod" stage prefix that API Gateway always includes in the URL. Without
# this, FastAPI generates absolute URLs like "/openapi.json" instead of
# "/Prod/openapi.json" -- which works fine for the routes Mangum itself
# dispatches, but breaks any request the *browser* makes on its own (e.g.
# the Swagger UI page's own fetch of openapi.json), since that request
# hits API Gateway directly and needs the stage prefix to route correctly.
handler = Mangum(app, api_gateway_base_path="/Prod")