"""
lambda_handler.py
Entry point used when the API is deployed to AWS Lambda behind API Gateway
(see infra/template.yaml). Mangum adapts the FastAPI ASGI app to the
Lambda request/response format -- no changes needed to main.py.

Local development still uses `uvicorn main:app --reload` directly.
"""

from mangum import Mangum
from main import app

handler = Mangum(app)
