# EXRaw - EXR Layers Extractor — `exraw`

> Small and simple CLI to inspect multilayer/multipart `.exr` files and export it's layers into:

- PNG (8/16-bit), TIFF (16-bit / float32) and single-layer EXR (half/float)
- Simple linear => sRGB conversion and optional Reinhard tonemapping
- Options to preserve/compress EXR outputs

Project made possible by the Open-Source Community:

- `OpenEXR` python bindings (for reading/writing layered EXRs),
- Compatible with workflows that use `OpenImageIO` for batch jobs.

[!note]
This is a WIP _(Work In Progress)_ made by a **noob developer**.
If you have more knowledge and want to improve this tool, please, comment or make a PR.

---

## Features

- List channels & layers from multilayer EXR files.
- Group channels into layer prefixes (e.g. `beauty.R/G/B`, `diffuse.R/G/B`).
- Export RGB(A) layers to PNG/TIFF or write single-layer EXRs (choose `half` or `float`).
- Export single channels (Z, roughness, specular, etc.) as grayscale images.
- Tonemap options: none, sRGB, Reinhard.
- Choose output bit depth: 8, 16, or 32 (float where supported).
- Respect common EXR compressions when exporting single-layer EXRs (zip/zips/piz/...).

---

## Installation

> Recommended: use a virtualenv or conda environment.
> _If you use conda-forge, the dependency resolution for `OpenEXR` is way easier._

```bash
# with pip (requires OpenEXR dev libs on the system or a prebuilt wheel)
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# if you prefer conda
conda create -n exrtool python=3.10
conda activate exrtool
conda install -c conda-forge openexr numpy imageio tifffile
pip install -e .
```

---

## Usage

`input`
**Example:** `python exraw.py <input.exr> [options]`

`--outdir <dir>`
Output directory. Default: out.

`--format` **{png, tiff, exr}**
Output format for exported images. Default: png.

png: PNG files (8-bit or 16-bit int depending on `--bitdepth`)

tiff: TIFF files (can be 16-bit int or 32-bit float)

exr: Write single-layer EXRs if requested (or when using `--export_exr_layers`)

`--bitdepth` **{8,16,32}**
Output depth. Default: 16.

8 => 8-bit int per channel (0–255).

16 => 16-bit int per channel (0–65535).

32 => float32 per channel (useful for TIFF float or preserving HDR when writing EXR).

`--apply` **{none,srgb,reinhard}**
Apply a transfer/tonemap before mapping to integer/display. Default: srgb.

none - No transfer; raw linear data is written (careful: may look dark/flat).

srgb - Linear → sRGB transfer (good for display/inspection).

reinhard - Simple Reinhard global tonemap (good for quick HDR-to-LDR conversion).

`--export_exr_layers`
Boolean flag. When present, the tool will also write single-layer EXR files (one EXR per layer) preserving float data.
_Use this if you want HDR/round-trip preservation instead of integer outputs._

`--exr_pixel_type` **{half,float}**
Pixel type when writing single-layer EXR files. Default: half.

half => 16-bit float storage (smaller, common for EXR).

float => 32-bit float storage (full precision).

`--exr_compression` <name>
Compression for written EXR files. Default: zip.
Accepts common methods such as: none, zip, zips, piz, pxr24, b44, b44a, dwaa, dwab.

_Note: actual availability depends on your OpenEXR build/version._

`--select_layers` <layer1> <layer2> ...
Space-separated list of layer prefixes to export. Default: (all layers).
**Example:** `--select_layers beauty diffuse specular` will export only the beauty, diffuse, and specular layers.

### Examples

Export all RGB layers to 16-bit TIFFs and apply sRGB transfer _(good for opening in image editors)_:

```bash
python exraw.py my_render.exr \
 --outdir exports \
 --format tiff \
 --bitdepth 16 \
 --apply srgb
```

Export every layer as a single-layer EXR (half float) using ZIP compression _(good to save passes with HDR precision)_:

```bash
python exraw.py my_render.exr \
  --outdir exr_layers \
  --export-exr-layers \
  --exr-pixel-type half \
  --exr-compression zip
```

Write PNGs but also keep an EXR copy of each layer _(save both outputs)_:

```Bash
python exraw.py my_render.exr \
  --outdir mixed_outputs \
  --format png \
  --bitdepth 8 \
  --apply srgb \
  --export-exr-layers \
  --exr-pixel-type float \
  --exr-compression piz
```

---

## License

This project is released under the **GNU General Public License v3.0 (GPLv3)**. See `LICENSE` for the full text.

**Short version:** if you distribute the program (or modified versions), you must also distribute the source and license those derivatives under GPLv3. See the `LICENSE` file and the [GNU website](https://www.gnu.org/licenses/gpl-3.0.html) for legal details.

---

_Made with 🩷 and ☕_

```

```
