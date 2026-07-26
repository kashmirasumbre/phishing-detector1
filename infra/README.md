# Deploying to AWS

This uses AWS SAM (Serverless Application Model) to deploy the Lambda + API
Gateway + DynamoDB + S3 stack shown in the architecture diagram. Do this on
your own machine, not in a sandboxed environment — it needs real AWS
credentials and internet access.

## Prerequisites

```bash
# Install AWS CLI + SAM CLI
pip install awscli aws-sam-cli --break-system-packages

# Configure your AWS credentials (use a free-tier / student account)
aws configure
```

Set a budget alert first (Billing → Budgets in the AWS console) — this was
flagged in the project plan as a design decision worth showing evaluators,
not just a safety net.

## Deploy the API stack

```bash
cd phishing-detector
sam build --template infra/template.yaml
sam deploy --guided
```

`sam deploy --guided` will ask for a stack name, region, and confirm IAM role
creation — accept the defaults for a first deploy. It prints the API Gateway
URL at the end (also available afterward via the `ApiUrl` output in
CloudFormation). Update `API_BASE_URL` in `extension/background.js` and
`dashboard/index.html` to that URL.

## Building the retraining Lambda layer

The retraining function needs pandas/scikit-learn/joblib, which are too
large for a plain Lambda zip. Build a layer:

```bash
mkdir -p layer/python
pip install pandas scikit-learn joblib -t layer/python --break-system-packages
cd layer && zip -r ../retrain-layer.zip python && cd ..
aws lambda publish-layer-version \
  --layer-name phishing-retrain-deps \
  --zip-file fileb://retrain-layer.zip \
  --compatible-runtimes python3.11
```

Attach the resulting layer ARN to `RetrainingFunction` in `template.yaml`
under a `Layers:` property, then redeploy.

## Wiring up drift detection

To go from "monitoring exists" to "monitoring triggers retraining" (your
Phase 5 research contribution), do this:

1. In `api/main.py`'s `check_url` handler, publish a custom CloudWatch metric
   after each prediction:
   ```python
   import boto3
   cloudwatch = boto3.client("cloudwatch")
   cloudwatch.put_metric_data(
       Namespace="PhishingDetector",
       MetricData=[{"MetricName": "PredictionConfidence", "Value": proba, "Unit": "None"}],
   )
   ```
2. Add a second `AWS::CloudWatch::Alarm` in `template.yaml` watching that
   metric's rolling average — alarm when it drifts outside an expected band
   (e.g. average confidence on legitimate-looking traffic creeping toward
   0.5, which suggests the model is losing separation).
3. Add an `AWS::CloudWatch::Alarm` `AlarmActions` pointing at an SNS topic,
   subscribed by `RetrainingFunction` (or invoke it directly via an
   EventBridge rule on alarm state change).
4. For your demo: you don't need to wait for real drift. Manually publish a
   handful of low-confidence metric points via the CLI to trigger the alarm
   live in front of evaluators — this is a much stronger demo moment than
   describing it in slides.

## Cost notes for your report

- Lambda + API Gateway scale to zero — you pay per request, which is the
  right choice for a low-traffic student project (this is the "why Lambda
  over EC2" answer for evaluator questions).
- DynamoDB on `PAY_PER_REQUEST` billing avoids provisioning a fixed capacity
  you don't need.
- S3 versioning on the model bucket is cheap at this scale and gives you
  automatic rollback if a retrain regresses — mention this as a deliberate
  reliability choice, not just a default.
