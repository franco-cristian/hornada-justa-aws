"""Idempotent AWS SageMaker Serverless Inference deployment & teardown script (us-east-2)."""

from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

AWS_REGION = "us-east-2"
SKLEARN_IMAGE_URI = "257758044811.dkr.ecr.us-east-2.amazonaws.com/sagemaker-scikit-learn:1.2-1-cpu-py3"
DEFAULT_ENDPOINT_NAME = "hornada-justa-quantile-endpoint"
DEFAULT_ROLE_NAME = "HornadaJustaSageMakerExecRole"


def _ensure_s3_bucket(s3_client: Any, bucket_name: str) -> None:
    """Create private encrypted S3 bucket in us-east-2 if it does not exist."""
    try:
        s3_client.head_bucket(Bucket=bucket_name)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code not in {"404", "NoSuchBucket"}:
            raise
        s3_client.create_bucket(
            Bucket=bucket_name,
            CreateBucketConfiguration={"LocationConstraint": AWS_REGION},
        )

    s3_client.put_public_access_block(
        Bucket=bucket_name,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    s3_client.put_bucket_encryption(
        Bucket=bucket_name,
        ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
        },
    )


def _ensure_sagemaker_role(
    iam_client: Any,
    role_name: str,
    bucket_name: str,
    account_id: str,
    endpoint_name: str,
) -> str:
    """Create or update least-privilege SageMaker execution role scoped to project S3 & logs."""
    trust_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "sagemaker.amazonaws.com"},
                "Action": "sts:AssumeRole",
            }
        ],
    }
    try:
        role_resp = iam_client.get_role(RoleName=role_name)
        role_arn = str(role_resp["Role"]["Arn"])
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "NoSuchEntity":
            raise
        role_resp = iam_client.create_role(
            RoleName=role_name,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description="Least-privilege execution role for Hornada Justa SageMaker Serverless endpoint",
        )
        role_arn = str(role_resp["Role"]["Arn"])
        # Allow brief IAM propagation before SageMaker assumes the newly created role.
        time.sleep(10)

    inline_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "ReadProjectModelArtifacts",
                "Effect": "Allow",
                "Action": ["s3:GetObject", "s3:ListBucket"],
                "Resource": [
                    f"arn:aws:s3:::{bucket_name}",
                    f"arn:aws:s3:::{bucket_name}/*",
                ],
            },
            {
                "Sid": "WriteEndpointLogs",
                "Effect": "Allow",
                "Action": [
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                "Resource": (
                    f"arn:aws:logs:{AWS_REGION}:{account_id}:"
                    f"log-group:/aws/sagemaker/Endpoints/{endpoint_name}*"
                ),
            },
            {
                "Sid": "GetEcrAuthToken",
                "Effect": "Allow",
                "Action": ["ecr:GetAuthorizationToken"],
                "Resource": "*",
            },
            {
                "Sid": "PullOfficialSklearnEcrImage",
                "Effect": "Allow",
                "Action": [
                    "ecr:BatchCheckLayerAvailability",
                    "ecr:GetDownloadUrlForLayer",
                    "ecr:BatchGetImage",
                ],
                "Resource": f"arn:aws:ecr:{AWS_REGION}:257758044811:repository/sagemaker-scikit-learn",
            },
        ],
    }
    iam_client.put_role_policy(
        RoleName=role_name,
        PolicyName="HornadaJustaSageMakerLeastPrivilege",
        PolicyDocument=json.dumps(inline_policy),
    )
    return role_arn


