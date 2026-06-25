"""Scorched Earth v1.5 ".MTN" scanned-mountain decoder.

Format recovered by disassembling the loader+draw path in the FP-patched binary
(scorch-re/patched-binary/SCORCH_FP.EXE), cross-checked byte-for-byte against the
10 shipped .MTN files.  The Ghidra decompile of the decode method is incomplete
(Ghidra placed no function at the vtable target), so the format below is read
directly from machine code; file/line cites are to the .EXE byte offsets that
prove each field.

PIPELINE (who reads the file):
  ranges.cpp find_mtn_file = FUN_3c44_0676 globs *.mtn, checks the 4-byte magic
  'M' 'T' 0xBE 0xEF and a 10-name whitelist, and returns the chosen filename.
  The MTN "picture" object (vtable at data 5f38:0x5078) stores only the filename
  (FUN_3c44_056a).  The file is opened, the header+palette read, and the body
  decoded+blitted inside the object's DRAW method, raw seg 2c44:0004 (Ghidra
  FUN_3c44_0004), dispatched from FUN_323a_083f:35.  Code base in the .EXE for
  these segments = 0x6a00; draw method @ file 0x32e44.

HEADER (24 bytes, read by one `fread(buf,size=0x18,count=1)` @ .EXE 0x32ee6):
   off  size  field
   0    4     magic  'M' 'T' 0xBE 0xEF        (4D 54 BE EF)
   4    2     version (BIG-endian) == 1
   6    2     width   (u16 LE)                [bp-0x2e] in draw
   8    2     xoff    (u16 LE) = min column height / baseline   [bp-0x2c]
   10   2     height  (u16 LE)                [bp-0x2a]
   12   2     ncolors (u16 LE) == 16          [bp-0x28]
   14   2     extra0  (unused by decode)
   16   2     sky_index (u16 LE) == 0; palette[sky_index] captured as the
               background DAC color @ .EXE 0x32fcb (cmp [bp-6],[bp-0x24])
   18   2     extra1  (unused by decode)
   20   2     extra2  (unused by decode)
   22   2     extra3  (unused by decode)

PALETTE (immediately after header, @ file offset 24):
   ncolors RGB triples, 3 bytes each (ncolors*3 = 48 bytes for 16 colors).
   Read by `fread(buf,size=3,count=1)` in a 0..ncolors loop @ .EXE 0x32fc3.
   Stored bytes are 8-bit (0..255); the VGA path shifts each `>>2` to a 6-bit
   DAC value (sar ax,2 @ .EXE 0x32fd8/0x32fe1/0x32fee).  We keep the raw 0..255.
   palette[0] == (255,255,255) (white) in all 10 files = the sky/transparent slot.

BODY (immediately after palette): exactly `width` columns, left to right.
   Each column = [u16 count][ceil(count/2) bytes].
     count  : u16 LE = number of stored (GROUND) pixels in this column,
              read by `fread([bp-8],size=2,count=1)` @ .EXE 0x3311f.
              0 <= count <= height.  count==height means a full column;
              count==xoff is the file's minimum.  The (height-count) SKY pixels
              at the top of the column are NOT stored (this is the compression).
     pixels : ceil(count/2) bytes, two 4-bit palette indices per byte, read one
              byte at a time by `fread([bp-0x13],size=1,count=1)` @ .EXE 0x3313a.
              LOW nibble  (b & 0xf)        = the lower / earlier-read pixel,
              HIGH nibble ((b>>4) & 0xf)   = the next pixel.
              Decode order is BOTTOM-UP: the first nibble (count index 0) is the
              DEEPEST ground pixel (screen row height-1); index count-1 is the
              SURFACE pixel (screen row height-count).  In the draw loop `di`
              steps +2 per byte, splitting the byte into two stacked pixels, and
              the on-screen index = base+0x58 (terrain palette region).

So the surface (mountain silhouette) for column x is row (height - count[x]); the
sky occupies rows 0 .. height-count[x]-1 and is filled separately by the engine.

Verified on all 10 shipped files: reading `width` columns consumes each file
exactly (0 bytes leftover, 0 over/underrun).
"""

import struct

import numpy as np


MAGIC = b"MT\xbe\xef"
HEADER_LEN = 24
# The on-screen VGA palette base the draw method adds to each nibble (cosmetic;
# not needed to recover indices, recorded for fidelity).  .EXE: add ax,0x58.
TERRAIN_VGA_BASE = 0x58
# Index used for "sky" in the decoded plane (the engine leaves these unstored).
# We choose -1 so callers can distinguish unstored sky from a stored index-0
# pixel (which is the white sky color genuinely written into a column).
SKY = -1


def parse_header(path):
    """Return the .MTN header as a dict.

    Keys: width, height, xoff, ncolors, version, sky_index, palette
    (a list of (r,g,b) 0..255 tuples, length ncolors), header_extra (the 4
    decode-unused header words extra0/extra1/extra2/extra3), and palette_offset.
    """
    with open(path, "rb") as f:
        head = f.read(HEADER_LEN)
        if len(head) < HEADER_LEN or head[0:4] != MAGIC:
            raise ValueError(f"{path}: bad MTN magic {head[0:4]!r}")
        version = struct.unpack_from(">H", head, 4)[0]
        width = struct.unpack_from("<H", head, 6)[0]
        xoff = struct.unpack_from("<H", head, 8)[0]
        height = struct.unpack_from("<H", head, 10)[0]
        ncolors = struct.unpack_from("<H", head, 12)[0]
        extra0 = struct.unpack_from("<H", head, 14)[0]
        sky_index = struct.unpack_from("<H", head, 16)[0]
        extra1, extra2, extra3 = struct.unpack_from("<3H", head, 18)
        pal_bytes = f.read(ncolors * 3)
        if len(pal_bytes) < ncolors * 3:
            raise ValueError(f"{path}: truncated palette")
    palette = [tuple(pal_bytes[i * 3:i * 3 + 3]) for i in range(ncolors)]
    return {
        "version": version,
        "width": width,
        "height": height,
        "xoff": xoff,
        "ncolors": ncolors,
        "sky_index": sky_index,
        "palette": palette,
        "header_extra": (extra0, extra1, extra2, extra3),
        "palette_offset": HEADER_LEN,
        "body_offset": HEADER_LEN + ncolors * 3,
    }


