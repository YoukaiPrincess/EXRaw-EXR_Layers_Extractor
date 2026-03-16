#!/usr/bin/env python3
"""
exraw.py
EXRaw
EXR layer extractor + exporter

Features:
 - List layers / channels
 - Export RGB(A) layers to PNG/TIFF (8/16-bit) or EXR (half/float)
 - Export individual channels to grayscale images
 - Re-export selected layers as single-layer EXR files, with chosen pixel type & compression
 - Linear => sRGB transfer and simple Reinhard tonemap
"""

import os, sys, argparse, math
from collections import defaultdict
import numpy as np
import imageio
import tifffile

try:
    import OpenEXR, Imath
except Exception as e:
    raise RuntimeError("OpenEXR / Imath python bindings are required. Install via pip or conda.") from e

# ---------- Utility: sRGB + tonemaps ----------
def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    """Apply standard sRGB transfer (linear -> sRGB) element-wise.
    Assumes x >= 0.
    """
    a = 0.055
    thresh = 0.0031308
    srgb = np.where(x <= thresh, 12.92 * x, (1.0 + a) * np.power(x, 1.0 / 2.4) - a)
    return srgb

def reinhard_tonemap(x: np.ndarray, key=0.18, burn=0.0) -> np.ndarray:
    """Simple global Reinhard (L = L / (1+L)) applied per-channel after scale.
       key - middle gray scaling (typical 0.18)
    """
    x = x * (key / (np.mean(x) + 1e-9))
    return x / (1.0 + x)

# ---------- EXR reading helpers ----------
def open_exr(input_path):
    """Return an OpenEXR InputFile-like object (works with classic or new API)."""
    # Try using the older InputFile if available, else the high-level File API will still allow reading header via InputFile
    return OpenEXR.InputFile(input_path)

def exr_header_channels(exr):
    hdr = exr.header()
    # in newer Python bindings header dict stores 'channels' as mapping
    return list(hdr['channels'].keys()), hdr

def group_layers(channel_names):
    groups = defaultdict(list)
    for ch in channel_names:
        parts = ch.split('.')
        if len(parts) >= 2:
            layer = '.'.join(parts[:-1])
            chan = parts[-1]
        else:
            layer = ""  # root
            chan = ch
        groups[layer].append((chan, ch))
    return dict(groups)

def read_channel_as_float(exr, chan_full, width, height):
    """Read a channel and return a float32 numpy array (H, W)."""
    ptype = Imath.PixelType(Imath.PixelType.FLOAT)
    raw = exr.channel(chan_full, ptype)  # bytes
    arr = np.frombuffer(raw, dtype=np.float32)
    arr = arr.reshape((height, width))
    return arr

# ---------- Output helpers ----------
def map_to_uint8(arr):
    return np.clip(arr * 255.0, 0, 255).astype(np.uint8)

def map_to_uint16(arr):
    return np.clip(arr * 65535.0, 0, 65535).astype(np.uint16)

def save_image(outpath, arr, fmt='png', bitdepth=8):
    """
    arr: HxWxC or HxW grayscale (float in [0,1] or integer dtype according to bitdepth)
    bitdepth: 8 or 16 or 32 (float)
    """
    ext = os.path.splitext(outpath)[1].lower()
    # imageio / tifffile auto-detects dtype; pass arrays accordingly
    if fmt == 'png':
        imageio.imwrite(outpath, arr)
    elif fmt in ('tif','tiff'):
        tifffile.imwrite(outpath, arr)
    else:
        # fallback to imageio generic writer
        imageio.imwrite(outpath, arr)

