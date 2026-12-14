"""Packages portable model artifacts and inference.py into SageMaker model.tar.gz."""

from __future__ import annotations

import tarfile
from pathlib import Path


def package_sagemaker_model(
    bundle_dir: Path,
    inference_script_path: Path,
    output_tar_path: Path,
) -> Path:
    """Create deterministic model.tar.gz matching SageMaker Inference Toolkit layout."""
    npz_path = bundle_dir / "model_bundle.npz"
    meta_path = bundle_dir / "metadata.json"

    for required_file in (npz_path, meta_path, inference_script_path):
        if not required_file.exists():
            raise FileNotFoundError(f"Required packaging file not found: {required_file}")

    output_tar_path.parent.mkdir(parents=True, exist_ok=True)

    members = (
        (npz_path, "model_bundle.npz"),
        (meta_path, "metadata.json"),
        (inference_script_path, "code/inference.py"),
    )

    with tarfile.open(output_tar_path, mode="w:gz") as tar:
        for src_path, arcname in members:
            tarinfo = tar.gettarinfo(name=str(src_path), arcname=arcname)
            tarinfo.uid = 0
            tarinfo.gid = 0
            tarinfo.uname = "root"
            tarinfo.gname = "root"
            with src_path.open("rb") as fh:
                tar.addfile(tarinfo, fileobj=fh)

    return output_tar_path
