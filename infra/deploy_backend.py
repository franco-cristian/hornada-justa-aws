"""Idempotent AWS CloudFormation deployment, smoke-testing, and teardown script (us-east-2)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

AWS_REGION = "us-east-2"
DEFAULT_STACK_NAME = "hornada-justa-backend"
DEFAULT_SAGEMAKER_ENDPOINT = "hornada-justa-quantile-endpoint"
DEFAULT_BEDROCK_MODEL_ID = "zai.glm-4.7-flash"
DEFAULT_BEDROCK_FALLBACK_ID = "deepseek.v3.2"


def build_lambda_zip(
    repo_root: Path,
    requirements_path: Path,
    output_zip_path: Path,
) -> Path:
    """Build Linux x86_64 Python 3.11 Lambda zip without Docker or SAM CLI."""
    build_dir = output_zip_path.parent
    staging_dir = build_dir / "lambda_pkg"
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    pip_cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--platform",
        "manylinux2014_x86_64",
        "--implementation",
        "cp",
        "--python-version",
        "3.11",
        "--only-binary=:all:",
        "--upgrade",
        "--no-cache-dir",
        "-r",
        str(requirements_path),
        "-t",
        str(staging_dir),
    ]
    print("Installing Linux x86_64 Python 3.11 Lambda dependencies...")
    subprocess.run(pip_cmd, check=True)

    backend_dst = staging_dir / "backend"
    backend_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(repo_root / "backend" / "__init__.py", backend_dst / "__init__.py")
    shutil.copytree(
        repo_root / "backend" / "src",
        backend_dst / "src",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )

    if output_zip_path.exists():
        output_zip_path.unlink()

    with zipfile.ZipFile(output_zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(staging_dir.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(staging_dir).as_posix()
                zf.write(file_path, arcname=arcname)

    size_mb = output_zip_path.stat().st_size / (1024 * 1024)
    print(f"Packaged Lambda artifact: {output_zip_path} ({size_mb:.2f} MB)")
    return output_zip_path


def _sha256_prefix(file_path: Path, length: int = 12) -> str:
    digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
    return digest[:length]


def _wait_for_stack(cfn_client: Any, stack_name: str, target_statuses: set[str]) -> dict[str, str]:
    """Poll CloudFormation stack until terminal success status and return stack outputs."""
    while True:
        resp = cfn_client.describe_stacks(StackName=stack_name)
        stack = resp["Stacks"][0]
        status = str(stack["StackStatus"])
        if status in target_statuses:
            outputs = {
                str(out["OutputKey"]): str(out["OutputValue"])
                for out in stack.get("Outputs", [])
            }
            return outputs
        if status.endswith("FAILED") or "ROLLBACK" in status:
            reason = stack.get("StackStatusReason", "Check CloudFormation events")
            raise RuntimeError(f"Stack '{stack_name}' reached failure state {status}: {reason}")
        print(f"Waiting for stack '{stack_name}' (status={status})...")
        time.sleep(10)


def _http_json(method: str, url: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any], float]:
    """Execute HTTP JSON request using stdlib urllib and return (status, body, elapsed_ms)."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url=url, data=data, headers=headers, method=method)

    start_ns = time.perf_counter_ns()
    try:
        with urllib.request.urlopen(req, timeout=35) as resp:
            elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 1)
            body = json.loads(resp.read().decode("utf-8"))
            return int(resp.status), body, elapsed_ms
    except urllib.error.HTTPError as exc:
        elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 1)
        raw = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} on {method} {url}: {raw}") from exc


def run_smoke_tests(api_base_url: str) -> None:
    """Run 5 live HTTP smoke tests against deployed API Gateway in us-east-2."""
    base = api_base_url.rstrip("/")
    print(f"\n=== Running 5 Live HTTP Smoke Tests against {base} ===")

    status, health, ms = _http_json("GET", f"{base}/health")
    print(f"1. GET /health -> {status} ({ms} ms) | region={health['region']} | bedrock={health['bedrock_model_id']}")

    status, catalog, ms = _http_json("GET", f"{base}/api/v1/catalog")
    products = catalog["products"]
    baguette = next(p for p in products if p["article"] == "TRADITIONAL BAGUETTE")
    print(f"2. GET /api/v1/catalog -> {status} ({ms} ms) | products={len(products)}")

    status, backtest, ms = _http_json("GET", f"{base}/api/v1/backtest")
    inc_eur = backtest["global_summary"]["incremental_profit_eur"]
    print(f"3. GET /api/v1/backtest -> {status} ({ms} ms) | incremental_profit_eur={inc_eur}")

    decision_req = {
        "product_article": "TRADITIONAL BAGUETTE",
        "target_date": baguette["next_suggested_date"],
        "unit_price": baguette["unit_price_eur"],
        "unit_cost": baguette["suggested_unit_cost_eur"],
        "salvage_value": baguette["default_salvage_value_eur"],
        "strategy": "newsvendor_optimal",
        "include_narrative": True,
    }
    status, decision, ms = _http_json("POST", f"{base}/api/v1/decisions", decision_req)
    narrative = decision.get("narrative") or {}
    print(
        f"4. POST /api/v1/decisions -> {status} ({ms} ms) | "
        f"recommended_qty={decision['recommended_quantity']} | "
        f"narrative.source={narrative.get('source')} | "
        f"headline={narrative.get('headline')}"
    )

    sim_req = {
        "unit_price": baguette["unit_price_eur"],
        "unit_cost": baguette["suggested_unit_cost_eur"],
        "salvage_value": 0.15,
        "strategy": "waste_guard",
        "quantiles": decision["quantiles"],
    }
    status, sim, ms = _http_json("POST", f"{base}/api/v1/simulate", sim_req)
    print(
        f"5. POST /api/v1/simulate -> {status} ({ms} ms) | "
        f"recommended_qty={sim['recommended_quantity']} | "
        f"critical_fractile={sim['critical_fractile']} | "
        f"curve_points={len(sim['sensitivity_curve'])}"
    )


