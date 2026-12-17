"""Split the authorized frozen RDS into Supabase Free-size private objects.

Writes chunks only; this script does not upload anything. Choose an output
directory outside the Git checkout and keep the resulting files private.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import tempfile

EXPECTED_SIZE = 77_982_201
EXPECTED_SHA256 = "6989c1cb6b100cfbfdcb7e05ab930541f31b50ed5f9f1bbb645c0cb1539f766d"
PART_SIZE = 40 * 1024 * 1024  # 40 MiB, below Supabase Free's 50 MB per-object cap.


def split_model(source: Path, output_dir: Path) -> list[Path]:
    source = Path(source)
    output_dir = Path(output_dir)
    if source.stat().st_size != EXPECTED_SIZE:
        raise ValueError("Source artifact size does not match the pinned model release.")
    output_dir.mkdir(parents=True, exist_ok=True)
    parts: list[Path] = []
    whole = hashlib.sha256()
    total = 0
    try:
        with source.open("rb") as input_stream:
            index = 0
            while True:
                remaining = min(PART_SIZE, EXPECTED_SIZE - total)
                if remaining <= 0:
                    break
                fd, temporary = tempfile.mkstemp(prefix=".pintig-model-part-", dir=output_dir)
                temp_path = Path(temporary)
                part_name = output_dir / f"questionnaire_rsf_500.rds.part{index:03d}"
                part_hash = hashlib.sha256()
                part_size = 0
                try:
                    with os.fdopen(fd, "wb") as part_stream:
                        while part_size < remaining:
                            block = input_stream.read(min(1024 * 1024, remaining - part_size))
                            if not block:
                                raise ValueError("Source artifact ended before the pinned size.")
                            part_stream.write(block)
                            part_hash.update(block)
                            whole.update(block)
                            part_size += len(block)
                            total += len(block)
                        part_stream.flush()
                        os.fsync(part_stream.fileno())
                    os.replace(temp_path, part_name)
                    parts.append(part_name)
                    print(f"{part_name.name}: {part_size} bytes; SHA-256 {part_hash.hexdigest()}")
                finally:
                    temp_path.unlink(missing_ok=True)
                index += 1
            if input_stream.read(1):
                raise ValueError("Source artifact is larger than the pinned size.")
        if total != EXPECTED_SIZE or whole.hexdigest() != EXPECTED_SHA256:
            raise ValueError("Source artifact failed the pinned size or SHA-256 check.")
        return parts
    except Exception:
        for part in parts:
            part.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Authorized local RDS path")
    parser.add_argument("output_dir", type=Path, help="Private directory outside the repository")
    args = parser.parse_args()
    result = split_model(args.source, args.output_dir)
    print(f"Created {len(result)} private parts after verifying the full artifact checksum.")