def _decode_columns(path):
    """Parse header + body and return (header_dict, counts, columns).

    columns[x] is a list of `counts[x]` palette indices ordered bottom->top
    (index 0 = deepest ground, index counts[x]-1 = surface), exactly as the file
    stores them.  Raises on any over/underrun.
    """
    hdr = parse_header(path)
    width, height = hdr["width"], hdr["height"]
    with open(path, "rb") as f:
        data = f.read()
    pos = hdr["body_offset"]
    counts = np.empty(width, dtype=np.int32)
    columns = []
    for x in range(width):
        if pos + 2 > len(data):
            raise ValueError(f"{path}: underrun reading count for column {x}")
        cnt = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        if cnt > height:
            raise ValueError(
                f"{path}: column {x} count {cnt} exceeds height {height}")
        nbytes = (cnt + 1) // 2
        if pos + nbytes > len(data):
            raise ValueError(f"{path}: underrun reading pixels for column {x}")
        raw = data[pos:pos + nbytes]
        pos += nbytes
        # Unpack nibbles: low nibble first, then high nibble (per draw loop).
        px = np.empty(nbytes * 2, dtype=np.int16)
        arr = np.frombuffer(raw, dtype=np.uint8)
        px[0::2] = arr & 0x0F
        px[1::2] = (arr >> 4) & 0x0F
        columns.append(px[:cnt].copy())
        counts[x] = cnt
    leftover = len(data) - pos
    if leftover != 0:
        raise ValueError(
            f"{path}: {leftover} trailing bytes after {width} columns "
            f"(over/underrun)")
    return hdr, counts, columns


def decode(path):
    """Decode a .MTN file into a 2D numpy array of palette indices.

    Returns an array of shape (height, width) (row 0 = top of image, standard
    image/raster orientation).  Cell values are 0..ncolors-1 palette indices for
    GROUND pixels; unstored SKY cells are set to SKY (-1).  Use `to_rgb()` to get
    a renderable RGB image.

    The spec phrases the shape as "width x height"; image convention is
    (rows, cols) = (height, width), which is what this returns and what PNG/render
    code expects.  Transpose if a column-major (width, height) view is wanted.
    """
    hdr, counts, columns = _decode_columns(path)
    width, height = hdr["width"], hdr["height"]
    grid = np.full((height, width), SKY, dtype=np.int16)
    for x in range(width):
        cnt = int(counts[x])
        if cnt == 0:
            continue
        col = columns[x]                     # bottom->top, length cnt
        # bottom pixel (col[0]) -> row height-1 ; surface (col[-1]) -> height-cnt
        # rows [height-cnt .. height-1] receive col[cnt-1 .. 0] (flip to top-down)
        grid[height - cnt:height, x] = col[::-1]
    return grid


def surface_profile(path):
    """Return the mountain silhouette and the sky/ground index split.

    Returns a dict:
      surface   : int32 array, length width.  surface[x] = the top-most GROUND
                  row of column x (= height - count[x]); equals height where the
                  column is empty (count 0).  This is the terrain top per column.
      counts    : int32 array, length width = stored ground-pixel count per col.
      height/width/xoff : echoed from the header.
      sky_indices    : sorted list of palette indices that are SKY.  The format
                  stores sky implicitly (unstored top of each column); palette
                  index `sky_index` (== 0, white) is the explicit sky/transparent
                  color and the only index that also appears as a stored "hole"
                  pixel.  So sky = {sky_index}.
      ground_indices : sorted list of palette indices that occur as stored
                  GROUND pixels EXCLUDING the sky index (determined from the
                  actual decoded image).
    """
    hdr, counts, columns = _decode_columns(path)
    width, height = hdr["width"], hdr["height"]
    sky_index = hdr["sky_index"]
    surface = (height - counts).astype(np.int32)
    used = set()
    for col in columns:
        if col.size:
            used.update(int(v) for v in np.unique(col))
    ground = sorted(used - {sky_index})
    return {
        "surface": surface,
        "counts": counts.astype(np.int32),
        "height": height,
        "width": width,
        "xoff": hdr["xoff"],
        "sky_indices": [sky_index],
        "ground_indices": ground,
    }


def to_rgb(path, sky_rgb=(96, 128, 192)):
    """Decode to an (height, width, 3) uint8 RGB image for visual inspection.

    GROUND pixels use the file palette.  SKY cells (-1) are painted `sky_rgb`
    (the engine draws a configurable sky gradient there; a flat blue is enough to
    confirm the silhouette).  The genuine white sky-color holes (palette index 0)
    render as their palette white, distinct from the unstored sky.
    """
    hdr = parse_header(path)
    palette = np.array(hdr["palette"], dtype=np.uint8)      # (ncolors,3)
    grid = decode(path)                                     # (h,w) int16, -1=sky
    h, w = grid.shape
    rgb = np.empty((h, w, 3), dtype=np.uint8)
    sky_mask = grid < 0
    idx = np.where(sky_mask, 0, grid).astype(np.intp)
    rgb[:] = palette[idx]
    rgb[sky_mask] = np.array(sky_rgb, dtype=np.uint8)
    return rgb
