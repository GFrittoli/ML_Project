#!/usr/bin/env bash
# Sets up the project skeleton. Run from anywhere; it cds to the project root.
set -euo pipefail

ROOT="$HOME/Desktop/ML_Project"
cd "$ROOT"

CONDA="$HOME/miniconda3/bin/conda"
ENV_NAME="straitwatch"

echo "==> [a] Creating directories"
mkdir -p src/straitwatch notebooks scripts configs data/raw data/processed tests docs
for d in notebooks configs tests docs; do
  if [ -z "$(ls -A "$d")" ]; then touch "$d/.gitkeep"; fi
done

echo "==> [b] Writing src/straitwatch/__init__.py"
cat > src/straitwatch/__init__.py <<'EOF'
__version__ = "0.1.0"
EOF

echo "==> [c] Writing pyproject.toml"
cat > pyproject.toml <<'EOF'
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "straitwatch"
version = "0.1.0"
description = "Ship detection and classification in any sea strait from Sentinel-1 SAR"
readme = "README.md"
requires-python = ">=3.11"

[tool.setuptools.packages.find]
where = ["src"]
EOF

echo "==> [d] Writing .gitignore"
cat > .gitignore <<'EOF'
data/
.env
__pycache__/
*.pyc
.ipynb_checkpoints/
mlruns/
outputs/
*.tif
*.SAFE/
.venv/
EOF

echo "==> [e] Writing .env.example"
cat > .env.example <<'EOF'
AISSTREAM_API_KEY=
EOF

echo "==> [f] Writing README.md"
cat > README.md <<'EOF'
# Strait Ship Detection (straitwatch)

Detect and classify vessels crossing a sea strait from Sentinel-1 SAR
imagery, using labels derived from AIS (Automatic Identification System) data.
Everything (data download, preprocessing, training and inference) runs locally.

## Setup

```bash
conda env create -f environment.yml
conda activate straitwatch
pip install -e .
```
EOF

echo "==> [g] Writing docs/learning-log.md"
cat > docs/learning-log.md <<'EOF'
# Learning log

## Week 1 (2026-11-25)

- Set up the `straitwatch` conda environment from `environment.yml`.
- Learned why environments and version pinning matter: the yml pointed pip at the
  CUDA 12.8 PyTorch index, but pip pulled torch 2.15 built for CUDA 13.2 instead
  (a newer build from PyPI). It happened to work with my driver, but unpinned
  versions mean the same file can produce a different environment next time.
  Fixed by pinning exact torch/torchvision versions and exporting a lock file.
EOF
rm -f docs/.gitkeep

echo "==> [c] Installing the package in editable mode (pip install -e .)"
"$CONDA" run -n "$ENV_NAME" pip install -e .

echo "==> [h] Pinning torch/torchvision in environment.yml"
TORCH_V=$("$CONDA" run -n "$ENV_NAME" python -c "import importlib.metadata as m; print(m.version('torch'))")
TV_V=$("$CONDA" run -n "$ENV_NAME" python -c "import importlib.metadata as m; print(m.version('torchvision'))")
echo "    torch==$TORCH_V  torchvision==$TV_V"
sed -i -E "s/^( +- )torch$/\1torch==$TORCH_V/; s/^( +- )torchvision$/\1torchvision==$TV_V/" environment.yml
grep -E "torch" environment.yml

echo "==> [h] Exporting environment.lock.yml"
"$CONDA" env export -n "$ENV_NAME" --no-builds > environment.lock.yml

echo "==> [i] Initialising git repository"
if [ ! -d .git ]; then git init -b main; else echo "    .git already exists, skipping init"; fi
git add -A
git status

echo "==> [j] Commit"
if [ -n "$(git config user.name || true)" ] && [ -n "$(git config user.email || true)" ]; then
  git commit -m "Initial project structure"
else
  echo "    Git identity is missing (user.name and/or user.email not set). NOT committing."
  echo "    Set it with: git config --global user.name \"Your Name\"; git config --global user.email \"you@example.com\""
fi
