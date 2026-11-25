# Messina Strait Ship Detection

Detect and classify vessels crossing the Strait of Messina from Sentinel-1 SAR
imagery, using labels derived from AIS (Automatic Identification System) data.
Everything (data download, preprocessing, training and inference) runs locally.

## Setup

```bash
conda env create -f environment.yml
conda activate messina
pip install -e .
```