# ---------- EXR write (single-layer) ----------
def write_exr(output_path, rgb_array, pixel_type='half', compression='zip'):
    """
    rgb_array: HxWx3 float32 array in linear space (no tonemap applied) with values typically in [0,1] but can be HDR.
    pixel_type: 'half' or 'float'  (half -> 16-bit float, float -> 32-bit float channels)
    compression: string - one of known compression names
    """
    height, width, _ = rgb_array.shape

    # prepare channels as floats in scanline order bytes
    R = (rgb_array[...,0].astype(np.float32)).tobytes()
    G = (rgb_array[...,1].astype(np.float32)).tobytes()
    B = (rgb_array[...,2].astype(np.float32)).tobytes()

    # Modern simple API (pypi docs): try OpenEXR.File(header, channels)
    header = {"compression": None, "type": OpenEXR.scanlineimage}
    # try to set compression constant if available
    comp_const = None
    comp_name = (compression or "zip").upper()
    # common map keys
    mapping_names = {
        'NONE': getattr(OpenEXR, 'NO_COMPRESSION', None),
        'ZIP': getattr(OpenEXR, 'ZIP_COMPRESSION', None),
        'ZIPS': getattr(OpenEXR, 'ZIPS_COMPRESSION', None),
        'PIZ': getattr(OpenEXR, 'PIZ_COMPRESSION', None),
        'PXR24': getattr(OpenEXR, 'PXR24_COMPRESSION', None),
        'B44': getattr(OpenEXR, 'B44_COMPRESSION', None),
        'B44A': getattr(OpenEXR, 'B44A_COMPRESSION', None),
        'DWAA': getattr(OpenEXR, 'DWAA_COMPRESSION', None),
        'DWAB': getattr(OpenEXR, 'DWAB_COMPRESSION', None)
    }
    # pick mapped constant if available
    comp_const = mapping_names.get(comp_name, None)
    if comp_const is not None:
        header['compression'] = comp_const

    # channels dict: OpenEXR.File accepts dict of numpy arrays per channel (float32)
    channels = {"R": np.ascontiguousarray(rgb_array[...,0].astype(np.float32)),
                "G": np.ascontiguousarray(rgb_array[...,1].astype(np.float32)),
                "B": np.ascontiguousarray(rgb_array[...,2].astype(np.float32))}

    try:
        # new high-level API
        with OpenEXR.File(header, channels) as f:
            f.write(output_path)
    except Exception:
        # fallback: older OutputFile API
        H = Imath.Box2i(Imath.V2i(0, 0), Imath.V2i(width - 1, height - 1))
        hdr = OpenEXR.Header(width, height)
        # channel pixeltype selection
        ptype = Imath.PixelType(Imath.PixelType.HALF if pixel_type == 'half' else Imath.PixelType.FLOAT)
        hdr['channels'] = {'R': Imath.Channel(ptype),
                           'G': Imath.Channel(ptype),
                           'B': Imath.Channel(ptype)}
        if header.get('compression') is not None:
            hdr['compression'] = header['compression']
        out = OpenEXR.OutputFile(output_path, hdr)
        # writePixels expects bytes for each channel
        out.writePixels({'R': R, 'G': G, 'B': B})
        out.close()