def deploy(args: argparse.Namespace) -> None:
    """Package Lambda, upload to S3, deploy CloudFormation stack, and run live smoke tests."""
    repo_root = Path(__file__).resolve().parent.parent
    template_path = repo_root / "infra" / "template.yaml"
    requirements_path = repo_root / "backend" / "requirements.txt"
    zip_path = repo_root / "infra" / ".build" / "lambda.zip"

    session = boto3.Session(region_name=AWS_REGION)
    sts = session.client("sts")
    account_id = str(sts.get_caller_identity()["Account"])
    bucket_name = args.bucket_name or f"hornada-justa-ml-{account_id}-{AWS_REGION}"

    build_lambda_zip(repo_root=repo_root, requirements_path=requirements_path, output_zip_path=zip_path)
    zip_hash = _sha256_prefix(zip_path)
    lambda_s3_key = f"backend/lambda-{zip_hash}.zip"

    s3 = session.client("s3")
    print(f"Uploading {lambda_s3_key} to s3://{bucket_name}/...")
    s3.upload_file(str(zip_path), bucket_name, lambda_s3_key)

    cfn = session.client("cloudformation")
    template_body = template_path.read_text(encoding="utf-8")
    parameters = [
        {"ParameterKey": "ArtifactsBucketName", "ParameterValue": bucket_name},
        {"ParameterKey": "LambdaCodeS3Key", "ParameterValue": lambda_s3_key},
        {"ParameterKey": "SageMakerEndpointName", "ParameterValue": args.sagemaker_endpoint},
        {"ParameterKey": "BedrockModelId", "ParameterValue": args.bedrock_model_id},
        {"ParameterKey": "BedrockFallbackModelId", "ParameterValue": args.bedrock_fallback_model_id},
        {"ParameterKey": "CorsAllowOrigin", "ParameterValue": args.cors_origin},
    ]

    stack_exists = False
    try:
        cfn.describe_stacks(StackName=args.stack_name)
        stack_exists = True
    except ClientError as exc:
        if "does not exist" not in str(exc):
            raise

    if stack_exists:
        print(f"Updating CloudFormation stack '{args.stack_name}' in {AWS_REGION}...")
        try:
            cfn.update_stack(
                StackName=args.stack_name,
                TemplateBody=template_body,
                Parameters=parameters,
                Capabilities=["CAPABILITY_NAMED_IAM"],
            )
            outputs = _wait_for_stack(cfn, args.stack_name, {"UPDATE_COMPLETE"})
        except ClientError as exc:
            if "No updates are to be performed" in str(exc):
                print("Stack already up to date.")
                resp = cfn.describe_stacks(StackName=args.stack_name)
                outputs = {
                    str(out["OutputKey"]): str(out["OutputValue"])
                    for out in resp["Stacks"][0].get("Outputs", [])
                }
            else:
                raise
    else:
        print(f"Creating CloudFormation stack '{args.stack_name}' in {AWS_REGION}...")
        cfn.create_stack(
            StackName=args.stack_name,
            TemplateBody=template_body,
            Parameters=parameters,
            Capabilities=["CAPABILITY_NAMED_IAM"],
        )
        outputs = _wait_for_stack(cfn, args.stack_name, {"CREATE_COMPLETE"})

    api_base_url = outputs["ApiBaseUrl"]
    print(f"\nDeployment complete! ApiBaseUrl = {api_base_url}")
    print(f"Outputs: {json.dumps(outputs, indent=2)}")

    if not args.skip_smoke_tests:
        run_smoke_tests(api_base_url)


def teardown(stack_name: str) -> None:
    """Delete CloudFormation backend stack cleanly in us-east-2."""
    session = boto3.Session(region_name=AWS_REGION)
    cfn = session.client("cloudformation")
    print(f"Deleting CloudFormation stack '{stack_name}' in {AWS_REGION}...")
    cfn.delete_stack(StackName=stack_name)
    waiter = cfn.get_waiter("stack_delete_complete")
    waiter.wait(StackName=stack_name)
    print(f"Stack '{stack_name}' deleted.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy or teardown Hornada Justa backend stack in us-east-2.")
    parser.add_argument("--stack-name", default=DEFAULT_STACK_NAME)
    parser.add_argument("--bucket-name", default=None)
    parser.add_argument("--sagemaker-endpoint", default=DEFAULT_SAGEMAKER_ENDPOINT)
    parser.add_argument("--bedrock-model-id", default=DEFAULT_BEDROCK_MODEL_ID)
    parser.add_argument("--bedrock-fallback-model-id", default=DEFAULT_BEDROCK_FALLBACK_ID)
    parser.add_argument("--cors-origin", default="*")
    parser.add_argument("--skip-smoke-tests", action="store_true")
    parser.add_argument("--smoke-test-only", default=None, help="Run smoke tests against an existing ApiBaseUrl.")
    parser.add_argument("--teardown", action="store_true")
    args = parser.parse_args()

    if args.teardown:
        teardown(args.stack_name)
    elif args.smoke_test_only:
        run_smoke_tests(args.smoke_test_only)
    else:
        deploy(args)


if __name__ == "__main__":
    main()
