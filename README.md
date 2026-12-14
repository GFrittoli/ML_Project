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