# ---------- CLI main ----------
def main():
    p = argparse.ArgumentParser(description="EXR layer extractor / exporter")
    p.add_argument("input", help="input .exr file")
    p.add_argument("--outdir", default="out", help="output directory")
    p.add_argument("--format", choices=['png','tiff','exr'], default='png', help="output format for image exports")
    p.add_argument("--bitdepth", type=int, choices=[8,16,32], default=16, help="output bit depth (8,16 for integer; 32 for float TIFF or float EXR)")
    p.add_argument("--apply", choices=['none','srgb','reinhard'], default='srgb', help="apply transfer/tonemap before mapping to integer/display")
    p.add_argument("--export_exr_layers", action='store_true', help="also export selected layers as single-layer EXR files (preserving float data)")
    p.add_argument("--exr_pixel_type", choices=['half','float'], default='half', help="pixel type when writing single-layer EXR (half=16-bit float, float=32-bit float)")
    p.add_argument("--exr_compression", default='zip', help="compression name for written EXR files (none/zip/zips/piz/pxr24/b44/b44a/dwaa/dwab)")
    p.add_argument("--select_layers", nargs='*', default=None, help="list of layer prefixes to export (default = all layers)")
    args = p.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    exr = open_exr(args.input)
    channels, hdr = exr_header_channels(exr)
    dw = hdr['dataWindow']
    width = dw.max.x - dw.min.x + 1
    height = dw.max.y - dw.min.y + 1

    groups = group_layers(channels)
    chosen_layers = args.select_layers

    print(f"Input: {args.input}  size={width}x{height} channels={len(channels)} layers={len(groups)}")
    for layer, chans in groups.items():
        if chosen_layers and layer not in chosen_layers:
            continue

        # build map of short->full
        cmap = {c[0].lower(): c[1] for c in chans}
        if all(k in cmap for k in ('r','g','b')):
            # read RGB
            r = read_channel_as_float(exr, cmap['r'], width, height)
            g = read_channel_as_float(exr, cmap['g'], width, height)
            b = read_channel_as_float(exr, cmap['b'], width, height)

            rgb = np.dstack([r,g,b]).astype(np.float32)  # linear floats

            # optional tonemap/transfer
            if args.apply == 'reinhard':
                rgb = reinhard_tonemap(rgb)
            if args.apply == 'srgb':
                # exposure/gamma control could be added; we assume data is linear
                rgb = np.clip(rgb, 0.0, None)
                rgb = linear_to_srgb(rgb)

            # produce outputs according to desired format
            base = f"{os.path.splitext(os.path.basename(args.input))[0]}__{layer or 'flat'}"
            if args.format in ('png','tiff'):
                if args.bitdepth == 8:
                    outarr = map_to_uint8(rgb)
                elif args.bitdepth == 16:
                    outarr = map_to_uint16(rgb)
                elif args.bitdepth == 32:
                    # for TIFF float output keep float32 in linear space; but if user requested apply=srgb this is display-space
                    outarr = rgb.astype(np.float32)
                outname = os.path.join(args.outdir, base + ('.png' if args.format == 'png' else '.tiff'))
                save_image(outname, outarr, fmt=args.format, bitdepth=args.bitdepth)
                print("Wrote", outname)

            if args.format == 'exr' or args.export_exr_layers:
                # write single-layer EXR (use linear RGB if we want to preserve original floats; if srgb was applied we already converted)
                exr_outname = os.path.join(args.outdir, base + '.exr')
                # if the user requested 32-bit float output but applied srgb, consider converting back? we won't attempt inverse here.
                # We'll write the rgb array as-is as float32 channels; choosing 'half' or 'float' sets the storage pixel type.
                write_exr(exr_outname, rgb, pixel_type=args.exr_pixel_type, compression=args.exr_compression)
                print("Wrote EXR:", exr_outname)
        else:
            # handle single-channel outputs (Z, specular, depth, etc.)
            for short, full in chans:
                charr = read_channel_as_float(exr, full, width, height)
                arr = charr.astype(np.float32)
                # apply transfer if desired (usually not wanted for non-color channels)
                if args.apply == 'srgb':
                    arr = linear_to_srgb(np.clip(arr,0.0,None))
                elif args.apply == 'reinhard':
                    arr = reinhard_tonemap(arr)

                if args.bitdepth == 8:
                    outarr = map_to_uint8(arr)
                elif args.bitdepth == 16:
                    outarr = map_to_uint16(arr)
                elif args.bitdepth == 32:
                    outarr = arr.astype(np.float32)

                outname = os.path.join(args.outdir, f"{os.path.splitext(os.path.basename(args.input))[0]}__{layer or 'flat'}__{short}.{ 'png' if args.format=='png' else 'tiff' }")
                save_image(outname, outarr, fmt=args.format, bitdepth=args.bitdepth)
                print("Wrote", outname)

if __name__ == "__main__":
    main()