def _wait_endpoint_in_service(sm_client: Any, endpoint_name: str, timeout_s: int = 900) -> None:
    """Poll SageMaker endpoint until InService or raise on Failed/timeout."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        desc = sm_client.describe_endpoint(EndpointName=endpoint_name)
        status = str(desc["EndpointStatus"])
        if status == "InService":
            return
        if status == "Failed":
            reason = desc.get("FailureReason", "Unknown failure")
            raise RuntimeError(f"SageMaker endpoint {endpoint_name} failed: {reason}")
        print(f"Waiting for endpoint '{endpoint_name}' (status={status})...")
        time.sleep(15)
    raise TimeoutError(f"Timed out waiting for endpoint '{endpoint_name}' to become InService.")


def deploy(
    endpoint_name: str,
    bucket_name: str | None,
    role_name: str,
    model_tar_path: Path,
    backtest_report_path: Path,
    product_catalog_path: Path,
    skip_smoke_test: bool,
) -> None:
    """Upload ML artifacts to S3 and deploy/update SageMaker Serverless endpoint in us-east-2."""
    for artifact in (model_tar_path, backtest_report_path, product_catalog_path):
        if not artifact.exists():
            raise FileNotFoundError(
                f"Required artifact missing: {artifact}. Run `python -m ml.src.train_pipeline` first."
            )

    session = boto3.Session(region_name=AWS_REGION)
    sts = session.client("sts")
    account_id = str(sts.get_caller_identity()["Account"])
    resolved_bucket = bucket_name or f"hornada-justa-ml-{account_id}-{AWS_REGION}"

    s3 = session.client("s3")
    iam = session.client("iam")
    sm = session.client("sagemaker")
    sm_runtime = session.client("sagemaker-runtime")

    print(f"Ensuring S3 bucket '{resolved_bucket}' in {AWS_REGION}...")
    _ensure_s3_bucket(s3, resolved_bucket)

    model_s3_key = "models/quantile-gbdt/model.tar.gz"
    report_s3_key = "reports/backtest_report.json"
    catalog_s3_key = "reports/product_catalog.json"

    s3.upload_file(str(model_tar_path), resolved_bucket, model_s3_key)
    s3.upload_file(str(backtest_report_path), resolved_bucket, report_s3_key)
    s3.upload_file(str(product_catalog_path), resolved_bucket, catalog_s3_key)
    model_data_url = f"s3://{resolved_bucket}/{model_s3_key}"
    print(f"Uploaded artifacts to s3://{resolved_bucket}/")

    role_arn = _ensure_sagemaker_role(
        iam_client=iam,
        role_name=role_name,
        bucket_name=resolved_bucket,
        account_id=account_id,
        endpoint_name=endpoint_name,
    )

    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    sm_model_name = f"{endpoint_name}-model-{stamp}"
    sm_config_name = f"{endpoint_name}-cfg-{stamp}"

    sm.create_model(
        ModelName=sm_model_name,
        PrimaryContainer={
            "Image": SKLEARN_IMAGE_URI,
            "ModelDataUrl": model_data_url,
            "Environment": {
                "SAGEMAKER_PROGRAM": "inference.py",
                "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/model/code",
                "SAGEMAKER_REGION": AWS_REGION,
            },
        },
        ExecutionRoleArn=role_arn,
    )
    sm.create_endpoint_config(
        EndpointConfigName=sm_config_name,
        ProductionVariants=[
            {
                "VariantName": "AllTraffic",
                "ModelName": sm_model_name,
                "ServerlessConfig": {
                    "MemorySizeInMB": 2048,
                    "MaxConcurrency": 5,
                },
            }
        ],
    )

    endpoint_exists = False
    try:
        sm.describe_endpoint(EndpointName=endpoint_name)
        endpoint_exists = True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ValidationException":
            raise

    if endpoint_exists:
        print(f"Updating existing endpoint '{endpoint_name}'...")
        sm.update_endpoint(EndpointName=endpoint_name, EndpointConfigName=sm_config_name)
    else:
        print(f"Creating Serverless endpoint '{endpoint_name}'...")
        sm.create_endpoint(EndpointName=endpoint_name, EndpointConfigName=sm_config_name)

    _wait_endpoint_in_service(sm, endpoint_name)
    print(f"Endpoint '{endpoint_name}' is InService in {AWS_REGION}.")

    if not skip_smoke_test:
        with product_catalog_path.open("r", encoding="utf-8") as fh:
            catalog = json.load(fh)
        sample_product = catalog["products"][0]
        payload = {
            "product_id": sample_product["product_id"],
            "features": sample_product["latest_features"],
        }
        response = sm_runtime.invoke_endpoint(
            EndpointName=endpoint_name,
            ContentType="application/json",
            Accept="application/json",
            Body=json.dumps(payload).encode("utf-8"),
        )
        result = json.loads(response["Body"].read().decode("utf-8"))
        print(f"Smoke test ({sample_product['article']}): {json.dumps(result, ensure_ascii=False)}")


def teardown(endpoint_name: str, bucket_name: str | None, delete_bucket: bool) -> None:
    """Remove SageMaker endpoint, endpoint configs, models, and optionally S3 bucket."""
    session = boto3.Session(region_name=AWS_REGION)
    sm = session.client("sagemaker")
    sts = session.client("sts")
    account_id = str(sts.get_caller_identity()["Account"])
    resolved_bucket = bucket_name or f"hornada-justa-ml-{account_id}-{AWS_REGION}"

    try:
        sm.delete_endpoint(EndpointName=endpoint_name)
        print(f"Deleted endpoint: {endpoint_name}")
    except ClientError as exc:
        if "Could not find endpoint" not in str(exc):
            raise

    configs = sm.list_endpoint_configs(NameContains=f"{endpoint_name}-cfg-")
    for cfg in configs.get("EndpointConfigs", []):
        cfg_name = str(cfg["EndpointConfigName"])
        sm.delete_endpoint_config(EndpointConfigName=cfg_name)
        print(f"Deleted endpoint config: {cfg_name}")

    models = sm.list_models(NameContains=f"{endpoint_name}-model-")
    for mdl in models.get("Models", []):
        mdl_name = str(mdl["ModelName"])
        sm.delete_model(ModelName=mdl_name)
        print(f"Deleted model: {mdl_name}")

    if delete_bucket:
        s3 = session.resource("s3")
        bucket = s3.Bucket(resolved_bucket)
        try:
            bucket.objects.all().delete()
            bucket.delete()
            print(f"Deleted S3 bucket: {resolved_bucket}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "NoSuchBucket":
                raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy or teardown Hornada Justa SageMaker Serverless.")
    parser.add_argument("--endpoint-name", default=DEFAULT_ENDPOINT_NAME)
    parser.add_argument("--bucket-name", default=None)
    parser.add_argument("--role-name", default=DEFAULT_ROLE_NAME)
    parser.add_argument("--model-tar", type=Path, default=Path("ml/sagemaker/model.tar.gz"))
    parser.add_argument("--backtest-report", type=Path, default=Path("ml/data/processed/backtest_report.json"))
    parser.add_argument("--product-catalog", type=Path, default=Path("ml/data/processed/product_catalog.json"))
    parser.add_argument("--skip-smoke-test", action="store_true")
    parser.add_argument("--teardown", action="store_true")
    parser.add_argument("--delete-bucket", action="store_true")
    args = parser.parse_args()

    if args.teardown:
        teardown(
            endpoint_name=args.endpoint_name,
            bucket_name=args.bucket_name,
            delete_bucket=args.delete_bucket,
        )
    else:
        deploy(
            endpoint_name=args.endpoint_name,
            bucket_name=args.bucket_name,
            role_name=args.role_name,
            model_tar_path=args.model_tar,
            backtest_report_path=args.backtest_report,
            product_catalog_path=args.product_catalog,
            skip_smoke_test=args.skip_smoke_test,
        )


if __name__ == "__main__":
    main()
