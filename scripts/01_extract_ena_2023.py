#!/usr/bin/env python3
import argparse
import csv
import shutil
import subprocess
import zipfile
from pathlib import Path


def resolve_bsdtar() -> str:
    from shutil import which

    exe = which("bsdtar")
    if exe:
        return exe

    common = [
        Path.home() / "AppData/Local/miniconda3/Library/bin/bsdtar.exe",
        Path("C:/Program Files/Git/usr/bin/bsdtar.exe"),
    ]
    for candidate in common:
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("bsdtar not found. Install conda bsdtar/7zip or add bsdtar to PATH.")


def extract_zip(zip_path: Path, target_dir: Path, force: bool) -> Path:
    zip_root = target_dir / "ENA_2023"
    if zip_root.exists() and not force:
        return zip_root

    if zip_root.exists() and force:
        shutil.rmtree(zip_root)

    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(target_dir)
    return zip_root


def extract_rars(zip_root: Path, extracted_dir: Path, bsdtar: str, force: bool):
    extracted_dir.mkdir(parents=True, exist_ok=True)
    rar_files = sorted(zip_root.glob("*.rar"))
    if not rar_files:
        raise FileNotFoundError(f"No RAR files found in {zip_root}")

    inventory_rows = []
    for rar_path in rar_files:
        module_name = rar_path.stem
        module_dir = extracted_dir / module_name

        if module_dir.exists() and force:
            shutil.rmtree(module_dir)

        module_dir.mkdir(parents=True, exist_ok=True)

        csv_already = list(module_dir.rglob("*.csv"))
        if not csv_already:
            cmd = [bsdtar, "-xf", str(rar_path), "-C", str(module_dir)]
            subprocess.run(cmd, check=True)

        csv_files = sorted(module_dir.rglob("*.csv"))
        pdf_files = sorted(module_dir.rglob("*.pdf"))
        for p in csv_files:
            inventory_rows.append({
                "module": module_name,
                "file_type": "csv",
                "relative_path": str(p.relative_to(extracted_dir)).replace("\\", "/"),
            })
        for p in pdf_files:
            inventory_rows.append({
                "module": module_name,
                "file_type": "pdf",
                "relative_path": str(p.relative_to(extracted_dir)).replace("\\", "/"),
            })

    return inventory_rows


def write_inventory(rows, out_csv: Path):
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["module", "file_type", "relative_path"])
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="Extract ENA 2023 ZIP and nested RAR modules")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--zip-path", type=Path, default=None)
    parser.add_argument("--dictionary-path", type=Path, default=None)
    parser.add_argument("--force", action="store_true", help="Force re-extraction")
    args = parser.parse_args()

    project_root = args.project_root
    zip_path = args.zip_path or (project_root / "ENA_2023.zip")
    dictionary_path = args.dictionary_path or (project_root / "DICCIONARIO DE DATOS  ENA_2023.pdf")

    if not zip_path.exists():
        raise FileNotFoundError(f"Missing source ZIP: {zip_path}")
    if not dictionary_path.exists():
        raise FileNotFoundError(f"Missing dictionary PDF: {dictionary_path}")

    (project_root / "inputs/original").mkdir(parents=True, exist_ok=True)
    (project_root / "inputs/zip_contents").mkdir(parents=True, exist_ok=True)
    (project_root / "inputs/extracted_modules").mkdir(parents=True, exist_ok=True)

    bsdtar = resolve_bsdtar()
    zip_root = extract_zip(zip_path, project_root / "inputs/zip_contents", args.force)
    inventory_rows = extract_rars(
        zip_root=zip_root,
        extracted_dir=project_root / "inputs/extracted_modules",
        bsdtar=bsdtar,
        force=args.force,
    )

    # Copy source files into inputs/original for project reproducibility.
    shutil.copy2(zip_path, project_root / "inputs/original" / zip_path.name)
    shutil.copy2(dictionary_path, project_root / "inputs/original" / dictionary_path.name)

    write_inventory(inventory_rows, project_root / "reports/01_file_inventory.csv")
    print(f"Extracted {len(inventory_rows)} files from nested modules.")


if __name__ == "__main__":
    main()
